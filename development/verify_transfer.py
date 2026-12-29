"""Run the packaged interpreter and application from a fresh extracted directory."""
import json
import os
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path
import httpx

root=Path(__file__).resolve().parents[1]
archive=root.parent/'SafePlace-Home-Downloads/SafePlace-Home-Windows-x64.zip'
with tempfile.TemporaryDirectory(prefix='SafePlace transfer test ') as temporary:
    temporary=Path(temporary).resolve()
    assert temporary.is_relative_to(Path(tempfile.gettempdir()).resolve())
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            assert (temporary/name).resolve().is_relative_to(temporary)
        z.extractall(temporary)
    project=temporary/'SafePlace-Home'
    assert not (project/'data').exists()
    assert not (project/'config/ai-runtime.json').exists()
    env={**os.environ,'SAFEPLACE_ROOT':str(project),'SAFEPLACE_PAIR_CODE':'transfer-test-only'}
    with (temporary/'server.log').open('w') as log:
        process=subprocess.Popen([str(project/'runtime/python.exe'),'-m','uvicorn','backend.app.main:app','--host','127.0.0.1','--port','18768','--log-level','warning'],cwd=project,env=env,stdout=log,stderr=log,creationflags=0x08000000)
        c=httpx.Client(base_url='http://127.0.0.1:18768',trust_env=False,timeout=10)
        try:
            for _ in range(100):
                try:c.get('/api/health').raise_for_status();break
                except httpx.HTTPError:time.sleep(.1)
            assert c.get('/api/health').json()['home_version']=='2.0.0'
            assert 'SafePlace Home' in c.get('/').text
            token=c.post('/api/pair',json={'code':'transfer-test-only'}).json()['token']
            c.headers['Authorization']='Bearer '+token
            assert len(c.get('/api/home/state').json()['devices'])==5
            assert c.get('/api/edge/state').json()['nodes']==[]
            assert (project/'edge/agent.py').exists()
            assert (project/'raspberry-pi/edge-config.example.json').exists()
            assert c.post('/api/edge/enroll',json={'node_id':'transfer-check'}).status_code==200
            value=c.post('/api/home/commands',json={'request_id':'transfer-command-123','device_id':'bedroom-light','action':'on'}).json()
            assert value['state_verified'] and value['mode']=='simulation'
            assert (project/'ai-runtime/ollama.exe').exists()
            assert (project/'models/models.lock.json').exists()
            report={'fresh_windows_extract':True,'bundled_python_imports':True,'no_personal_data_in_zip':True,'dashboard_served':True,'pairing_and_authenticated_home_control':True,'simulated_receipt':True,'cpu_ai_runtime_included':True}
            (root/'development/transfer-verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
            print(json.dumps(report))
        except Exception:
            print((temporary/'server.log').read_text());raise
        finally:
            c.close();process.terminate();process.wait(timeout=10)
