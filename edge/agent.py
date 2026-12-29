"""Outbound Pi agent with durable receipts, local cooling and optional GPIO drivers.

Run: python -m edge.agent --config pi-config.json
Hardware libraries are imported only in explicitly commissioned hardware mode.
"""
import argparse
import asyncio
import csv
import hashlib
import json
import math
import os
import sqlite3
import time
import uuid
from datetime import datetime,timezone
from pathlib import Path
from .policy import Cooling,valid_sample,clothing,validate_rule,rpm_from_pulses
import threading


def now():return datetime.now(timezone.utc).isoformat()


class IO:
    def __init__(self,config):
        self.config=config;self.hardware=config.get('mode')=='hardware';self.devices={};self.state={'fan':'unknown','servo':'unknown'};self.dht=None;self.rfid=None;self.last_servo=0;self.legacy=None
        self.rpm_count=0;self.rpm_lock=threading.Lock();self.rpm_last=time.monotonic();self.rpm=None;self.started=time.monotonic();self.fan_changed=self.started
        fan=config.get('hardware',{}).get('fan',{});tach=config.get('hardware',{}).get('tach',{})
        if fan.get('control_mode','on_off') not in ['on_off','switched_dc']:raise ValueError('Fan supports ON/OFF only; PWM speed control has been removed.')
        if tach.get('enabled'):raise ValueError('RPM feedback is disabled in this ON/OFF-only fan setup.')
        if self.hardware and fan.get('enabled') and fan.get('commissioned'):
            if fan.get('switch_type') not in ['relay','mosfet','transistor'] or not fan.get('electrical_verified') or type(fan.get('active_high')) is not bool:
                raise ValueError('Identify and verify the replacement switching module and its polarity before commissioning the fan.')
        if not 1<=tach.get('pulses_per_revolution',2)<=8:raise ValueError('Invalid tach pulses/revolution')
        pins=[]
        for name,v in config.get('hardware',{}).items():
            if v.get('enabled'):
                pin=v.get('pin')
                if name!='rfid' and (type(pin) is not int or not 0<=pin<=27):raise ValueError('Set a valid BCM pin for '+name)
                if pin in pins:raise ValueError('Conflicting GPIO assignments')
                if pin is not None:pins.append(pin)
        if not self.hardware:return
        from gpiozero import OutputDevice,DigitalInputDevice,AngularServo
        for name in ['fan','led','buzzer']:
            v=config.get('hardware',{}).get(name,{})
            if v.get('enabled') and v.get('commissioned'):
                self.devices[name]=OutputDevice(v['pin'],active_high=v.get('active_high',True),initial_value=False)
                if name=='fan':self.state[name]='off'
        for name in ['water','flame','pir','tach']:
            v=config.get('hardware',{}).get(name,{})
            if v.get('enabled'):self.devices[name]=DigitalInputDevice(v['pin'],pull_up=v.get('pull_up',False))
        if 'tach' in self.devices:
            def pulse():
                with self.rpm_lock:self.rpm_count+=1
            self.devices['tach'].when_activated=pulse
        v=config.get('hardware',{}).get('servo',{})
        if v.get('enabled') and v.get('commissioned'):
            if not 0<=v['closed_angle']<=180 or not 0<=v['open_angle']<=180:raise ValueError('Servo angle limits 0..180')
            self.devices['servo']=AngularServo(v['pin'],min_angle=0,max_angle=180,initial_angle=None,
                min_pulse_width=v.get('min_pulse_ms',1)/1000,max_pulse_width=v.get('max_pulse_ms',2)/1000)
        v=config.get('hardware',{}).get('dht',{})
        if v.get('enabled'):
            import board,adafruit_dht
            self.dht=adafruit_dht.DHT11(getattr(board,'D'+str(v['pin'])),use_pulseio=False)
        v=config.get('hardware',{}).get('rfid',{})
        if v.get('enabled'):
            from mfrc522 import SimpleMFRC522
            self.rfid=SimpleMFRC522()

    def outputs(self):
        return {k:dict(commissioned=self.hardware and k in self.devices,state=v) for k,v in self.state.items()}

    def read(self):
        diagnostics=[];sample={};tag=None
        if not self.hardware:
            sample=dict(self.config.get('demo',{}))
            demo=self.config.get('demo_file')
            if demo:
                try:sample=json.loads(Path(demo).read_text())
                except (OSError,ValueError):diagnostics.append('Demo file unavailable; using configured sample')
        else:
            if self.dht:
                try:sample.update(temperature_c=self.dht.temperature,humidity_pct=self.dht.humidity)
                except (RuntimeError,OverflowError) as e:diagnostics.append('DHT read unavailable: '+type(e).__name__)
            for key,name in [('water_detected','water'),('possible_flame','flame'),('motion_detected','pir')]:
                if name in self.devices:
                    if name=='pir' and time.monotonic()-self.started<self.config['hardware'][name].get('warmup_s',60):
                        sample[key]=None;diagnostics.append('PIR warming up')
                    else:sample[key]=bool(self.devices[name].value)==self.config['hardware'][name].get('active_high',True)
            if 'tach' in self.devices:
                elapsed=time.monotonic()-self.rpm_last
                if elapsed>=1:
                    with self.rpm_lock:count=self.rpm_count;self.rpm_count=0
                    self.rpm_last=time.monotonic()
                    self.rpm=rpm_from_pulses(count,elapsed,self.config['hardware']['tach'].get('pulses_per_revolution',2))
                sample['fan_rpm']=self.rpm
                sample['fan_spinning']=self.rpm>self.config['hardware']['tach'].get('minimum_rpm',100) if self.rpm is not None else None
            if self.rfid:
                try:
                    uid,_=self.rfid.read_no_block()
                    if uid is not None:tag=hashlib.sha256(str(uid).encode()).hexdigest()
                except Exception as e:diagnostics.append('RFID unavailable: '+type(e).__name__)
            # Preserve the existing embedded sensor writer; merge only fresh compatible logs.
            folder=self.config.get('legacy_data_dir')
            if folder:
                try:
                    files=sorted(Path(folder).glob('telemetry-*.csv'))
                    if files:
                        with files[-1].open() as f:rows=list(csv.DictReader(f))[-1:]
                        if rows:
                            r=rows[-1];ts=datetime.fromisoformat(r['timestamp'].replace('Z','+00:00'))
                            if abs(time.time()-ts.timestamp())<=30:
                                legacy={}
                                for column,value in r.items():
                                    cursor=legacy;parts=column.split('.')
                                    for part in parts[:-1]:cursor=cursor.setdefault(part,{})
                                    try:cursor[parts[-1]]=json.loads(value)
                                    except (ValueError,TypeError):cursor[parts[-1]]=value
                                if legacy.get('source')=='hardware':self.legacy=legacy
                                for k in ['gas_adc_v','vibration_rms_g','tilt_change_deg']:
                                    try:sample[k]=float(r[k])
                                    except (KeyError,ValueError):pass
                                for source,dest in [('alarms.gas','gas_alarm'),('alarms.suspected_earthquake','vibration_alarm'),('alarms.tilt','tilt_alarm')]:
                                    if source in r:sample[dest]=r[source].lower() in ['true','1']
                except (OSError,ValueError,KeyError):diagnostics.append('Legacy sensor logs unavailable')
        sample.pop('fan_rpm',None);sample.pop('fan_spinning',None)
        return valid_sample(sample),tag,'; '.join(diagnostics)

    def apply(self,output,action):
        if output not in ['fan','servo']:raise ValueError('Unsupported actuator')
        if output=='fan' and action not in ['on','off']:raise ValueError('Unsupported fan action')
        if output=='servo' and action not in ['open','close','lock','unlock']:raise ValueError('Unsupported servo action')
        if self.hardware and output not in self.devices:raise ValueError('Output is not commissioned; no GPIO command issued')
        if output=='fan':
            if self.hardware:self.devices[output].on() if action=='on' else self.devices[output].off()
            self.state[output]=action
            self.fan_changed=time.monotonic()
        else:
            if time.monotonic()-self.last_servo<2:raise ValueError('Servo movement is busy; retry after the minimum movement interval')
            v=self.config.get('hardware',{}).get('servo',{})
            if self.hardware:self.devices[output].angle=v['open_angle'] if action in ['open','unlock'] else v['closed_angle']
            self.state[output]='open' if action in ['open','unlock'] else 'closed'
            self.last_servo=time.monotonic()


class Agent:
    def __init__(self,config):
        self.config=config;self.io=IO(config);self.path=Path(config.get('state_dir','edge-data'));self.path.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(self.path/'edge.sqlite3')
        self.db.executescript('''CREATE TABLE IF NOT EXISTS receipts(id TEXT PRIMARY KEY,body TEXT);
CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,body TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,body TEXT);
CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,body TEXT);''')
        row=self.db.execute("SELECT body FROM settings WHERE key='rule'").fetchone()
        self.cooling=Cooling(json.loads(row[0]) if row else config.get('rule',{}));self.tags={};self.alerts={};self.candidates={};self.last_tag={};self.last_sample={};self.servo_return=None;self.diag=''
        row=self.db.execute("SELECT body FROM settings WHERE key='tags'").fetchone()
        if row:self.tags=json.loads(row[0])
        # A crash after marking a command in progress cannot replay a servo movement.
        for cid,raw in self.db.execute('SELECT id,body FROM receipts').fetchall():
            r=json.loads(raw)
            if r.get('status')=='in_progress':self.receipt(cid,'failed','Restart interrupted command; output state unknown. No replay.')
        row=self.db.execute("SELECT body FROM settings WHERE key='override_until'").fetchone()
        if row:self.cooling.override_until=time.monotonic()+max(0,json.loads(row[0])-time.time())

    def setting(self,key,value):
        with self.db:self.db.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(key,json.dumps(value)))

    def event(self,kind,message,**extra):
        value=dict(id=uuid.uuid4().hex,timestamp=now(),type=kind,message=message,mode=self.config.get('mode','simulation'),**extra)
        with self.db:
            self.db.execute('INSERT INTO events VALUES(?,?)',(value['id'],json.dumps(value)))
            self.db.execute('DELETE FROM events WHERE rowid NOT IN (SELECT rowid FROM events ORDER BY rowid DESC LIMIT 2000)')

    def receipt(self,cid,status,message):
        r=dict(id=cid,status=status,message=message)
        with self.db:self.db.execute('INSERT OR REPLACE INTO receipts VALUES(?,?)',(cid,json.dumps(r)))
        return r

    def command(self,v):
        cid=v['id'];r=self.db.execute('SELECT body FROM receipts WHERE id=?',(cid,)).fetchone()
        if r:return json.loads(r[0])
        try:
            if datetime.fromisoformat(v['expires_at']).timestamp()<time.time():raise ValueError('Command expired')
            if v.get('kind')=='schedule':
                with self.db:self.db.execute('INSERT OR IGNORE INTO jobs VALUES(?,?)',(cid,json.dumps(v)))
                return self.receipt(cid,'accepted','Timer persisted on Pi')
            if v.get('kind')=='cancel':
                with self.db:deleted=self.db.execute('DELETE FROM jobs WHERE id=?',(v['job_id'],)).rowcount
                if not deleted:raise ValueError('Timer is no longer pending; it may have already executed.')
                return self.receipt(cid,'acknowledged','Local timer cancelled')
            if v.get('kind')=='resume_auto':
                self.cooling.override_until=0;self.setting('override_until',0)
                return self.receipt(cid,'acknowledged','Manual override cleared; approved local rule controls cooling.')
            if v['output']=='fan' and v['action']=='on' and (self.last_sample.get('gas_alarm') or self.last_sample.get('possible_flame')):
                raise ValueError('Fan start blocked during gas/flame indication.')
            self.receipt(cid,'in_progress','Command accepted; execution outcome pending')
            self.io.apply(v['output'],v['action'])
            if v['output']=='fan':
                duration=self.cooling.rule['override_s'];self.cooling.override_until=time.monotonic()+duration;self.setting('override_until',time.time()+duration)
            self.event('command','Output commanded; no physical feedback.',command_id=cid)
            return self.receipt(cid,'acknowledged','Output command applied; no physical position or fan-speed feedback. Mode: '+self.config.get('mode','simulation'))
        except Exception as e:return self.receipt(cid,'failed',str(e)[:250])

    def tick(self):
        sample,tag,self.diag=self.io.read();self.last_sample=sample;t=time.monotonic()
        for key in ['water_detected','possible_flame','gas_alarm','vibration_alarm','tilt_alarm']:
            value=sample.get(key)
            if value is None:continue
            if self.candidates.get(key,(None,))[0]!=value:self.candidates[key]=(value,t)
            if t-self.candidates[key][1]>=2 and self.alerts.get(key)!=value:
                self.alerts[key]=value;self.event(key,('Active' if value else 'Cleared')+' sensor indication',active=value)
        motion=sample.get('motion_detected')
        if motion is not None and self.alerts.get('motion_detected')!=motion:
            self.alerts['motion_detected']=motion
            self.event('motion_detected','Motion detected' if motion else 'Motion signal cleared; not proof of an empty room',active=motion)
            if motion and self.cooling.rule['motion_armed']:self.event('motion_alert','Movement while motion alerts are armed',active=True)
        stalled=sample.get('fan_spinning') is False and self.io.state['fan']=='on' and t-self.io.fan_changed>10
        if sample.get('fan_spinning') is not None and self.alerts.get('fan_stall')!=stalled:
            self.alerts['fan_stall']=stalled
            self.event('fan_stall','No rotation feedback while fan is commanded ON; check fan/sensor/wiring' if stalled else 'Fan feedback fault cleared',active=stalled)
        runon=sample.get('fan_spinning') is True and self.io.state['fan']=='off' and t-self.io.fan_changed>10
        if sample.get('fan_spinning') is not None and self.alerts.get('fan_runon')!=runon:
            self.alerts['fan_runon']=runon
            self.event('fan_runon','Rotation continues after OFF command; fan may have a minimum speed or control fault' if runon else 'Fan run-on indication cleared',active=runon)
        alarm=any(self.alerts.get(k) for k in ['possible_flame','gas_alarm','vibration_alarm','tilt_alarm'])
        for key in ['led','buzzer']:
            if key in self.io.devices:self.io.devices[key].on() if alarm else self.io.devices[key].off()
        action=self.cooling.decide(sample,self.io.state['fan'])
        if action:
            try:self.io.apply('fan',action);self.event('cooling','Fan '+action+' requested by temperature rule',temperature_c=sample['temperature_c'],rule=self.cooling.rule)
            except ValueError as e:self.event('output_failure',str(e))
        if tag and t-self.last_tag.get(tag,-100)>10:
            self.last_tag[tag]=t;allowed=tag in self.tags;self.event('access','Authorized tag' if allowed else 'Unknown or revoked tag',tag_hash=tag,authorized=allowed)
            if allowed and self.config.get('rfid_access_enabled',False):
                try:
                    self.io.apply('servo','open');self.servo_return=t+max(2,self.config.get('servo_return_s',5))
                except ValueError as e:self.event('output_failure',str(e))
        if self.servo_return and t>=self.servo_return:
            self.servo_return=None
            try:self.io.apply('servo','close')
            except ValueError as e:self.event('output_failure',str(e))
        for cid,raw in self.db.execute('SELECT id,body FROM jobs').fetchall():
            job=json.loads(raw)
            if datetime.fromisoformat(job['due_at']).timestamp()<=time.time():
                with self.db:self.db.execute('DELETE FROM jobs WHERE id=?',(cid,))
                with self.db:self.db.execute("DELETE FROM receipts WHERE id=? AND json_extract(body,'$.status')='accepted'",(cid,))
                self.command({**job,'kind':'command'})
        with self.db:
            self.db.execute('DELETE FROM receipts WHERE rowid NOT IN (SELECT rowid FROM receipts ORDER BY rowid DESC LIMIT 5000)')

    def packet(self):
        return dict(mode=self.config.get('mode','simulation'),measured_at=now(),sensors=self.last_sample,legacy=self.io.legacy,outputs=self.io.outputs(),diagnostics=self.diag,
                    events=[json.loads(v[0]) for v in self.db.execute('SELECT body FROM events LIMIT 100')],
                    receipts=[json.loads(v[0]) for v in self.db.execute("SELECT body FROM receipts WHERE COALESCE(json_extract(body,'$.delivered'),0)=0 LIMIT 100")])

    async def run(self):
        from websockets.asyncio.client import connect
        url=self.config['server'].rstrip('/')
        if not url.startswith('https://') and not url.startswith('http://127.0.0.1:') and not url.startswith('http://localhost:'):raise ValueError('Use HTTPS for a remote server')
        uri=url.replace('https://','wss://').replace('http://','ws://')+'/ws/pi'
        async def sampling():
            while True:
                try:self.tick()
                except Exception as e:self.diag='Sample unavailable: '+type(e).__name__
                await asyncio.sleep(3)
        task=asyncio.create_task(sampling())
        try:
            while True:
                try:
                    async with connect(uri,open_timeout=15,max_size=64000) as ws:
                        await ws.send(json.dumps(dict(node_id=self.config['node_id'],token=self.config['token'])))
                        while True:
                            packet=self.packet();await ws.send(json.dumps(packet));response=json.loads(await asyncio.wait_for(ws.recv(),15))
                            for v in packet['events']:
                                with self.db:self.db.execute('DELETE FROM events WHERE id=?',(v['id'],))
                            # Completed receipts remain available for retries but are no longer retransmitted after server ingestion.
                            for v in packet['receipts']:
                                v['delivered']=True
                                with self.db:self.db.execute('UPDATE receipts SET body=? WHERE id=?',(json.dumps(v),v['id']))
                            if response.get('rule')!=self.cooling.rule:
                                self.cooling.rule=validate_rule(response['rule']);self.setting('rule',self.cooling.rule)
                            if 'tags' in response:self.tags=response['tags'];self.setting('tags',self.tags)
                            for command in response.get('commands',[]):self.command(command)
                            await asyncio.sleep(5)
                except (OSError,TimeoutError,ValueError,Exception) as e:
                    print('Link unavailable; local rules continue. '+type(e).__name__,flush=True);await asyncio.sleep(5)
        finally:task.cancel()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',required=True);args=p.parse_args()
    cfg=json.loads(Path(args.config).read_text());asyncio.run(Agent(cfg).run())
