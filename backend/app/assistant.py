"""Local constrained intent extraction. Only the backend constructs action receipts."""
import asyncio
import json
import re
from pathlib import Path
from .command_text import prepare_request
from .prototype import prototype_devices
from typing import Literal
import httpx
from pydantic import BaseModel, ConfigDict, Field


class Intent(BaseModel):
    model_config = ConfigDict(extra='forbid')
    tool: Literal['list_devices','get_device_state','get_sensor_readings','control_device','create_schedule',
                  'list_schedules','cancel_schedule','update_schedule','get_command_status','get_recent_events','clarify','unsupported']
    device_id: str = ''
    action: Literal['','open','close','on','off','lock','unlock'] = ''
    delay_seconds: int = Field(default=0,ge=0,le=31536000)
    schedule_id: str = ''
    clarification: str = Field(default='',max_length=180)


class LocalAssistant:
    def __init__(self, store):
        self.store = store
        self.busy = asyncio.Lock()
        self.last_error = ''
        self.model_lock = json.loads((Path(__file__).resolve().parents[2]/'models/models.lock.json').read_text(encoding='utf-8'))

    async def status(self):
        cfg = self.store.ai_settings()
        try:
            async with httpx.AsyncClient(timeout=2,trust_env=False) as client:
                response = await client.get('http://127.0.0.1:11436/api/tags')
                response.raise_for_status()
            installed = [m['name'] for m in response.json().get('models',[])]
            matching = next((m for m in response.json().get('models',[]) if m['name']==cfg['model']),{})
            verified = cfg['model']==self.model_lock['model'] and matching.get('digest')==self.model_lock['digest']
            ready = cfg['enabled'] and verified
            return dict(**cfg, available=ready, runtime='Ollama (localhost only)', installed_models=installed,
                        state='ready' if ready else 'pinned model missing/mismatched or AI disabled', last_error=self.last_error,
                        gpu_budget_mib=4096, memory_note='20 GPU layers maximum; use CPU profile if total GPU use approaches 4 GB.')
        except Exception:
            return dict(**cfg,available=False,state='Ollama unavailable',runtime='Ollama',last_error=self.last_error,
                        gpu_budget_mib=4096,installed_models=[])

    async def interpret(self, text, context):
        prepared = prepare_request(text)
        if prepared.clarification:
            return Intent(tool='clarify',clarification=prepared.clarification), 'validation_guard'
        text = prepared.text
        prototype = prototype_devices(self.store.devices())
        door_id = next((d['id'] for d in prototype if d['name']=='Door'),'living-door')
        guarded = shortcuts(text,door_id)
        if guarded.tool == 'clarify':
            return guarded, 'validation_guard'
        cfg = self.store.ai_settings()
        if not cfg['enabled']:
            return shortcuts(text,door_id), 'command_shortcut'
        devices = [{k:d[k] for k in ['id','name','room','kind','capabilities','mode']} for d in prototype]
        prompt = '''You extract ONE smart-home intent as JSON. You are NOT a general assistant.
Correct obvious English/Arabic spelling or transcription errors only when the meaning is unambiguous.
Never change negation, ON versus OFF, open versus close, lock versus unlock, numbers, units or room choice.
For uncertain wording, an unknown device, conflicting actions or unclear timing use clarify, never guess.
Only use registered device IDs. Never invent success, sensor readings, code or tools.
Off-topic requests use unsupported. Questions about gas/tilt/shaking use get_sensor_readings.
This is a SMALL prototype with ONE fan and ONE servo door. Do not require room names.
Fan/living-ac: open or start means on; close or stop means off. AC is only a legacy fan alias.
Door means the device named Door in the supplied catalog. With open/close capabilities use
open/close; with lock/unlock capabilities use unlock/lock (confirmation is enforced by backend).
Never invent bedroom doors, room lights or extra hardware. Unknown rooms require clarify.
Unknown rooms/devices require clarify, not a guessed registered device.
Relative timers convert minutes/hours to delay_seconds. Never change safety alarm thresholds.
For a schedule cancellation/update use the supplied exact pending schedule ID only if unique.
Egyptian Arabic: اقفل الباب=close Door, افتح الباب=open Door. شغل المروحة=fan on, اقفل المروحة=fan off.
The AC is a demonstration fan. Fan, المروحة and مروحه map to living-ac. Never claim physical success.
طفي التكييف بعد ربع ساعة=create_schedule living-ac off 900 seconds.
Negated or hypothetical commands must not execute: use clarify.
Already in the requested state is a valid idempotent command. Do not clarify it.
Keep clarification under 120 characters. Never explain reasoning.
For Close the door or اقفل الباب use the catalog Door ID and its closing action.
For طفي التكييف بعد ربع ساعة output create_schedule, living-ac, off, 900.
JSON schema: ''' + json.dumps(Intent.model_json_schema())
        payload = dict(model=cfg['model'], stream=False, think=False, format=Intent.model_json_schema(), keep_alive='5m',
                       options=dict(temperature=0,num_ctx=cfg['num_ctx'],num_predict=220,num_gpu=cfg['num_gpu']),
                       messages=[{'role':'system','content':prompt}, {'role':'user','content':json.dumps({'devices':devices,'context':context,'request':text},ensure_ascii=False)}])
        try:
            async with httpx.AsyncClient(timeout=90,trust_env=False) as client:
                catalog = (await client.get('http://127.0.0.1:11436/api/tags',timeout=3)).json()
                matching = next((m for m in catalog.get('models',[]) if m['name']==cfg['model']),{})
                if cfg['model']!=self.model_lock['model'] or matching.get('digest')!=self.model_lock['digest']:
                    raise ValueError('Pinned model revision missing or mismatched')
                response = await client.post('http://127.0.0.1:11436/api/chat',json=payload)
                response.raise_for_status()
            intent = Intent.model_validate_json(response.json()['message']['content'])
            if guarded.tool == 'create_schedule' and (
                intent.tool != 'create_schedule' or
                (intent.device_id,intent.action,intent.delay_seconds) !=
                (guarded.device_id,guarded.action,guarded.delay_seconds)
            ):
                # A model must not drop/change an explicit, fully parsed delay.
                self.last_error = 'Model timing differed from the request; used the validated timer shortcut.'
                return guarded, 'command_shortcut'
            allowed={d['id'] for d in prototype}|{'living-lock'}
            if intent.tool in ('control_device','create_schedule','get_device_state') and intent.device_id not in allowed:
                return Intent(tool='clarify',clarification='Choose the prototype Fan or Door.'), 'validation_guard'
            self.last_error = ''
            return intent, 'local_ai'
        except Exception as error:
            self.last_error = type(error).__name__ + ': local AI request failed; check Ollama/model setup.'
            # A small documented command shortcut is visibly labeled, not claimed as AI.
            return shortcuts(text,door_id), 'command_shortcut'


def shortcuts(text,door_id='living-door'):
    """Conservative offline fallback, never a hidden replacement for a model."""
    prepared=prepare_request(text)
    if prepared.clarification:return Intent(tool='clarify',clarification=prepared.clarification)
    t = prepared.text
    if re.search(r"\b(don't|do not|never|if|suppose)\b|متقفل|متفتح|لو ",t):
        return Intent(tool='clarify',clarification='Please state one direct home command, without a condition or negation.')
    if any(x in t for x in ['schedule','timer','مواعيد','تايمر','مؤقت']):
        if any(x in t for x in ['cancel','الغي','الغي','الغاء','ألغي']): return Intent(tool='cancel_schedule')
        if not any(x in t for x in ['after','بعد']): return Intent(tool='list_schedules')
    if any(x in t for x in ['gas','reading','tilt','shaking','غاز','قراءة','اهتزاز','ميل']): return Intent(tool='get_sensor_readings')
    if any(x in t for x in ['alarm','event','انذار','إنذار','حوادث']): return Intent(tool='get_recent_events')
    if any(x in t for x in ['last command','succeed','اخر امر','آخر أمر']):return Intent(tool='get_command_status')
    if any(x in t for x in ['devices','offline','اجهزة','أجهزة']):return Intent(tool='list_devices')
    ident=''
    if re.search(r'\b(?:bedroom|light|lamp)\b|غرفة النوم|نور|لمبة|لمبه',t):return Intent(tool='clarify',clarification='This prototype has one fan and one door. Use Open the fan or Close the door.')
    if any(x in t for x in ['garage','kitchen','garden','bathroom','office','balcony','hallway','upstairs','downstairs','جراج','مطبخ','حمام','بلكونة','حديقة','مكتب']):return Intent(tool='clarify',clarification='That room/device is not registered. Choose an available device.')
    if re.search(r'\bac\b',t) or any(x in t for x in ['air conditioner','تكييف','التكييف','fan','مروحة','مروحه']):ident='living-ac'
    elif any(x in t for x in ['light','نور','لمبة','لمبه']):ident='bedroom-light'
    elif re.search(r'\b(?:lock|unlock)\b|(?:^|\s)(?:ال)?قفل(?:\s|$)',t):ident='living-lock'
    elif any(x in t for x in ['door','باب']):ident=door_id
    if ident:
        if any(x in t for x in ['status','state','حالة','حاله']):return Intent(tool='get_device_state',device_id=ident)
        action=''
        if ident=='living-lock':
            action='unlock' if re.search(r'\b(?:unlock|open)\b|افتح|فتح',t) else 'lock' if re.search(r'\b(?:lock|close)\b|اقفل|اغلق',t) else ''
        elif 'door' in ident:
            action='close' if re.search(r'\bclose\b|اقفل|اغلق',t) else 'open' if re.search(r'\bopen\b|افتح',t) else ''
        else:
            action='off' if re.search(r'\b(?:off|close|stop)\b|طفي|اطفي|اطفئ|اقفل|اغلق',t) else 'on' if re.search(r'\b(?:on|open|start)\b|شغل|افتح',t) else ''
        if action:
            delay=0
            if 'after' in t or 'بعد' in t:
                if 'ربع ساعة' in t:delay=900
                elif 'نص ساعة' in t:delay=1800
                else:
                    match=re.search(r'(\d+)\s*(seconds?|secs?|ثانية|ثواني|minutes?|mins?|دقيقة|دقائق|hours?|ساعة|ساعات)',t)
                    if match:
                        unit=match[2];delay=int(match[1])*(3600 if unit.startswith('hour') or unit in ['ساعة','ساعات'] else 1 if unit.startswith(('sec','ث')) else 60)
                if not delay:return Intent(tool='clarify',clarification='Please give the delay as a number of seconds or minutes.')
            return Intent(tool='create_schedule' if delay else 'control_device',device_id=ident,action=action,delay_seconds=delay)
    return Intent(tool='unsupported',clarification='I help with registered home devices, sensor readings, alerts and timers. / أقدر أساعدك في أجهزة البيت والقراءات والمواعيد.')
