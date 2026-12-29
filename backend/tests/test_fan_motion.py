import json
import time
import pytest
from edge.policy import Cooling,valid_sample,rpm_from_pulses
from edge.agent import Agent,IO

def test_motion_gates_cooling_and_timeout_respects_override():
    p=Cooling({'enabled':True,'require_motion':True,'vacancy_off':True,'motion_hold_s':10,'hold_s':2,'min_switch_s':2})
    assert p.decide({'temperature_c':30,'motion_detected':False},'off',now=100) is None
    assert p.decide({'temperature_c':30,'motion_detected':True},'off',now=101) is None
    assert p.decide({'temperature_c':30,'motion_detected':True},'off',now=103)=='on'
    assert p.decide({'temperature_c':30,'motion_detected':False},'on',now=115) is None
    assert p.decide({'temperature_c':30,'motion_detected':False},'on',now=117)=='off'
    p.override_until=300
    assert p.decide({'temperature_c':30,'motion_detected':False},'on',now=200) is None

def test_unknown_motion_does_not_prove_vacancy():
    p=Cooling({'enabled':True,'vacancy_off':True,'motion_hold_s':2,'hold_s':2,'min_switch_s':2})
    for t in [100,110,120]:assert p.decide({'temperature_c':27,'motion_detected':None},'on',now=t) is None

def test_rpm_math_and_invalid_samples():
    assert rpm_from_pulses(80,1,2)==2400
    assert rpm_from_pulses(0,3,2)==0
    with pytest.raises(ValueError):rpm_from_pulses(2,0)
    s=valid_sample({'motion_detected':True,'fan_spinning':False,'fan_rpm':float('inf')})
    assert s['motion_detected'] and s['fan_spinning'] is False and s['fan_rpm'] is None

def test_motion_alert_arming_and_no_invented_fan_feedback(tmp_path):
    a=Agent({'mode':'simulation','state_dir':str(tmp_path),'demo':{'motion_detected':False,'fan_spinning':True,'fan_rpm':1200}})
    a.tick();a.cooling.rule['motion_armed']=True;a.config['demo']['motion_detected']=True;a.tick();a.tick()
    a.io.state['fan']='on';a.io.fan_changed=time.monotonic()-20;a.config['demo'].update(fan_spinning=False,fan_rpm=0);a.tick();a.tick()
    events=[json.loads(r[0]) for r in a.db.execute('SELECT body FROM events')]
    assert len([v for v in events if v['type']=='motion_alert'])==1
    assert not [v for v in events if v['type']=='fan_stall' and v['active']]
    assert a.last_sample['fan_rpm'] is None and a.last_sample['fan_spinning'] is None
    a.db.close()

def test_tach_rejects_low_side_ground_switch_and_unverified_interface():
    with pytest.raises(ValueError,match='RPM feedback is disabled'):
        IO({'mode':'hardware','hardware':{'fan':{'control_mode':'switched_dc'},'tach':{'enabled':True,'pin':17,'electrical_verified':True}}})

def test_on_off_rejects_speed_mode_and_unknown_switch():
    with pytest.raises(ValueError,match='ON/OFF only'):IO({'hardware':{'fan':{'control_mode':'four_wire_pwm'}}})
    with pytest.raises(ValueError,match='replacement switching module'):
        IO({'mode':'hardware','hardware':{'fan':{'enabled':True,'commissioned':True,'pin':17}}})
