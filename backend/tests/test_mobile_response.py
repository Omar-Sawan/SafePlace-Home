from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import pytest
from fastapi.testclient import TestClient
from backend.app.main import create_app
from backend.app.storage import Store

@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path)
    with TestClient(app) as c:
        token = c.post('/api/pair', json={'code': app.state.runtime.pair_code}).json()['token']
        c.headers['Authorization'] = 'Bearer ' + token
        yield c

def seed(client, **changes):
    event = dict(source='simulation', device_id='pi-demo', event_id='hazard-1',
                 timestamp=datetime.now(timezone.utc).isoformat(), type='gas_detected', state='start')
    event.update(changes)
    client.app.state.runtime.db.put('event', event)
    return event

def payload(**changes):
    item = dict(request_id='test-help-request-1', source='simulation', device_id='pi-demo',
                event_id='hazard-1', message='Please check this incident')
    item.update(changes)
    return item

def test_mobile_authentication(tmp_path):
    with TestClient(create_app(tmp_path)) as c:
        assert c.get('/api/mobile/alerts', params={'since':'2026-01-01T00:00:00Z'}).status_code == 401
        assert c.post('/api/help-requests', json=payload()).status_code == 401
        assert c.get('/api/help-requests').status_code == 401

def test_missed_cleared_alert_until_confirmation(client):
    seed(client)
    seed(client, event_id='clear-1', state='clear')
    seed(client, event_id='fault-1', type='sensor_fault')
    seed(client, event_id='other-mode', source='hardware')
    seed(client, event_id='old', timestamp='2001-01-01T00:00:00+00:00')
    params={'since':'2026-01-01T00:00:00Z'}
    rows=client.get('/api/mobile/alerts', params=params).json()
    assert [x['event_id'] for x in rows] == ['hazard-1']
    assert client.post('/api/events/hazard-1/acknowledge?source=simulation&device_id=pi-demo').status_code == 200
    assert client.get('/api/mobile/alerts', params=params).json() == []
    assert client.get('/api/mobile/alerts', params={'since':'not-a-date'}).status_code == 422

def test_help_idempotency_in_snapshot_and_persistence(client):
    seed(client)
    first=client.post('/api/help-requests', json=payload())
    assert first.status_code == 200
    assert first.json()['external_emergency_service_contacted'] is False
    assert client.post('/api/help-requests', json=payload()).json() == first.json()
    assert len(client.get('/api/help-requests').json()) == 1
    assert client.get('/api/live').json()['help_requests'][0]['status'] == 'logged'
    restored=Store(client.app.state.runtime.db.path)
    assert len(restored.help_requests('simulation')) == 1
    assert restored.help_requests('hardware') == []
    assert client.post('/api/help-requests', json=payload(message='Different message')).status_code == 409

def test_help_validation(client):
    assert client.post('/api/help-requests', json=payload()).status_code == 404
    seed(client, state='clear')
    assert client.post('/api/help-requests', json=payload()).status_code == 409
    assert client.post('/api/help-requests', json=payload(message='   ')).status_code == 422
    assert client.post('/api/help-requests', json=payload(device_id='wrong')).status_code == 404

def test_concurrent_retries_commit_once(client):
    seed(client)
    db=client.app.state.runtime.db
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(lambda _: db.help_request(payload(), '2026-11-28T00:00:00+00:00'), range(8)))
    assert all(result == results[0] for result in results)
    assert len(db.help_requests('simulation')) == 1

def test_since_filter_and_limit(client):
    now=datetime.now(timezone.utc)
    seed(client, event_id='early', timestamp=(now-timedelta(days=3)).isoformat())
    seed(client, event_id='late', timestamp=(now-timedelta(days=1)).isoformat())
    assert [e['event_id'] for e in client.get('/api/mobile/alerts', params={'since':(now-timedelta(days=2)).isoformat(), 'limit':1}).json()] == ['late']
    assert client.get('/api/mobile/alerts', params={'since':'2026-01-01T00:00:00Z','limit':501}).status_code == 422
