"""Deterministic local decisions. The language model never drives GPIO directly."""
import math
import time

def rpm_from_pulses(pulses,elapsed,pulses_per_revolution=2):
    if pulses<0 or elapsed<=0 or pulses_per_revolution<=0:raise ValueError('Invalid RPM measurement window')
    return 60*pulses/(elapsed*pulses_per_revolution)

DEFAULT_RULE = dict(enabled=False,on_c=28.0,off_c=26.0,hold_s=15,min_switch_s=30,stale_s=30,override_s=900,motion_armed=False,require_motion=False,vacancy_off=False,motion_hold_s=300)


def validate_rule(value):
    r={**DEFAULT_RULE,**value}
    if set(r)-set(DEFAULT_RULE):raise ValueError('Unknown rule field')
    booleans={'enabled','motion_armed','require_motion','vacancy_off'}
    if any(type(r[k]) is not bool for k in booleans):raise ValueError('Policy switches must be boolean')
    for key in set(DEFAULT_RULE)-booleans:
        if type(r[key]) not in (int,float) or not math.isfinite(r[key]):raise ValueError('Invalid rule value')
    if not 0<=r['off_c']<r['on_c']<=50:raise ValueError('Use 0 <= OFF < ON <= 50 C')
    for key in ['hold_s','min_switch_s','stale_s','override_s','motion_hold_s']:
        if not 2<=r[key]<=86400:raise ValueError('Rule times must be 2..86400 seconds')
    return r


def valid_sample(value):
    out={}
    for key,lo,hi in [('temperature_c',0,50),('humidity_pct',0,100),('gas_adc_v',0,5),('vibration_rms_g',0,32),('tilt_change_deg',0,180),('fan_rpm',0,30000)]:
        v=value.get(key)
        out[key]=v if type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi else None
    for key in ['water_detected','possible_flame','gas_alarm','vibration_alarm','tilt_alarm','motion_detected','fan_spinning']:
        out[key]=value.get(key) if type(value.get(key)) is bool else None
    return out


def clothing(sample,fresh=True):
    t=sample.get('temperature_c') if fresh else None
    if t is None:return 'Temperature unavailable or stale. No clothing recommendation is available.'
    answer='Near this sensor: '
    answer+=('consider an extra layer.' if t<20 else 'light clothing may be more comfortable.' if t>28 else 'comfortable light layers may suit these conditions.')
    if (sample.get('humidity_pct') or 0)>=70:answer+=' Humidity is high; breathable clothing may help.'
    if sample.get('water_detected'):answer+=' Water is on the plate; check outside before deciding whether to take rain protection.'
    return answer+' These are local sensor conditions, not an outdoor weather forecast.'


class Cooling:
    def __init__(self,rule=None):
        self.rule=validate_rule(rule or {})
        self.candidate=None;self.since=0;self.last_switch=0;self.override_until=0;self.last_motion=None;self.motion_observed_since=None

    def decide(self,sample,fan,age=0,now=None):
        now=time.monotonic() if now is None else now
        r=self.rule;t=sample.get('temperature_c')
        motion=sample.get('motion_detected')
        if motion is not None:
            if self.motion_observed_since is None:self.motion_observed_since=now
            if motion:self.last_motion=now
        else:self.motion_observed_since=None
        # Missing temperature cannot silently clear a continuing high-temperature condition.
        if not r['enabled'] or now<self.override_until or age>r['stale_s'] or t is None:
            self.candidate=None;return None
        # An ordinary fan is not an approved response to suspected gas or flame.
        if sample.get('gas_alarm') or sample.get('possible_flame'):
            self.candidate=None;return None
        action='on' if t>r['on_c'] and fan!='on' else 'off' if t<r['off_c'] and fan=='on' else None
        recent=self.last_motion is not None and now-self.last_motion<r['motion_hold_s']
        if action=='on' and r['require_motion'] and (motion is None or not recent):action=None
        if r['vacancy_off'] and fan=='on' and motion is False and self.motion_observed_since is not None and now-max(self.last_motion or self.motion_observed_since,self.motion_observed_since)>=r['motion_hold_s']:
            action='off'
        if action!=self.candidate:self.candidate=action;self.since=now
        if action and now-self.since>=r['hold_s'] and now-self.last_switch>=r['min_switch_s']:
            self.last_switch=now;self.candidate=None;return action
        return None
