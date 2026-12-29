import asyncio
import json
import time
from datetime import datetime, timedelta, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from .home_store import HomeStore, HomeError, utcnow, stamp
from .assistant import LocalAssistant
from .command_text import prepare_request
from .prototype import prototype_devices


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Command(Strict):
    request_id: str = Field(min_length=8,max_length=100,pattern=r'^[a-zA-Z0-9_-]+$')
    device_id: str = Field(min_length=1,max_length=100)
    action: Literal['open','close','on','off','lock','unlock']


class Schedule(Command):
    due_at: datetime


class EditSchedule(Strict):
    due_at: datetime | None = None
    cancel: bool = False


class Chat(Strict):
    request_id: str = Field(min_length=8,max_length=100,pattern=r'^[a-zA-Z0-9_-]+$')
    message: str = Field(min_length=1,max_length=1500)


class Online(Strict):
    online: bool


class AISettings(Strict):
    model: Literal['qwen3:4b','qwen3:1.7b'] = 'qwen3:4b'
    num_gpu: int = Field(default=20,ge=0,le=20)
    num_ctx: int = Field(default=2048,ge=1024,le=2048)
    enabled: bool = True
    chat_retention_days: int = Field(default=30,ge=1,le=365)


def attach_home(app, runtime, auth):
    from .voice import attach_voice
    attach_voice(app,runtime.root,auth)
    store=HomeStore(runtime.db.path); ai=LocalAssistant(store)
    from .edge_service import attach_edge
    attach_edge(app,store,auth,runtime)
    edge=app.state.edge
    app.state.home=store; app.state.assistant=ai
    router=APIRouter(prefix='/api/home')

    def changed():runtime.revision+=1
    def future(value):
        if value.tzinfo is None:raise HomeError('A timezone is required.')
        return value.astimezone(timezone.utc)
    def safe(fn,*args,**kw):
        try:return fn(*args,**kw)
        except HomeError as e:raise HTTPException(409,str(e))

    @router.get('/state')
    def state(actor=Depends(auth)):
        return dict(prototype_devices=prototype_devices(store.devices()),devices=store.devices(),rooms=sorted({d['room'] for d in store.devices()}),
                    commands=[{**v,'can_confirm':v['actor']==actor and v['status']=='awaiting_confirmation'} for v in store.commands()],schedules=store.schedules(),server_time=stamp(),timezone='Local device time',
                    execution_note='Device mode identifies simulation or commissioned Pi output. Acknowledgment is not physical verification.',edge=edge.snapshot())

    @router.post('/commands')
    def command(body:Command,actor=Depends(auth)):
        result=safe(store.command,body.device_id,body.action,body.request_id,actor);changed();return result

    @router.post('/commands/{ident}/confirm')
    def confirm(ident:str,actor=Depends(auth)):
        values=[v for v in store.commands(1000) if v['id']==ident]
        if not values:raise HTTPException(404,'Command not found')
        v=values[0];result=safe(store.command,v['device_id'],v['action'],ident,actor,confirm=True);changed();return result

    @router.post('/devices/{ident}/online')
    def online(ident:str,body:Online,actor=Depends(auth)):
        result=safe(store.online,ident,body.online);changed();return result

    @router.post('/schedules')
    def schedule(body:Schedule,actor=Depends(auth)):
        result=safe(store.schedule,body.device_id,body.action,safe(future,body.due_at),body.request_id,actor);changed();return result

    @router.patch('/schedules/{ident}')
    def edit(ident:str,body:EditSchedule,actor=Depends(auth)):
        result=safe(store.edit_schedule,ident,actor,due=safe(future,body.due_at) if body.due_at else None,cancel=body.cancel);changed();return result

    @router.get('/ai')
    async def status(actor=Depends(auth)):return await ai.status()

    @router.put('/ai')
    def settings(body:AISettings,actor=Depends(auth)):return store.ai_settings(body.model_dump())

    @router.get('/chat')
    def history(actor=Depends(auth)):return store.chat_history(actor)

    @router.post('/chat')
    async def chat(body:Chat,actor=Depends(auth)):
        # Serialize model calls and the idempotency check. No overlapping GPU contexts.
        if ai.busy.locked():raise HTTPException(429,'Assistant is processing another request. Please retry shortly.')
        async with ai.busy:
            previous=store.chat_history(actor)
            for old in previous:
                if old['id']==body.request_id:
                    if old['user']!=body.message:raise HTTPException(409,'Chat request ID conflict')
                    return old
            pending=[v for v in store.schedules() if v['status'] in ['pending','sent']]
            context=dict(pending_schedules=pending[-8:],recent_dialogue=[{'user':p['user'][:120],'assistant':p['reply'][:120]} for p in previous[-2:] if p['status'] not in ['clarification','out_of_scope']])
            prepared=prepare_request(body.message)
            text=prepared.text
            metadata=dict(interpreted_text=text,corrections=prepared.corrections)
            if prepared.clarification:
                value=dict(id=body.request_id,user=body.message,reply=prepared.clarification,engine='validation_guard',tool='clarify',status='clarification',result={},created_at=stamp(),**metadata)
                await asyncio.to_thread(store.save_chat,actor,body.request_id,value);return value
            if any(w in text for w in ['automatic cooling','cooling rule','تبريد تلقائي','التبريد التلقائي','motion alerts','تنبيه الحركة']):
                import re
                if not re.match(r'^(enable|disable|start|stop|set|شغل|عطل|فعل|وقف)\b',text):
                    value=dict(id=body.request_id,user=body.message,reply='Use a direct enable/disable instruction or the policy controls. No rule was changed.',engine='validation_guard',tool='clarify',status='clarification',result={},created_at=stamp(),**metadata)
                    await asyncio.to_thread(store.save_chat,actor,body.request_id,value);return value
                nodes=edge.nodes();result={};status='clarification';reply='Choose exactly one connected Pi using its rule form.'
                if len(nodes)==1:
                    import re
                    node=nodes[0]['node_id'];rule=edge.rule(node);number=re.search(r'\b(\d{1,2})(?:\s*°?c)?\b',text)
                    setting='motion_armed' if any(w in text for w in ['motion alerts','تنبيه الحركة']) else 'enabled'
                    if any(w in text for w in ['disable','stop','عطل','وقف']):rule[setting]=False
                    elif any(w in text for w in ['enable','start','شغل','فعل']):rule[setting]=True
                    elif number:rule.update(on_c=int(number[1]),off_c=int(number[1])-2)
                    else:rule=None
                    if rule is not None:
                        try:result=edge.rule(node,rule);status='saved';reply='Approved local cooling policy saved; it syncs on the next Pi heartbeat. '+str(result)
                        except ValueError as e:reply=str(e)
                value=dict(id=body.request_id,user=body.message,reply=reply,engine='validated_policy',tool='cooling_rule',status=status,result=result,created_at=stamp(),**metadata)
                await asyncio.to_thread(store.save_chat,actor,body.request_id,value);return value
            environment_words=['temperature','humidity','weather','clothes','clothing','wear','outfit','rain','water','flame','motion','rpm','spinning','حرارة','رطوبة','الجو','البس','لبس','مطر','حريق','حركة','دوران']
            if any(word in text for word in environment_words) and not any(w in text for w in ['turn','شغل','طفي','اقفل','افتح','set','enable','disable']):
                result=edge.snapshot()
                reply=' '.join(n['node_id']+': '+n['clothing']+' Readings: '+json.dumps(n.get('sensors',{}),ensure_ascii=False) for n in result['nodes']) or 'No Pi environmental sensor readings yet. Connect a Pi; no weather data is invented.'
                value=dict(id=body.request_id,user=body.message,reply=reply,engine='sensor_policy',tool='environment_readings',status='answered',result=result,created_at=stamp(),**metadata)
                await asyncio.to_thread(store.save_chat,actor,body.request_id,value);return value
            intent,engine=await ai.interpret(text,context)
            result={};reply='';status='answered'
            try:
                if intent.tool=='list_devices':
                    result={'devices':prototype_devices(store.devices())};reply='Registered devices: '+ '; '.join(f"{d['name']}: {d['state']} ({d['mode']})" for d in result['devices'])
                elif intent.tool=='get_device_state':
                    d=next((d for d in prototype_devices(store.devices()) if d['id']==intent.device_id),None)
                    if not d:raise HomeError('Unknown device. Choose one from Rooms & devices.')
                    result=d;reply=f"{d['mode']}: {d['name']} reported state {d['state']}; check Pi freshness for hardware."
                elif intent.tool=='get_sensor_readings':
                    snapshot=await runtime.snapshot();result={k:snapshot[k] for k in ['telemetry','status']}
                    t=snapshot.get('telemetry') or {};s=snapshot['status']
                    reading=lambda key,unit: str(t[key])+' '+unit if isinstance(t.get(key),(int,float)) else 'unavailable'
                    reply=f"Sensor source: {s['mode']}. Gas response: {reading('gas_adc_v','V')}; tilt: {reading('tilt_change_deg','degrees')}; vibration: {reading('vibration_rms_g','g')}. " + ('Readings are stale/unavailable.' if s.get('stale') else 'Reported alarms: '+json.dumps(t.get('alarms',{}))+'. Check sensor readiness; gas type/ppm and disaster prediction are unavailable.')

                elif intent.tool=='get_recent_events':
                    snapshot=await runtime.snapshot();result={'active_alarm_flags':(snapshot.get('telemetry') or {}).get('alarms',{}),'source':runtime.settings.mode,'stale':snapshot['status']['stale'],'recent_events':runtime.db.query('event',runtime.settings.mode,limit=5)};flags=result['active_alarm_flags'];active=[k.replace('_',' ') for k,v in flags.items() if v is True];reply=f"Source: {result['source']}. Reported active alarms: {', '.join(active) if active else 'none' if flags else 'unavailable'}. {len(result['recent_events'])} recent events are available in details. "+('Readings are stale; check the connection.' if result['stale'] else 'Check sensor readiness on the monitoring pages.')
                elif intent.tool=='get_command_status':
                    result=next((c for c in store.commands() if c['actor']==actor),{})
                    reply=result.get('message','No commands from this client yet.')
                elif intent.tool=='control_device':
                    if intent.delay_seconds:raise HomeError('A delayed action must be a schedule. Please repeat your request.')
                    result=store.command(intent.device_id,intent.action,body.request_id,actor);reply=result['message'];status=result['status']
                elif intent.tool=='create_schedule':
                    if not intent.delay_seconds:raise HomeError('Please specify a positive delay in seconds or minutes.')
                    result=store.schedule(intent.device_id,intent.action,utcnow()+timedelta(seconds=intent.delay_seconds),body.request_id,actor)
                    reply=f"Schedule saved: {result['device_id']} -> {result['action']} at {result['due_at']} (UTC). The laptop server must stay running; hardware execution requires an online commissioned Pi.";status='scheduled'
                elif intent.tool=='list_schedules':
                    result={'schedules':pending};reply=('SIMULATION schedules: '+ '; '.join(f"{p['device_id']} -> {p['action']} at {p['due_at']}" for p in pending[:5])+ ('; more in Schedules.' if len(pending)>5 else '')) if pending else 'No pending home schedules.'
                elif intent.tool in ['cancel_schedule','update_schedule']:
                    selected=[p for p in pending if (p['id']==intent.schedule_id if intent.schedule_id else p['device_id']==intent.device_id if intent.device_id else True)]
                    if len(selected)!=1:raise HomeError('Select one specific pending schedule from the Schedules page.')
                    result=store.edit_schedule(selected[0]['id'],actor,cancel=intent.tool=='cancel_schedule',
                              due=utcnow()+timedelta(seconds=intent.delay_seconds) if intent.delay_seconds else None)
                    reply=f"Schedule {result['id']}: {result['status']}; due {result['due_at']}.";status=result['status']
                else:
                    reply=(intent.clarification if engine!='local_ai' else '') or ('Please choose one registered device and action. Use Fan or Door; for a timer, give the delay. / حدد الجهاز والغرفة والوقت المطلوب.' if intent.tool=='clarify' else 'I can help with registered home devices, sensor readings, alerts and schedules only. / أقدر أساعدك في أجهزة البيت والقراءات والمواعيد فقط.')
                    status='clarification' if intent.tool=='clarify' else 'out_of_scope'
            except HomeError as e:reply=str(e);status='not_executed'
            value=dict(id=body.request_id,user=body.message,reply=reply,engine=engine,tool=intent.tool,
                       status=status,result=result,created_at=stamp(),**metadata)
            await asyncio.to_thread(store.save_chat,actor,body.request_id,value);changed();return value

    @router.get('/notifications')
    def notifications(since:str,actor=Depends(auth)):
        try:cutoff=datetime.fromisoformat(since.replace('Z','+00:00'));assert cutoff.tzinfo
        except Exception:raise HTTPException(422,'Use a timezone timestamp')
        notes = [dict(id=v['id'],timestamp=v['completed_at'],title='SIMULATION home action '+v['status'],message=v['message'])
                 for v in store.commands() if v.get('completed_at') and datetime.fromisoformat(v['completed_at'])>=cutoff]
        notes += [dict(id='schedule-'+v['id'],timestamp=v['finished_at'],title='SIMULATION schedule '+v['status'],message=v.get('message',''))
                  for v in store.schedules() if v['status']=='expired' and v.get('finished_at') and datetime.fromisoformat(v['finished_at'])>=cutoff]
        notes += [dict(id='offline-'+d['id']+'-'+d['last_update'],timestamp=d['last_update'],title='SIMULATION device offline',message=d['name']+' is offline. Commands will not silently replay.')
                  for d in store.devices() if not d['online'] and datetime.fromisoformat(d['last_update'])>=cutoff]
        notes += [dict(id='edge-'+e['id'],timestamp=e['timestamp'],title='Pi '+str(e.get('type','event')),message=str(e.get('message','Sensor/automation event'))+' · '+str(e.get('mode','unknown')))
                  for e in edge.snapshot()['events'] if e.get('type')!='motion_detected' and e.get('timestamp') and datetime.fromisoformat(e['timestamp'])>=cutoff]
        return sorted(notes,key=lambda n:n['timestamp'])[-100:]


    app.include_router(router)

    async def scheduler():
        last_prune = 0.0
        while True:
            if await asyncio.to_thread(store.tick):changed()
            if time.monotonic()-last_prune > 3600:
                await asyncio.to_thread(store.prune_chat)
                last_prune = time.monotonic()
            await asyncio.sleep(.5)
    return scheduler
