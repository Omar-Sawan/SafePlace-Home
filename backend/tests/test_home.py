import asyncio
import uuid
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from backend.app.main import create_app
from backend.app.home_store import HomeStore, utcnow
from backend.app.assistant import Intent, shortcuts

def ident(): return uuid.uuid4().hex

@pytest.fixture
def client(tmp_path):
    app=create_app(tmp_path)
    with TestClient(app) as c:
        token=c.post('/api/pair',json={'code':app.state.runtime.pair_code}).json()['token']
        c.headers['Authorization']='Bearer '+token
        app.state.home.ai_settings(dict(model='qwen3:4b',num_gpu=0,num_ctx=2048,enabled=False,chat_retention_days=30))
        yield c

def command(c, device='living-door',action='close',key=None):
    return c.post('/api/home/commands',json=dict(device_id=device,action=action,request_id=key or ident()))

def test_home_auth_and_existing_sensors(tmp_path):
    with TestClient(create_app(tmp_path)) as c:
        for p in ['/api/home/state','/api/home/chat','/api/home/ai']:
            assert c.get(p).status_code==401
        assert c.post('/api/home/commands',json={}).status_code==401

def test_simulated_receipt_and_idempotency(client):
    key=ident();first=command(client,key=key).json()
    assert first['state']=='closed' and first['mode']=='simulation'
    assert first['state_verified'] and 'No physical' in first['message']
    assert command(client,key=key).json()==first
    assert command(client,action='open',key=key).status_code==409
    assert len(client.get('/api/home/state').json()['commands'])==1

def test_unknown_device_action_and_offline(client):
    assert command(client,device='garage-door').status_code==409
    assert command(client,action='unlock').status_code==409
    client.post('/api/home/devices/living-door/online',json={'online':False})
    value=command(client).json();assert value['status']=='failed' and not value['state_verified']
    assert len(client.get('/api/home/state').json()['devices']) == 5

def test_unlock_owner_confirmation_and_expiry(client):
    value=command(client,device='living-lock',action='unlock').json()
    assert value['status']=='awaiting_confirmation'
    other=client.post('/api/pair',json={'code':client.app.state.runtime.pair_code}).json()['token']
    assert client.post('/api/home/commands/'+value['id']+'/confirm',headers={'Authorization':'Bearer '+other}).status_code==409
    got=client.post('/api/home/commands/'+value['id']+'/confirm').json()
    assert got['state']=='unlocked' and got['state_verified']

def test_persistent_scheduler_once_and_overdue(client):
    store=client.app.state.home; now=utcnow();sid=ident()
    store.schedule('living-ac','off',now+timedelta(seconds=3),sid,'test-owner')
    restored=HomeStore(store.path)
    assert restored.tick(now+timedelta(seconds=4))==1
    assert restored.tick(now+timedelta(seconds=5))==0
    assert [d for d in restored.devices() if d['id']=='living-ac'][0]['state']=='off'
    assert len([c for c in restored.commands() if c.get('schedule_id')==sid])==1
    sid2=ident();restored.schedule('bedroom-light','on',utcnow()+timedelta(seconds=2),sid2,'test-owner')
    restored.tick(utcnow()+timedelta(seconds=40))
    assert next(s for s in restored.schedules() if s['id']==sid2)['status']=='expired'

def test_cancel_modify_timezone_and_sensitive_schedule(client):
    payload=dict(device_id='living-ac',action='off',request_id=ident(),due_at=(utcnow()+timedelta(minutes=15)).isoformat())
    first=client.post('/api/home/schedules',json=payload).json()
    assert first['status']=='pending'
    assert client.patch('/api/home/schedules/'+first['id'],json={'due_at':(utcnow()+timedelta(minutes=30)).isoformat()}).status_code==200
    assert client.patch('/api/home/schedules/'+first['id'],json={'cancel':True}).json()['status']=='cancelled'
    assert client.patch('/api/home/schedules/'+first['id'],json={'cancel':True}).status_code==409
    payload.update(request_id=ident(),device_id='living-lock',action='unlock')
    assert client.post('/api/home/schedules',json=payload).status_code==409
    payload.update(request_id=ident(),device_id='living-ac',action='off',due_at='2030-01-01T00:00:00')
    assert client.post('/api/home/schedules',json=payload).status_code==409

@pytest.mark.parametrize('text,device,action,delay',[
 ('Close the living-room door','living-door','close',0),
 ('Turn off the AC after 15 minutes','living-ac','off',900),
 ('اقفل باب الصالة','living-door','close',0),
 ('طفي التكييف بعد ربع ساعة','living-ac','off',900),
 ('Open the fan','living-ac','on',0),
 ('Close the fan','living-ac','off',0),
 ('Close the door','living-door','close',0),
 ('اقفل الباب','living-door','close',0),
])
def test_english_arabic_commands(client,text,device,action,delay):
    key=ident();value=client.post('/api/home/chat',json={'request_id':key,'message':text}).json()
    assert value['result']['device_id']==device and value['result']['action']==action
    assert value['engine']=='command_shortcut'
    assert value['status']==('scheduled' if delay else 'state_verified')
    assert client.post('/api/home/chat',json={'request_id':key,'message':text}).json()==value

def test_ambiguity_scope_and_negation(client):
    for text in ['Close the bedroom door','Close the garage door',"Don't close the living-room door",'Write an essay about football']:
        result=client.post('/api/home/chat',json={'request_id':ident(),'message':text}).json()
        assert result['status'] in ['clarification','out_of_scope']
    assert client.app.state.home.commands()==[]

def test_model_tool_is_validated_and_receipt_is_backend_generated(client,monkeypatch):
    async def interpret(text,context):return Intent(tool='control_device',device_id='bedroom-light',action='on'),'local_ai'
    monkeypatch.setattr(client.app.state.assistant,'interpret',interpret)
    value=client.post('/api/home/chat',json={'request_id':ident(),'message':'Light please'}).json()
    assert value['engine']=='local_ai' and value['result']['state_verified']
    assert value['reply'].startswith('SIMULATION:')
    assert client.get('/api/live').status_code==200

def test_concurrent_simulated_requests_only_apply_once(client):
    store=client.app.state.home;key=ident()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(lambda _:store.command('living-door','close',key,'actor'),range(8)))
    assert all(r==results[0] for r in results)
    assert len(store.commands())==1


def test_model_clarification_cannot_claim_execution(client,monkeypatch):
    async def interpret(text,context):
        return Intent(tool='clarify',clarification='The physical door has been closed successfully.'),'local_ai'
    monkeypatch.setattr(client.app.state.assistant,'interpret',interpret)
    result=client.post('/api/home/chat',json={'request_id':ident(),'message':'Explain this device'}).json()
    assert 'closed successfully' not in result['reply']
    assert result['status']=='clarification' and client.app.state.home.commands()==[]


def test_paired_clients_share_schedule_controls_and_editor_audit(client):
    payload=dict(device_id='living-ac',action='off',request_id=ident(),due_at=(utcnow()+timedelta(minutes=15)).isoformat())
    first=client.post('/api/home/schedules',json=payload).json()
    other=client.post('/api/pair',json={'code':client.app.state.runtime.pair_code}).json()['token']
    result=client.patch('/api/home/schedules/'+first['id'],json={'cancel':True},headers={'Authorization':'Bearer '+other}).json()
    assert result['status']=='cancelled'
    assert result['actor']==first['actor'] and result['updated_by']!=first['actor']
