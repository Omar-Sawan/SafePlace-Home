"""Regressions discovered in final, isolated hardware-readiness testing."""
import uuid
import pytest
from fastapi.testclient import TestClient
from backend.app.main import create_app
from backend.app.command_text import prepare_request


@pytest.mark.parametrize('text',[
    'Close the fan and the door','Open the fan and door','Close the fan then the door',
    'اقفل المروحة والباب','شغل المروحة وافتح الباب','Open the fan and light',
])
def test_one_verb_cannot_silently_choose_one_of_several_devices(text):
    assert prepare_request(text).clarification


def test_combined_request_creates_no_receipt_or_state_change(tmp_path):
    app=create_app(tmp_path)
    with TestClient(app) as c:
        token=c.post('/api/pair',json={'code':app.state.runtime.pair_code}).json()['token']
        c.headers['Authorization']='Bearer '+token
        before=c.get('/api/home/state').json()['devices']
        response=c.post('/api/home/chat',json={'request_id':uuid.uuid4().hex,
            'message':'Close the fan and the door'}).json()
        assert response['status']=='clarification'
        after=c.get('/api/home/state').json()
        assert after['commands']==[] and after['devices']==before


def test_clothing_question_uses_the_sensor_policy_without_ai_guessing(tmp_path):
    app=create_app(tmp_path)
    with TestClient(app) as c:
        token=c.post('/api/pair',json={'code':app.state.runtime.pair_code}).json()['token']
        c.headers['Authorization']='Bearer '+token
        response=c.post('/api/home/chat',json={'request_id':uuid.uuid4().hex,
            'message':'What should I wear?'}).json()
        assert response['tool']=='environment_readings' and response['engine']=='sensor_policy'
        assert response['status']=='answered' and 'No Pi' in response['reply']
        assert c.get('/api/home/state').json()['commands']==[]


@pytest.mark.parametrize('tool,delay',[
    ('control_device',10),('control_device',0),('create_schedule',1),
])
def test_model_cannot_drop_or_change_a_clear_timer(tmp_path,monkeypatch,tool,delay):
    import asyncio,json
    from backend.app import assistant as module
    ai=create_app(tmp_path).state.assistant
    class Response:
        def __init__(self,value):self.value=value
        def json(self):return self.value
        def raise_for_status(self):pass
    class Client:
        def __init__(self,*args,**kw):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def get(self,*args,**kw):
            return Response({'models':[{'name':ai.model_lock['model'],'digest':ai.model_lock['digest']}]})
        async def post(self,*args,**kw):
            value={'tool':tool,'device_id':'living-ac','action':'off','delay_seconds':delay}
            return Response({'message':{'content':json.dumps(value)}})
    monkeypatch.setattr(module.httpx,'AsyncClient',Client)
    intent,engine=asyncio.run(ai.interpret('Close the fan after 10 seconds',{}))
    assert intent.tool=='create_schedule' and intent.delay_seconds==10
    assert intent.device_id=='living-ac' and intent.action=='off'
    assert engine=='command_shortcut'


@pytest.mark.parametrize('operation',['cancel','reschedule'])
def test_timer_edit_before_pi_acceptance_is_delivered_in_order(tmp_path,operation):
    from datetime import datetime,timedelta,timezone
    from edge.agent import Agent
    from backend.app.edge_service import Binding
    app=create_app(tmp_path/'server')
    with TestClient(app):
        e=app.state.edge
        e.enroll('fixture')
        def packet(receipts=None):
            return {'mode':'simulation','measured_at':datetime.now(timezone.utc).isoformat(),
                'sensors':{},'outputs':{'fan':{'state':'on','commissioned':False}},
                'receipts':receipts or []}
        e.receive('fixture',packet())
        e.bind(Binding(node_id='fixture',device_id='living-ac',output='fan',simulation=True))
        original=app.state.home.schedule('living-ac','off',datetime.now(timezone.utc)+timedelta(minutes=5),uuid.uuid4().hex,'actor')
        old_id=original['command_id']
        new_due=datetime.now(timezone.utc)+timedelta(minutes=10)
        edited=app.state.home.edit_schedule(original['id'],'actor',cancel=operation=='cancel',
            due=new_due if operation=='reschedule' else None)
        queue=e.pending('fixture')
        assert queue[0]['id']==old_id and queue[1]['kind']=='cancel'
        agent=Agent({'mode':'simulation','state_dir':str(tmp_path/'agent')})
        agent.io.state['fan']='on'
        try:
            receipts=[agent.command(v) for v in queue]
            e.receive('fixture',packet(receipts))
            assert agent.io.state['fan']=='on' # No future timer runs during editing.
            jobs=agent.db.execute('SELECT id,body FROM jobs').fetchall()
            saved=next(v for v in app.state.home.schedules() if v['id']==original['id'])
            if operation=='cancel':
                assert jobs==[] and saved['status']=='cancelled'
            else:
                assert len(jobs)==1 and jobs[0][0]==edited['command_id']
                assert old_id!=edited['command_id'] and saved['status']=='sent'
        finally:agent.db.close()
