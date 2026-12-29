"""Authenticated outbound Pi link, durable commands and commissioning registry."""
import asyncio
import hashlib
import json
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime,timezone
from fastapi import Depends,HTTPException,WebSocket,WebSocketDisconnect
from pydantic import BaseModel,ConfigDict,Field
from edge.policy import validate_rule,valid_sample,clothing
from .home_store import HomeError,stamp


class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid')

class Enroll(Strict):
    node_id:str=Field(pattern=r'^[a-zA-Z0-9_-]{1,40}$')

class Binding(Enroll):
    device_id:str
    output:str
    enabled:bool=True
    simulation:bool=False


class EdgeStore:
    def __init__(self,path):
        self.path=str(path)
        with self.db() as d:
            d.executescript('''CREATE TABLE IF NOT EXISTS edge_nodes(id TEXT PRIMARY KEY,token TEXT,last REAL DEFAULT 0,body TEXT DEFAULT '{}');
CREATE TABLE IF NOT EXISTS edge_bindings(device TEXT PRIMARY KEY,node TEXT,output TEXT);
CREATE TABLE IF NOT EXISTS edge_queue(id TEXT PRIMARY KEY,node TEXT,body TEXT);
CREATE TABLE IF NOT EXISTS edge_events(id TEXT PRIMARY KEY,node TEXT,created REAL,body TEXT);
CREATE TABLE IF NOT EXISTS edge_rules(node TEXT PRIMARY KEY,body TEXT);
CREATE TABLE IF NOT EXISTS edge_tags(node TEXT,id TEXT,name TEXT,PRIMARY KEY(node,id));
INSERT OR IGNORE INTO migrations VALUES(4);''')

    @contextmanager
    def db(self):
        connection=sqlite3.connect(self.path,timeout=10)
        try:
            with connection:yield connection
        finally:connection.close()

    def enroll(self,node):
        token=secrets.token_urlsafe(32)
        with self.db() as d:
            if d.execute('SELECT 1 FROM edge_nodes WHERE id=?',(node,)).fetchone():raise HomeError('Node already exists; revoke before reenrolling.')
            d.execute('INSERT INTO edge_nodes(id,token) VALUES(?,?)',(node,hashlib.sha256(token.encode()).hexdigest()))
        return dict(node_id=node,token=token,note='Copy this once into the Pi configuration; keep it private.')

    def authorize(self,node,token):
        with self.db() as d:r=d.execute('SELECT token FROM edge_nodes WHERE id=?',(node,)).fetchone()
        return bool(r and secrets.compare_digest(r[0],hashlib.sha256(token.encode()).hexdigest()))

    def nodes(self):
        with self.db() as d:rows=d.execute('SELECT id,last,body FROM edge_nodes').fetchall()
        return [dict(node_id=n,last_received=last,online=time.time()-last<20,**json.loads(body)) for n,last,body in rows]

    def bind(self,v):
        with self.db() as d:
            d.execute('BEGIN IMMEDIATE')
            r=d.execute('SELECT body FROM home_devices WHERE id=?',(v.device_id,)).fetchone()
            if not r:raise HomeError('Unknown home device')
            device=json.loads(r[0])
            if v.enabled:
                n=d.execute('SELECT last,body FROM edge_nodes WHERE id=?',(v.node_id,)).fetchone()
                if not n or time.time()-n[0]>20:raise HomeError('Connect the Pi before commissioning.')
                info=json.loads(n[1]);outputs=info.get('outputs',{})
                if not (v.simulation and info.get('mode')=='simulation') and (info.get('mode')!='hardware' or not outputs.get(v.output,{}).get('commissioned')):raise HomeError('Output is not physically commissioned on the Pi. Use explicit demo binding for software tests.')
                expected={'living-ac':'fan','living-door':'servo','living-lock':'servo'}
                if expected.get(v.device_id)!=v.output:raise HomeError('Only AC->fan or one door/lock->servo is supported.')
                duplicate=d.execute('SELECT device FROM edge_bindings WHERE node=? AND output=? AND device!=?',(v.node_id,v.output,v.device_id)).fetchone()
                if duplicate:raise HomeError('One actuator cannot be independently assigned twice.')
                d.execute('INSERT OR REPLACE INTO edge_bindings VALUES(?,?,?)',(v.device_id,v.node_id,v.output))
                device.update(mode='edge_simulation' if v.simulation else 'hardware',state='unknown',online=True)
            else:
                d.execute('DELETE FROM edge_bindings WHERE device=?',(v.device_id,));device.update(mode='simulation',state='unknown',online=True)
            d.execute('UPDATE home_devices SET body=? WHERE id=?',(json.dumps(device),v.device_id))
        return device

    def enqueue(self,db,command):
        row=db.execute('SELECT node,output FROM edge_bindings WHERE device=?',(command['device_id'],)).fetchone()
        if not row:raise HomeError('Hardware binding missing')
        node,output=row;n=db.execute('SELECT last,body FROM edge_nodes WHERE id=?',(node,)).fetchone()
        if not n or time.time()-n[0]>20:
            command.update(status='failed',message='Pi offline. No deferred replay.',completed_at=stamp());return
        device=json.loads(db.execute('SELECT body FROM home_devices WHERE id=?',(command['device_id'],)).fetchone()[0])
        command.update(mode=device['mode'],edge_node=node,status='queued',state_verified=False,message='Queued for Pi acknowledgment; physical result is not verified.')
        command.setdefault('expires_at',datetime.fromtimestamp(time.time()+30,timezone.utc).isoformat())
        item=dict(id=command['id'],output=output,action=command['action'],expires_at=command['expires_at'])
        db.execute('INSERT OR IGNORE INTO edge_queue VALUES(?,?,?)',(item['id'],node,json.dumps(item)))

    def queue_schedule(self,db,schedule):
        cid='timer-'+secrets.token_hex(12)
        expires=datetime.fromisoformat(schedule['due_at']).timestamp()+30
        command=dict(id=cid,actor=schedule['actor'],device_id=schedule['device_id'],action=schedule['action'],created_at=stamp(),expires_at=datetime.fromtimestamp(expires,timezone.utc).isoformat(),schedule_id=schedule['id'],state_verified=False)
        self.enqueue(db,command)
        if command['status']=='failed':raise HomeError('Connect the Pi before creating an offline-capable timer.')
        row=db.execute('SELECT body FROM edge_queue WHERE id=?',(cid,)).fetchone();body=json.loads(row[0]);body.update(kind='schedule',due_at=schedule['due_at'])
        db.execute('UPDATE edge_queue SET body=? WHERE id=?',(json.dumps(body),cid))
        db.execute('INSERT INTO home_commands VALUES(?,?,?,?)',(cid,schedule['actor'],stamp(),json.dumps(command)))
        schedule.update(command_id=cid,status='sent',mode=command['mode'])
        return schedule

    def cancel_schedule(self,db,schedule):
        cid=schedule.get('command_id')
        if not cid:return
        row=db.execute('SELECT body FROM home_commands WHERE id=?',(cid,)).fetchone()
        if not row:return
        cmd=json.loads(row[0]);node=cmd.get('edge_node')
        n=db.execute('SELECT last FROM edge_nodes WHERE id=?',(node,)).fetchone()
        if not n or time.time()-n[0]>20:raise HomeError('Pi offline: cancellation cannot be guaranteed. Reconnect before editing.')
        # Keep an unacknowledged timer ahead of its cancellation. It may already
        # be in flight, or may not have reached the Pi yet. Ordered delivery lets
        # the existing agent accept it and then cancel it in the same batch.
        control=dict(id=secrets.token_hex(16),kind='cancel',job_id=cid,schedule_id=schedule['id'],expires_at=datetime.fromtimestamp(time.time()+30,timezone.utc).isoformat())
        db.execute('INSERT INTO edge_queue VALUES(?,?,?)',(control['id'],node,json.dumps(control)))

    def rule(self,node,value=None):
        with self.db() as d:
            if not d.execute('SELECT 1 FROM edge_nodes WHERE id=?',(node,)).fetchone():raise HomeError('Unknown Pi')
            if value is not None:
                r=validate_rule(value);d.execute('INSERT OR REPLACE INTO edge_rules VALUES(?,?)',(node,json.dumps(r)));return r
            row=d.execute('SELECT body FROM edge_rules WHERE node=?',(node,)).fetchone()
        return validate_rule(json.loads(row[0]) if row else {})

    def receive(self,node,body):
        # Bounded payload; only declared outputs and validated scalar measurements are persisted.
        sample=valid_sample(body.get('sensors',{}));outputs={}
        try:
            measured=datetime.fromisoformat(body['measured_at']).timestamp()
            if not -5<=time.time()-measured<=30:sample=valid_sample({})
        except (KeyError,ValueError,TypeError):sample=valid_sample({})
        for key in ['fan','servo']:
            source=body.get('outputs',{}).get(key,{})
            outputs[key]=dict(commissioned=source.get('commissioned') is True,state=str(source.get('state','unknown'))[:30])
        info=dict(mode='hardware' if body.get('mode')=='hardware' else 'simulation',sensors=sample,outputs=outputs,measured_at=str(body.get('measured_at',''))[:50],diagnostics=str(body.get('diagnostics',''))[:500])
        if info['mode']=='hardware' and body.get('legacy'):
            from .models import Telemetry,clean
            try:
                legacy=Telemetry.model_validate(clean(body['legacy'])).model_dump()
                if legacy['source']=='hardware' and abs(time.time()-datetime.fromisoformat(legacy['timestamp']).timestamp())<30:info['legacy']=legacy
            except ValueError:pass
        with self.db() as d:
            d.execute('BEGIN IMMEDIATE')
            d.execute('UPDATE edge_nodes SET last=?,body=? WHERE id=?',(time.time(),json.dumps(info),node))
            for event in body.get('events',[])[:100]:
                if isinstance(event,dict) and isinstance(event.get('id'),str):
                    d.execute('INSERT OR IGNORE INTO edge_events VALUES(?,?,?,?)',(event['id'][:100],node,time.time(),json.dumps(event)[:4000]))
            for receipt in body.get('receipts',[])[:100]:
                cid=receipt.get('id');queued=d.execute('SELECT body FROM edge_queue WHERE id=? AND node=?',(cid,node)).fetchone()
                r=d.execute('SELECT body FROM home_commands WHERE id=?',(cid,)).fetchone()
                if not r:
                    if queued:
                        control=json.loads(queued[0])
                        if control.get('kind')=='cancel':
                            sr=d.execute('SELECT body FROM home_schedules WHERE id=?',(control.get('schedule_id'),)).fetchone()
                            if sr:
                                schedule=json.loads(sr[0])
                                if schedule.get('command_id')==control['job_id']:
                                    schedule.update(status='cancelled' if receipt.get('status')=='acknowledged' else 'failed',message=str(receipt.get('message','Cancellation outcome unknown')))
                                    d.execute('UPDATE home_schedules SET status=?,body=? WHERE id=?',(schedule['status'],json.dumps(schedule),schedule['id']))
                        d.execute('DELETE FROM edge_queue WHERE id=? AND node=?',(cid,node))
                    continue
                cmd=json.loads(r[0])
                if cmd.get('edge_node')!=node:continue
                if cmd['status'] not in ['queued','sent','scheduled']:continue
                if receipt.get('status')=='accepted':
                    cmd.update(status='scheduled',message='Timer accepted and persisted on Pi.')
                    d.execute('UPDATE home_commands SET body=? WHERE id=?',(json.dumps(cmd),cid));d.execute('DELETE FROM edge_queue WHERE id=?',(cid,));continue
                status='acknowledged' if receipt.get('status')=='acknowledged' else 'failed'
                cmd.update(status=status,state_verified=False,completed_at=stamp(),message=str(receipt.get('message','Pi reported output command; no position or speed feedback.'))[:400])
                d.execute('UPDATE home_commands SET body=? WHERE id=?',(json.dumps(cmd),cid));d.execute('DELETE FROM edge_queue WHERE id=?',(cid,))
                if cmd.get('schedule_id'):
                    sr=d.execute('SELECT body FROM home_schedules WHERE id=?',(cmd['schedule_id'],)).fetchone()
                    if sr:
                        schedule=json.loads(sr[0]);schedule.update(status='completed' if status=='acknowledged' else 'failed',message=cmd['message'])
                        d.execute('UPDATE home_schedules SET status=?,body=? WHERE id=?',(schedule['status'],json.dumps(schedule),schedule['id']))
            for device,output in d.execute('SELECT device,output FROM edge_bindings WHERE node=?',(node,)).fetchall():
                r=d.execute('SELECT body FROM home_devices WHERE id=?',(device,)).fetchone();v=json.loads(r[0]);v.update(state=outputs.get(output,{}).get('state','unknown'),online=True,last_update=stamp());d.execute('UPDATE home_devices SET body=? WHERE id=?',(json.dumps(v),device))
            d.execute('DELETE FROM edge_events WHERE created<?',(time.time()-30*86400,))

    def pending(self,node):
        result=[]
        with self.db() as d:
            for cid,raw in d.execute('SELECT id,body FROM edge_queue WHERE node=? ORDER BY rowid',(node,)).fetchall():
                v=json.loads(raw)
                if datetime.fromisoformat(v['expires_at']).timestamp()<time.time():
                    r=d.execute('SELECT body FROM home_commands WHERE id=?',(cid,)).fetchone()
                    if r:
                        cmd=json.loads(r[0]);cmd.update(status='expired',completed_at=stamp(),message='Hardware command expired. It will not be replayed.');d.execute('UPDATE home_commands SET body=? WHERE id=?',(json.dumps(cmd),cid))
                    d.execute('DELETE FROM edge_queue WHERE id=?',(cid,))
                else:result.append(v)
        return result[:30]

    def snapshot(self):
        nodes=self.nodes()
        for n in nodes:self.pending(n['node_id'])
        with self.db() as d:events=[json.loads(r[0]) for r in d.execute('SELECT body FROM edge_events ORDER BY created DESC LIMIT 100')]
        for n in nodes:
            n['rule']=self.rule(n['node_id']);n['clothing']=clothing(n.get('sensors',{}),n['online'])
        return dict(nodes=nodes,events=events,note='Only commissioned outputs can be bound. Acknowledgment is not physical feedback.')


def attach_edge(app,store,auth,runtime):
    edge=EdgeStore(store.path);store.edge=edge;app.state.edge=edge
    runtime.edge=edge
    @app.post('/api/edge/source/{node}')
    async def source(node:str,actor=Depends(auth)):
        selected=next((n for n in edge.nodes() if n['node_id']==node and n['online'] and n.get('mode')=='hardware'),None)
        if not selected:raise HTTPException(409,'Connect a hardware-mode Pi first. No readings were invented.')
        async with runtime.lock:
            runtime.settings.edge_node=node;runtime.settings.mode='hardware';runtime.latest=runtime.analysis=None
            runtime.db.settings(runtime.settings.model_dump());runtime.revision+=1
        return {'selected':node,'note':'Legacy monitoring uses only validated hardware telemetry from this Pi.'}
    @app.get('/api/edge/state')
    def state(actor=Depends(auth)):return edge.snapshot()
    @app.post('/api/edge/enroll')
    def enroll(v:Enroll,actor=Depends(auth)):
        try:return edge.enroll(v.node_id)
        except HomeError as e:raise HTTPException(409,str(e))
    @app.delete('/api/edge/nodes/{node}')
    def revoke(node:str,actor=Depends(auth)):
        with edge.db() as d:d.execute('UPDATE edge_nodes SET token=? WHERE id=?',(secrets.token_hex(32),node))
        return {'revoked':node}
    @app.post('/api/edge/bind')
    def bind(v:Binding,actor=Depends(auth)):
        try:return edge.bind(v)
        except HomeError as e:raise HTTPException(409,str(e))
    @app.put('/api/edge/rules/{node}')
    def rule(node:str,v:dict,actor=Depends(auth)):
        try:return edge.rule(node,v)
        except ValueError as e:raise HTTPException(422,str(e))
    @app.put('/api/edge/tags/{node}/{tag}')
    def tag(node:str,tag:str,v:dict,actor=Depends(auth)):
        import re
        if not re.fullmatch('[a-f0-9]{64}',tag):raise HTTPException(422,'Use the tag SHA256 identifier from access events')
        with edge.db() as d:
            if v.get('enabled') is True:d.execute('INSERT OR REPLACE INTO edge_tags VALUES(?,?,?)',(node,tag,str(v.get('name','Tag'))[:60]))
            else:d.execute('DELETE FROM edge_tags WHERE node=? AND id=?',(node,tag))
        return {'updated':True}
    @app.post('/api/edge/resume/{node}')
    def resume(node:str,actor=Depends(auth)):
        ident=secrets.token_hex(16)
        with edge.db() as d:
            body=dict(id=ident,kind='resume_auto',expires_at=datetime.fromtimestamp(time.time()+30,timezone.utc).isoformat())
            d.execute('INSERT INTO edge_queue VALUES(?,?,?)',(ident,node,json.dumps(body)))
        return {'status':'queued','message':'Resume request queued; wait for Pi report.'}
    @app.websocket('/ws/pi')
    async def pi(ws:WebSocket):
        await ws.accept();node=None
        try:
            hello=json.loads(await asyncio.wait_for(ws.receive_text(),10));node=hello.get('node_id','');token=hello.get('token','')
            if not edge.authorize(node,token):await ws.close(code=1008);return
            while True:
                raw=await asyncio.wait_for(ws.receive_text(),20)
                if len(raw)>64000:await ws.close(code=1009);return
                if not edge.authorize(node,token):await ws.close(code=1008);return
                body=json.loads(raw);await asyncio.to_thread(edge.receive,node,body)
                with edge.db() as d:tags=dict(d.execute('SELECT id,name FROM edge_tags WHERE node=?',(node,)).fetchall())
                await ws.send_json(dict(commands=edge.pending(node),rule=edge.rule(node),tags=tags))
        except (WebSocketDisconnect,TimeoutError,ValueError,KeyError,TypeError):pass
