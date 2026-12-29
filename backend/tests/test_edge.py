import json
import time
import uuid
from datetime import datetime,timedelta,timezone
import pytest
from fastapi.testclient import TestClient
from backend.app.main import create_app
from backend.app.home_store import HomeError
from edge.agent import Agent
from edge.policy import Cooling,clothing,valid_sample,validate_rule


def packet(**extra):
    return dict(mode='simulation',measured_at=datetime.now(timezone.utc).isoformat(),sensors={'temperature_c':29,'humidity_pct':75},outputs={'fan':{'commissioned':False,'state':'off'}},**extra)


def test_cooling_hysteresis_hold_stale_and_interlock():
    p=Cooling(dict(enabled=True,hold_s=2,min_switch_s=2))
    s=valid_sample({'temperature_c':29})
    assert p.decide(s,'off',now=100) is None
    assert p.decide(s,'off',now=102)=='on'
    assert p.decide({'temperature_c':27},'on',now=106) is None
    assert p.decide({'temperature_c':25},'on',now=108) is None
    assert p.decide({'temperature_c':25},'on',now=110)=='off'
    assert p.decide(s,'off',age=100,now=120) is None
    assert p.decide({**s,'gas_alarm':True},'off',now=130) is None
    p.override_until=200
    assert p.decide(s,'off',now=150) is None


def test_sensor_sanitizing_and_honest_recommendations():
    s=valid_sample({'temperature_c':float('nan'),'humidity_pct':900,'water_detected':'false'})
    assert all(v is None for v in s.values())
    assert 'unavailable' in clothing(s)
    assert 'extra layer' in clothing({'temperature_c':10})
    assert 'not an outdoor weather forecast' in clothing({'temperature_c':29,'water_detected':True})
    with pytest.raises(ValueError):validate_rule({'on_c':26,'off_c':28})


def test_agent_expiry_dedup_restart_and_offline_timer(tmp_path):
    cfg=dict(mode='simulation',state_dir=str(tmp_path),rule={'enabled':False})
    a=Agent(cfg);key=uuid.uuid4().hex
    v=dict(id=key,output='fan',action='on',expires_at=(datetime.now(timezone.utc)+timedelta(seconds=30)).isoformat())
    assert a.command(v)['status']=='acknowledged';assert a.io.state['fan']=='on'
    assert a.command(v)['status']=='acknowledged'
    expired={**v,'id':'expired','expires_at':(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()}
    assert a.command(expired)['status']=='failed'
    timer={**v,'id':'timer','kind':'schedule','action':'off','due_at':(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()}
    assert a.command(timer)['status']=='accepted';a.db.close()
    b=Agent(cfg);b.tick();assert b.io.state['fan']=='off'
    assert b.command(timer)['status']=='acknowledged'


def test_uncommissioned_output_and_conflicting_pins(tmp_path):
    from edge.agent import IO
    with pytest.raises(ValueError):IO({'hardware':{'fan':{'enabled':True,'pin':2},'servo':{'enabled':True,'pin':2}}})
    a=Agent(dict(mode='simulation',state_dir=str(tmp_path)))
    a.last_sample={'gas_alarm':True}
    v=dict(id='gasfan',output='fan',action='on',expires_at=(datetime.now(timezone.utc)+timedelta(seconds=30)).isoformat())
    assert a.command(v)['status']=='failed'


def test_outbound_link_binding_command_receipt_and_rules(tmp_path):
    app=create_app(tmp_path)
    with TestClient(app) as c:
        assert c.get('/api/edge/state').status_code==401
        token=c.post('/api/pair',json={'code':app.state.runtime.pair_code}).json()['token'];c.headers['Authorization']='Bearer '+token
        enrolled=c.post('/api/edge/enroll',json={'node_id':'test-pi'}).json()
        with c.websocket_connect('/ws/pi') as ws:
            ws.send_json({'node_id':'test-pi','token':enrolled['token']});ws.send_json(packet());ws.receive_json()
            binding={'node_id':'test-pi','device_id':'living-ac','output':'fan','enabled':True}
            assert c.post('/api/edge/bind',json=binding).status_code==409
            assert c.post('/api/edge/bind',json={**binding,'simulation':True}).status_code==200
            cid=uuid.uuid4().hex
            r=c.post('/api/home/commands',json={'device_id':'living-ac','action':'on','request_id':cid}).json()
            assert r['status']=='queued' and r['mode']=='edge_simulation' and not r['state_verified']
            ws.send_json(packet());response=ws.receive_json();assert response['commands'][0]['id']==cid
            ws.send_json(packet(receipts=[{'id':cid,'status':'acknowledged','message':'SIMULATION output applied'}]));ws.receive_json()
            commands=c.get('/api/home/state').json()['commands'];assert next(v for v in commands if v['id']==cid)['status']=='acknowledged'
            assert c.put('/api/edge/rules/test-pi',json={'enabled':True}).json()['on_c']==28
            ws.send_json(packet());assert ws.receive_json()['rule']['enabled']
        with app.state.edge.db() as d:d.execute('UPDATE edge_nodes SET last=0')
        r=c.post('/api/home/commands',json={'device_id':'living-ac','action':'off','request_id':uuid.uuid4().hex}).json()
        assert r['status']=='failed'


def test_stale_environment_and_tag_revocation(tmp_path):
    app=create_app(tmp_path)
    with TestClient(app) as c:
        token=c.post('/api/pair',json={'code':app.state.runtime.pair_code}).json()['token'];c.headers['Authorization']='Bearer '+token
        c.post('/api/edge/enroll',json={'node_id':'pi'})
        bad=packet();bad['measured_at']='2000-01-01T00:00:00+00:00';app.state.edge.receive('pi',bad)
        assert app.state.edge.snapshot()['nodes'][0]['sensors']['temperature_c'] is None
        tag='a'*64
        assert c.put('/api/edge/tags/pi/'+tag,json={'enabled':True,'name':'Test'}).status_code==200
        assert c.put('/api/edge/tags/pi/'+tag,json={'enabled':False}).status_code==200
        with app.state.edge.db() as d:assert d.execute('SELECT count(*) FROM edge_tags').fetchone()[0]==0


def test_pi_timer_acceptance_completion_and_cancel_ack(tmp_path):
    app=create_app(tmp_path)
    with TestClient(app) as c:
        token=c.post('/api/pair',json={'code':app.state.runtime.pair_code}).json()['token'];c.headers['Authorization']='Bearer '+token
        c.post('/api/edge/enroll',json={'node_id':'pi'});edge=app.state.edge
        edge.receive('pi',packet())
        edge.bind(__import__('backend.app.edge_service',fromlist=['Binding']).Binding(node_id='pi',device_id='living-ac',output='fan',simulation=True))
        key=uuid.uuid4().hex
        due=(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat()
        r=c.post('/api/home/schedules',json={'request_id':key,'device_id':'living-ac','action':'off','due_at':due});assert r.status_code==200,r.text
        v=r.json();assert v['status']=='sent';cid=v['command_id']
        edge.receive('pi',packet(receipts=[{'id':cid,'status':'accepted'}]))
        assert not edge.pending('pi')
        edge.receive('pi',packet(receipts=[{'id':cid,'status':'acknowledged','message':'Output applied'}]))
        assert next(s for s in app.state.home.schedules() if s['id']==key)['status']=='completed'
        key2=uuid.uuid4().hex
        r=c.post('/api/home/schedules',json={'request_id':key2,'device_id':'living-ac','action':'off','due_at':due});assert r.status_code==200
        cid2=r.json()['command_id'];edge.receive('pi',packet(receipts=[{'id':cid2,'status':'accepted'}]))
        r=c.patch('/api/home/schedules/'+key2,json={'cancel':True});assert r.json()['status']=='cancellation_requested'
        cancel=next(v for v in edge.pending('pi') if v.get('kind')=='cancel')
        edge.receive('pi',packet(receipts=[{'id':cancel['id'],'status':'acknowledged','message':'Cancelled on Pi'}]))
        assert next(s for s in app.state.home.schedules() if s['id']==key2)['status']=='cancelled'


def test_expired_hardware_queue_and_single_servo_binding(tmp_path):
    from backend.app.edge_service import Binding
    app=create_app(tmp_path)
    with TestClient(app):
        e=app.state.edge;e.enroll('pi');e.receive('pi',packet())
        e.bind(Binding(node_id='pi',device_id='living-door',output='servo',simulation=True))
        with pytest.raises(HomeError):e.bind(Binding(node_id='pi',device_id='living-lock',output='servo',simulation=True))
        v=app.state.home.command('living-door','close',uuid.uuid4().hex,'test')
        with e.db() as d:
            raw=json.loads(d.execute('SELECT body FROM edge_queue WHERE id=?',(v['id'],)).fetchone()[0]);raw['expires_at']='2000-01-01T00:00:00+00:00';d.execute('UPDATE edge_queue SET body=? WHERE id=?',(json.dumps(raw),v['id']))
        assert not e.pending('pi')
        assert app.state.home.commands()[0]['status']=='expired'
