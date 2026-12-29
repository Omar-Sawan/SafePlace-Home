import importlib.util
from pathlib import Path
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient


def test_pi_command_service_auth_idempotency_and_simulation(tmp_path):
    path=Path(__file__).resolve().parents[2]/'raspberry-pi/network-service/home_commands.py'
    spec=importlib.util.spec_from_file_location('safeplace_pi_home',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    with TestClient(module.create_command_app(tmp_path,token='test-command-service-secret-123')) as c:
        assert c.get('/health').json()['physical_actuation_enabled'] is False
        body={'request_id':'pi-test-request-123','device_id':'bedroom-light','action':'on','expires_at':(datetime.now(timezone.utc)+timedelta(seconds=30)).isoformat()}
        assert c.post('/commands',json=body).status_code==401
        c.headers['Authorization']='Bearer test-command-service-secret-123'
        first=c.post('/commands',json=body).json()
        assert first['mode']=='simulation' and first['state']=='on'
        assert c.post('/commands',json=body).json()==first
        body.update(request_id='another-request-123',device_id='living-lock',action='unlock')
        assert c.post('/commands',json=body).status_code==409

        body.update(request_id='expired-request-123',device_id='bedroom-light',action='off',expires_at='2001-01-01T00:00:00+00:00')
        assert c.post('/commands',json=body).status_code==409
