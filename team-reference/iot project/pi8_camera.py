"""SafePlace camera demo. Stop the two C++ services first. No locks or relay."""
import argparse, hashlib, json, math, struct, subprocess, threading, time, uuid, signal
from contextlib import ExitStack, suppress
from datetime import datetime, timezone
from collections import deque
from time import monotonic as clock

URL='wss://YOUR-SAFEPLACE-DOMAIN/ws/pi'
def utc(): return datetime.now(timezone.utc).isoformat()
def say(*a): print(time.strftime('%H:%M:%S'),*a,flush=True)
PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SafePlace · Live demo</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#09131c;color:#eff7fc;font:16px system-ui,sans-serif;--mint:#62edbd;--muted:#a3b8cb}main{width:min(1120px,94%);margin:3vh auto}header,footer,.row,li{display:flex;align-items:center;justify-content:space-between;gap:12px}header{margin-bottom:20px;font-weight:700;font-size:24px}small,time,footer{font-size:14px;color:var(--muted)}#status,b{color:var(--mint)}section,article{background:#102331;border:1px solid #244051;border-radius:18px;padding:20px}section{position:relative;overflow:hidden;background:linear-gradient(110deg,#113c3a,#102632);padding:26px 30px}section svg{position:absolute;width:34%;height:100%;right:0;top:0;opacity:.5}h1{font-size:clamp(32px,5vw,64px);letter-spacing:-.04em;margin:10px 0;line-height:1.1;position:relative}section small{letter-spacing:.14em;font-weight:700;color:var(--mint)}#details{color:#c5dfdb;position:relative}#tiles{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}strong{display:block;font-size:clamp(20px,2.4vw,32px);margin-top:3px}.grid{display:grid;grid-template-columns:1.28fr 1fr;gap:14px;margin:14px 0}article{padding:14px 18px}.on{border-color:#58dcb3;background:#103737;color:var(--mint)}h2{font-size:18px;margin:3px 0 12px}ol{padding:0;margin:0}li{padding:10px 0;border-top:1px solid #274050;font-size:15px}li:first-child{color:var(--mint)}time{font:13px monospace}button{cursor:pointer;border:1px solid #426078;border-radius:9px;background:transparent;color:#dbeafa;padding:7px 12px}#power{color:#ffd08b}.dim .grid,.dim section{opacity:.5}.dim #status{color:#ffb483}.flash{animation:flash 1.4s}@keyframes flash{from{box-shadow:inset 0 0 0 4px var(--mint)}}@media(max-width:760px){.grid{grid-template-columns:1fr}footer,header{flex-wrap:wrap}section svg{display:none}}
</style>
<body class="dim"><main><header><span><b>◈</b> SafePlace</span><div class="row"><small id="status">Connecting…</small><button onclick="document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen()">Full screen</button></div></header>
<section id="hero"><svg viewBox="0 0 320 160" fill="none" stroke="#52e3be"><circle cx="215" cy="80" r="40"/><circle cx="215" cy="80" r="66"/><circle cx="215" cy="80" r="94"/><path stroke-width="3" d="M20 80H159L178 65L193 99L211 30L229 125L246 80H320"/></svg><small>LATEST ACTION</small><h1 id="action">Ready for a sensor</h1><div id="details">Waiting for readings</div></section>
<div class="grid"><div id="tiles"></div><article><h2>Activity log</h2><ol id="log"></ol></article></div>
<footer><span id="power"></span><span>Local demo · Gas offline · No lock control</span></footer></main>
<script>
const el=id=>document.getElementById(id),fmt=(n,k,u)=>Number.isFinite(n)?n.toFixed(k)+u:'—',state=(x,y,n)=>x==null?'—':x?y:n;
let last='',seen=0;
function draw(d){
 const s=d.sensors;
 if(!d.fresh)throw Error();
 seen=Date.now();document.body.className='';el('status').textContent='●  LIVE   ·   '+d.clock;
 el('power').textContent=d.power==='throttled=0x0'?'Power check OK':'Power warning · '+d.power+' · readings may vary';
 const rows=[['PIR motion',state(s.motion_detected,'Detected','Ready'),s.motion_detected,'GPIO25 '+state(s.motion_detected,'HIGH','LOW')+' · '+d.age+' s'],
 ['Rain plate',state(s.water_detected,'Wet','Dry'),s.water_detected],['Temperature',fmt(s.temperature_c,1,' °C'),d.states['High temperature'],'Limit '+d.hot+' °C'],['Humidity',fmt(s.humidity_pct,0,' %'),d.states['High humidity']],['Infrared sensor',state(s.possible_flame,'Triggered','Idle'),s.possible_flame],['RFID',d.rfid,false],['Vibration RMS',fmt(s.vibration_rms_g,3,' g'),d.states.Vibration],['Tilt from start',fmt(s.tilt_change_deg,1,'°'),d.states.Tilt]];
 el('tiles').replaceChildren(...rows.map(([k,v,a,f])=>{let t=document.createElement('article');t.className=a?'on':'';let l=document.createElement('small'),w=document.createElement('strong');l.textContent=k+(f?' · '+f:'');w.textContent=v;t.append(l,w);return t}));
 let e=d.log[0];if(e&&last!==e.id){last=e.id;el('action').textContent=e.title;el('details').textContent=e.time+'   ·   '+e.detail;let h=el('hero');h.classList.remove('flash');void h.offsetWidth;h.classList.add('flash')}
 if(!e){last='';el('action').textContent='Ready for a sensor';el('details').textContent='Press the test button or scan a tag'}
 el('log').replaceChildren(...d.log.slice(0,8).map(e=>{let l=document.createElement('li'),t=document.createElement('time');t.textContent=e.time;l.append(e.title,t);return l}))
}
async function poll(){try{const r=await fetch('/data',{cache:'no-store',signal:AbortSignal.timeout(1400)});draw(await r.json())}catch{}setTimeout(poll,250)}
setInterval(()=>{if(Date.now()-seen>2400){document.body.className='dim';el('status').textContent='Disconnected · last values'}},500);poll()
</script></body></html>
""".encode("utf-8")

from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
def serve(d):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def do_GET(self):
            if self.path=='/':
                data,typ=PAGE,'text/html; charset=utf-8'
            elif self.path=='/data':
                obj=dict(clock=time.strftime('%H:%M:%S'),fresh=clock()-d.tick<3,
                    sensors=d.packet()['sensors'],power=d.power,states=d.states.copy(),
                    age=int(clock()-d.changed),rfid=d.rfid,hot=d.hot,log=list(d.history))
                data,typ=json.dumps(obj,allow_nan=False).encode(),'application/json'
            else:return self.send_error(404)
            self.send_response(200)
            self.send_header('Content-Type',typ)
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)
    server=ThreadingHTTPServer(('127.0.0.1',8765),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return server

class Demo:
    def __init__(self,hot):
        self.history=deque(maxlen=10)
        self.changed=self.tick=clock()
        self.rfid='Offline'
        self.hot=hot
        self.states={}
        self.values=dict(gas_alarm=None,gas_adc_v=None,vibration_alarm=None,tilt_alarm=None)
        self.events=deque(maxlen=80)
        self.tags=None
        self.last=''
        self.pulse=threading.Event()
        self.motion={}
        self.power='unknown'
        self.seq=0
        self.last_tag=None
        self.seen=-100
    def event(self,msg,key=None,allowed=None):
        self.last=msg
        say('DEMO |',msg)
        self.pulse.set()
        e=dict(id=uuid.uuid4().hex,timestamp=utc(),mode='hardware',type='access' if key else 'sensor',message=msg)
        if key:
            e.update(tag_hash=key,authorized=allowed is True)
        self.events.append(e)
        title={'Rain ON':'Rain detected','Rain cleared':'Plate dry','Motion ON':'Motion detected',
            'Motion cleared':'Motion cleared','Possible flame / IR ON':'Infrared triggered',
            'Possible flame / IR cleared':'Infrared cleared','High temperature ON':'High temperature',
            'High humidity ON':'High humidity','Tilt ON':'Tilt detected','Vibration ON':'Vibration detected'}.get(msg,msg)
        detail='Sensor event'
        if key:
            title='RFID tag scanned'
            detail='Tag '+key[:8]+' | '+msg.split(' | ')[1]+' | No lock action'
            self.rfid=key[:8]
        if msg.startswith('High temperature'):detail=str(self.values['temperature_c'])+' °C'
        if msg.startswith('High humidity'):detail=str(self.values['humidity_pct'])+' % RH'
        if msg.startswith('Motion'):
            detail='PIR on GPIO25 | '+('HIGH' if self.states['Motion'] else 'LOW')
        self.history.appendleft(dict(title=title,time=time.strftime('%H:%M:%S'),detail=detail,id=e['id']))
    def update(self,name,on,initial=True):
        old=self.states.get(name)
        self.states[name]=on
        if name=='Motion' and old!=on:
            self.changed=clock()
            if old is None and on:
                self.event('Motion already HIGH at start')
                return
        if old!=on and (old is not None or (initial and on)):
            self.event(name+(' ON' if on else ' cleared'))
    def threshold(self,name,v,limit,margin):
        self.update(name,v >= limit if not self.states.get(name) else v > limit-margin)
    def climate(self,t,h):
        if not (0<=t<=50 and 0<=h<=100): raise ValueError('invalid climate data')
        self.values.update(temperature_c=t,humidity_pct=h)
        self.threshold('High temperature',t,self.hot,.5)
        self.threshold('High humidity',h,80,4)
    def tag(self,data,now):
        key=hashlib.sha256(str(int.from_bytes(bytes(data),'big')).encode()).hexdigest()
        duplicate=key==self.last_tag and now-self.seen<1.2
        self.last_tag,self.seen=key,now
        if duplicate:return
        allowed=None if self.tags is None else key in self.tags
        label='scan only' if allowed is None else ('authorized' if allowed else 'not on authorized list')
        self.event('RFID '+key[:8]+' | '+label+' | demo, no lock action',key,allowed)
    def packet(self):
        self.seq+=1
        now=utc()
        vals=self.values.copy()
        m=self.motion
        legacy=None
        if m and clock()-m['time']<2:
            vals.update(vibration_rms_g=m['rms'],tilt_change_deg=m['tilt'])
            legacy=dict(source='hardware',device_id='safeplace-01',timestamp=now,seq=self.seq,schema_version=1,
              acceleration_g=dict(zip('xyz',m['xyz'])),accelerometer_ok=True,vibration_rms_g=m['rms'],
              vibration_peak_g=m['peak'],tilt_change_deg=m['tilt'],tilt_valid=m['tilt'] is not None,
              gas_sensor_ok=False,gas_ready=False,gas_adc_v=None,gas_alarm_enabled=False)
        return dict(mode='hardware',measured_at=now,sensors=vals,legacy=legacy,events=list(self.events),
          outputs={k:dict(commissioned=False,state='unknown') for k in ('fan','servo')},receipts=[],
          diagnostics='Video demo. Tilt relative to startup. Gas offline. No lock control. '+self.power+' | Last: '+self.last)

def publish(d,token,stop):
    from websockets.sync.client import connect
    while not stop.is_set():
        try:
            with connect(URL,open_timeout=10,close_timeout=2) as ws:
                ws.send(json.dumps(dict(node_id='raspberrypi8-v2',token=token)))
                while not stop.is_set():
                    p=d.packet()
                    ws.send(json.dumps(p,allow_nan=False))
                    r=json.loads(ws.recv(timeout=12))
                    if r.get('error') or 'rule' not in r:
                        say('Dashboard rejected update. Local demo continues.');return
                    tags=r.get('tags')
                    if isinstance(tags,(list,dict)) and all(isinstance(k,str) for k in tags):
                        d.tags=set(tags)
                    ids={e['id'] for e in p['events']}
                    while d.events and d.events[0]['id'] in ids:d.events.popleft()
                    say('Dashboard replied |',len(ids),'events')
                    stop.wait(3)
        except Exception as e:
            say('Dashboard offline:',type(e).__name__,'retry in 5s')
            stop.wait(5)
        finally:d.tags=None

def lights(d,g,h,pins,stop):
    end=0
    beep=0
    last=-10
    try:
        while not stop.is_set():
            if d.pulse.wait(.02):
                d.pulse.clear()
                end=clock()+1.6
                if clock()-last>.65:
                    last=clock()
                    beep=last+.28
            for pin,until in zip(pins,[end,beep]):
                g.gpio_write(h,pin,int(clock()<until))
    finally:
        for pin in pins:
            with suppress(Exception):g.gpio_write(h,pin,0)

def accel(d,g,stop):
    dev=None
    try:
        dev=g.i2c_open(1,0x53)
        if g.i2c_read_byte_data(dev,0)!=0xe5: raise ValueError('ADXL ID')
        for reg,v in [(45,0),(49,8),(44,10),(45,8)]:g.i2c_write_byte_data(dev,reg,v)
        ref=None
        buf=[]
        while not stop.wait(.02):
            n,b=g.i2c_read_i2c_block_data(dev,50,6)
            if n!=6:raise ValueError('short sample')
            buf.append(tuple(x*.0039 for x in struct.unpack('<hhh',b)))
            if len(buf)<20:continue
            avg=tuple(sum(z)/len(buf) for z in zip(*buf))
            delta=[math.dist(x,avg) for x in buf]
            rms=math.sqrt(sum(x*x for x in delta)/len(buf))
            buf.clear()
            tilt=None
            if rms<.035 and .85<math.hypot(*avg)<1.15:
                if ref is None:ref=avg
                cosine=sum(a*b for a,b in zip(ref,avg))/(math.hypot(*ref)*math.hypot(*avg))
                tilt=math.degrees(math.acos(max(-1,min(1,cosine))))
                d.threshold('Tilt',tilt,5,2)
            d.threshold('Vibration',rms,.06,.035)
            d.motion=dict(time=clock(),xyz=avg,rms=rms,peak=max(delta),tilt=tilt)
    except Exception as e:say('Accelerometer unavailable:',e)
    finally:
        if dev is not None:g.i2c_close(dev)

def climate(d,stop):
    sensor=None
    try:
        import board,adafruit_dht
        sensor=adafruit_dht.DHT11(board.D4,use_pulseio=True)
        while not stop.is_set():
            try:d.climate(sensor.temperature,sensor.humidity)
            except (RuntimeError,TypeError,ValueError) as e:
                d.values.update(temperature_c=None,humidity_pct=None)
                say('DHT missed:',e)
            stop.wait(2.6)
    except Exception as e:say('DHT offline:',e)
    finally:
        if sensor:sensor.exit()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--online',action='store_true')
    ap.add_argument('--buzzer',action='store_true')
    ap.add_argument('--hot',type=float,default=26)
    ap.add_argument('--test',action='store_true')
    a=ap.parse_args()
    import lgpio as g
    if a.online and not a.test:
        import getpass
        token=getpass.getpass('Private v2 token: ').strip()
    d=Demo(a.hot)
    stop=threading.Event()
    def halt(*_):raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,halt)
    signal.signal(signal.SIGHUP,halt)
    with ExitStack() as cleanup:
        h=g.gpiochip_open(0)
        cleanup.callback(g.gpiochip_close,h)
        pins=[17,27] if a.buzzer else [17]
        for pin in pins:g.gpio_claim_output(h,pin,0)
        def start(fn,*params):
            t=threading.Thread(target=fn,args=(*params,stop),daemon=True)
            t.start()
            cleanup.callback(t.join,1)
        start(lights,d,g,h,pins)
        try:
            if a.test:
                d.event('LED and optional buzzer self-test')
                time.sleep(2)
                return
            lines={23:('Rain','water_detected',0),24:('Possible flame / IR','possible_flame',0),
                   25:('Motion','motion_detected',1),22:('Button',None,0)}
            for pin in lines:g.gpio_claim_input(h,pin,g.SET_PULL_UP if pin==22 else 0)
            reader=None
            try:
                import RPi.GPIO as GPIO
                from mfrc522 import MFRC522
                reader=MFRC522(bus=0,device=0,pin_mode=GPIO.BOARD,pin_rst=12)
                cleanup.callback(GPIO.cleanup,12)
                cleanup.callback(reader.spi.close)
                if reader.Read_MFRC522(55) in (0,255):raise ValueError('no reply')
            except Exception as e:
                reader=None
                say('RFID offline:',e)
            if reader:d.rfid='Ready'
            server=serve(d)
            cleanup.callback(server.server_close)
            cleanup.callback(server.shutdown)
            say('Local dashboard http://127.0.0.1:8765')
            say('Keep still for startup tilt reference. Ctrl+C to finish.')
            start(accel,d,g)
            start(climate,d)
            stable={}
            status=rf=0
            network=False
            while True:
                now=clock()
                d.tick=now
                for pin,(label,key,active) in lines.items():
                    on=g.gpio_read(h,pin)==active
                    if stable.get(pin,(None,))[0]!=on:stable[pin]=(on,now)
                    elif now-stable[pin][1]>.06:
                        if key:
                            d.values[key]=on
                            d.update(label,on,False)
                        elif d.states.get(label)!=on:
                            d.states[label]=on
                            if on:d.event('Test button pressed')
                if reader and now>=rf:
                    rf=now+.12
                    try:
                        statuscode,_=reader.MFRC522_Request(reader.PICC_REQIDL)
                        if statuscode==reader.MI_OK:
                            code,data=reader.MFRC522_Anticoll()
                            if code==reader.MI_OK and len(data)==5:d.tag(data,now)
                    except Exception as e:
                        d.rfid='Offline'
                        say('RFID stopped:',e)
                        reader=None
                if now>=status:
                    status=now+4
                    with suppress(Exception):
                        d.power=subprocess.check_output(['vcgencmd','get_throttled'],text=True,timeout=1).strip()
                    say(d.power,d.packet()['sensors'])
                    if a.online and not network and len(stable)==4 and 'water_detected' in d.values:
                        start(publish,d,token)
                        network=True
                time.sleep(.015)
        finally:stop.set()
if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:pass
