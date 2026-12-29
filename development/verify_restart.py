"""Real HTTP restart test against a fresh, isolated state directory."""
import os
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from datetime import datetime, timedelta, timezone
import httpx

root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix='safeplace-home-restart-') as temporary:
    env={**os.environ,'SAFEPLACE_ROOT':temporary,'SAFEPLACE_PAIR_CODE':'restart-test-only'}
    client=httpx.Client(base_url='http://127.0.0.1:18766',trust_env=False,timeout=5)
    log=open(Path(temporary)/'server.log','w')
    def start():
        process=subprocess.Popen([sys.executable,'-m','uvicorn','backend.app.main:app','--host','127.0.0.1','--port','18766','--log-level','warning'],cwd=root,env=env,stdout=log,stderr=log,creationflags=0x08000000)
        for _ in range(100):
            try:client.get('/api/health').raise_for_status();return process
            except httpx.HTTPError:time.sleep(.1)
        process.terminate();raise RuntimeError('Test server did not start')
    process=start()
    try:
        token=client.post('/api/pair',json={'code':'restart-test-only'}).json()['token']
        client.headers['Authorization']='Bearer '+token
        due=(datetime.now(timezone.utc)+timedelta(seconds=4)).isoformat()
        payload={'request_id':'restart-schedule-123','device_id':'living-ac','action':'off','due_at':due}
        assert client.post('/api/home/schedules',json=payload).json()['status']=='pending'
        process.terminate();process.wait(timeout=10)
        process=start() # Existing paired token and pending schedule must survive.
        for _ in range(100):
            state=client.get('/api/home/state').json()
            if state['schedules'][0]['status']=='completed':break
            time.sleep(.1)
        assert state['schedules'][0]['status']=='completed'
        assert next(d for d in state['devices'] if d['id']=='living-ac')['state']=='off'
        assert len([c for c in state['commands'] if c.get('schedule_id')=='restart-schedule-123'])==1
        report={'pending_schedule_survives_restart':True,'paired_client_survives_restart':True,'one_command_receipt':True,'simulated_ac_off':True}
        (root/'development/restart-verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps(report))
    finally:
        process.terminate();process.wait(timeout=10);client.close();log.close()
