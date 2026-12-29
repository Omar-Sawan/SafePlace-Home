import asyncio,json,uuid
from pathlib import Path
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from backend.app.command_text import prepare_request
from backend.app.assistant import shortcuts
from backend.app.main import create_app
from backend.app.voice import VoiceService

@pytest.mark.parametrize('text,device,action,delay',[
 ('Clsoe the livng-room door','living-door','close',0),
 ('Trun off the fann aftr 15 minues','living-ac','off',900),
 ('شغّل المروحه','living-ac','on',0),
 ('إقفل باب الصاله','living-door','close',0),
 ('Unlcok the lock','living-lock','unlock',0),
])
def test_bounded_corrections_preserve_intent(text,device,action,delay):
 intent=shortcuts(text)
 assert (intent.device_id,intent.action,intent.delay_seconds)==(device,action,delay)
 assert prepare_request(text).corrections

@pytest.mark.parametrize('text',["Dont clsoe the living room door",'Turn of the fan','Turn on or off the fan','لو شغل المروحه','متقفلش باب الصاله','Clsoe the garage door'])
def test_uncertain_or_negated_request_never_becomes_action(text):
 assert shortcuts(text).tool=='clarify'

def test_short_action_words_and_numbers_are_not_repaired():
 assert prepare_request('of on off open close lock unlock 15 26').text=='of on off open close lock unlock 15 26'
 assert shortcuts('air conditioner').tool not in ['control_device','create_schedule']
 assert prepare_request('trun off fan aftr ١٥ minues').text=='turn off fan after ١٥ minutes'

def test_correction_audit_and_idempotency(tmp_path):
 app=create_app(tmp_path)
 with TestClient(app) as c:
  c.headers['Authorization']='Bearer '+c.post('/api/pair',json={'code':app.state.runtime.pair_code}).json()['token']
  app.state.home.ai_settings(dict(model='qwen3:4b',num_gpu=0,num_ctx=2048,enabled=False,chat_retention_days=30))
  payload={'request_id':uuid.uuid4().hex,'message':'Clsoe the livng-room door'}
  response=c.post('/api/home/chat',json=payload).json()
  assert response['status']=='state_verified' and response['result']['mode']=='simulation'
  assert response['user']==payload['message'] and response['corrections']
  assert response['interpreted_text']=='close the living-room door'
  assert c.post('/api/home/chat',json=payload).json()==response
  assert c.get('/api/home/chat').json()[-1]['corrections']==response['corrections']
  assert len(c.get('/api/home/state').json()['commands'])==1
  unlock=c.post('/api/home/chat',json={'request_id':uuid.uuid4().hex,'message':'Unlcok the lock'}).json()
  assert unlock['status']=='awaiting_confirmation'
  before=c.get('/api/home/state').json()['commands']
  rejected=c.post('/api/home/chat',json={'request_id':uuid.uuid4().hex,'message':'Turn of the fan'}).json()
  assert rejected['status']=='clarification' and c.get('/api/home/state').json()['commands']==before

@pytest.mark.parametrize('probability,expected',[(.1,False),(.9,True)])
def test_unclear_speech_requires_repeat_and_cli_uses_quality_settings(tmp_path,monkeypatch,probability,expected):
 from backend.app import voice as module
 service=VoiceService(tmp_path);service.ready=lambda:True
 class Proc:
  returncode=0
  async def wait(self):return 0
 async def launch(*args,**kwargs):
  assert args[args.index('-bs')+1]=='5' and '-ojf' in args and '--prompt' in args and '-ng' in args
  assert 'shell' not in kwargs
  output=Path(args[args.index('-of')+1]).with_suffix('.json')
  output.write_text(json.dumps({'transcription':[{'text':'Clsoe the livng room door','tokens':[{'text':w,'p':probability} for w in ['Clsoe','room','door']]}]}))
  return Proc()
 monkeypatch.setattr(module.asyncio,'create_subprocess_exec',launch)
 if expected:
  result=asyncio.run(service.transcribe(b'fixture','en'))
  assert result['text']=='close the living room door' and result['original_text'].startswith('Clsoe') and result['corrections']
 else:
  with pytest.raises(HTTPException) as error:asyncio.run(service.transcribe(b'fixture','en'))
  assert error.value.status_code==422
