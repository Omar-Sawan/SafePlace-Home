"""Actual HTTP/WebSocket processes with simulated IO and server outage."""
import os,json,time,tempfile,subprocess,sys,sqlite3
from pathlib import Path
from datetime import datetime,timezone,timedelta
import httpx
ROOT=Path(__file__).resolve().parents[1]
PY=ROOT/'runtime/python.exe'
report={}
with tempfile.TemporaryDirectory(prefix='safeplace-edge-transfer-') as tmp:
    tmp=Path(tmp);boot=tmp/'serve.py'
    boot.write_text('import sys\nfrom pathlib import Path\nsys.path.insert(0,'+repr(str(ROOT))+')\nfrom backend.app.main import create_app\nimport uvicorn\nuvicorn.run(create_app(Path(sys.argv[1])),host="127.0.0.1",port=18771)\n')
    env=os.environ.copy();env['SAFEPLACE_PAIR_CODE']='NETWORKTEST'
    log=(tmp/'server.log').open('w');server=None;agent=None
    def start():
        global server
        p=subprocess.Popen([str(PY),str(boot),str(tmp/'server')],stdout=log,stderr=log,env=env,creationflags=0x08000000)
        server=p
        for _ in range(100):
            try:
                if httpx.get('http://127.0.0.1:18771/api/health',trust_env=False,timeout=1).status_code==200:return p
            except (OSError,httpx.HTTPError):pass
            time.sleep(.2)
        raise AssertionError('Backend startup failed')
    def wait(check,seconds=30):
        deadline=time.time()+seconds
        while time.time()<deadline:
            if check():return
            time.sleep(.5)
        raise AssertionError('Timed out waiting for state')
    try:
        server=start();c=httpx.Client(base_url='http://127.0.0.1:18771',trust_env=False,timeout=10)
        token=c.post('/api/pair',json={'code':'NETWORKTEST'}).json()['token'];c.headers['Authorization']='Bearer '+token
        c.put('/api/home/ai',json=dict(model='qwen3:4b',num_gpu=0,num_ctx=2048,enabled=False,chat_retention_days=30))
        enrolled=c.post('/api/edge/enroll',json={'node_id':'network-demo'}).json()
        cfg=json.loads((ROOT/'raspberry-pi/edge-config.example.json').read_text());cfg.update(server='http://127.0.0.1:18771',node_id='network-demo',token=enrolled['token'],state_dir=str(tmp/'agent'),demo_file=str(tmp/'demo.json'))
        (tmp/'demo.json').write_text(json.dumps(dict(temperature_c=29,humidity_pct=75,water_detected=False,possible_flame=False)))
        (tmp/'config.json').write_text(json.dumps(cfg));alog=(tmp/'agent.log').open('w')
        agent=subprocess.Popen([str(PY),'-m','edge.agent','--config',str(tmp/'config.json')],cwd=ROOT,stdout=alog,stderr=alog,creationflags=0x08000000)
        wait(lambda:c.get('/api/edge/state').json()['nodes'][0]['online']);report['actual_outbound_connection']='passed'
        r=c.post('/api/edge/bind',json=dict(node_id='network-demo',device_id='living-ac',output='fan',enabled=True,simulation=True));r.raise_for_status()
        r=c.post('/api/home/chat',json={'request_id':'network-chat-fan','message':'Turn on the fan'});r.raise_for_status();assert r.json()['status']=='queued',r.text
        wait(lambda:any(v['id']=='network-chat-fan' and v['status']=='acknowledged' for v in c.get('/api/home/state').json()['commands']));report['chat_to_agent_acknowledgment']='passed'
        schedule=c.post('/api/home/schedules',json=dict(request_id='network-offline-timer',device_id='living-ac',action='off',due_at=(datetime.now(timezone.utc)+timedelta(seconds=18)).isoformat())).json();cid=schedule['command_id']
        wait(lambda:any(v['id']==cid and v['status']=='scheduled' for v in c.get('/api/home/state').json()['commands']))
        server.terminate();server.wait(timeout=10);server=None
        deadline=time.time()+25
        while time.time()<deadline:
            with sqlite3.connect(tmp/'agent/edge.sqlite3') as db:
                row=db.execute('SELECT body FROM receipts WHERE id=?',(cid,)).fetchone()
            db.close()
            if row and json.loads(row[0])['status']=='acknowledged':break
            time.sleep(.5)
        else:raise AssertionError('Offline timer failed')
        report['timer_executed_with_server_offline']='passed';server=start()
        wait(lambda:any(v['id']==cid and v['status']=='acknowledged' for v in c.get('/api/home/state').json()['commands']))
        assert next(s for s in c.get('/api/home/state').json()['schedules'] if s['id']=='network-offline-timer')['status']=='completed'
        report['restart_receipt_and_schedule_reconciliation']='passed'
        report['physical_hardware']='not tested; all IO explicitly simulated'
        (ROOT/'development/edge-network-results.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)
    finally:
        for p in [agent,server]:
            if p is not None and p.poll() is None:p.terminate();p.wait(timeout=10)
        if agent:alog.close()
        log.close()
