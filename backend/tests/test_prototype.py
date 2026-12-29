import pytest
from backend.app.assistant import shortcuts
from backend.app.prototype import prototype_devices

@pytest.mark.parametrize('text,device,action,delay',[
 ('Open the fan','living-ac','on',0),('Close the fan','living-ac','off',0),
 ('Open the door','living-door','open',0),('Close the door','living-door','close',0),
 ('Close the fan after 15 minutes','living-ac','off',900),
 ('افتح المروحة','living-ac','on',0),('اقفل المروحة','living-ac','off',0),
 ('افتح الباب','living-door','open',0),('اقفل الباب','living-door','close',0),
 ('Clsoe the door','living-door','close',0),
])
def test_short_prototype_commands(text,device,action,delay):
 v=shortcuts(text);assert (v.device_id,v.action,v.delay_seconds)==(device,action,delay)

def test_single_servo_catalog_hides_extra_room_demos_without_mutation():
 devices=[{'id':'living-ac','mode':'simulation','name':'Living-room fan'}, {'id':'living-door','mode':'simulation','name':'Living-room door'}, {'id':'living-lock','mode':'simulation'}, {'id':'bedroom-door','mode':'simulation'}]
 result=prototype_devices(devices)
 assert [v['name'] for v in result]==['Fan','Door'] and len(devices)==4
 assert devices[0]['name']=='Living-room fan'
 devices[2]['mode']='hardware'
 result=prototype_devices(devices)
 assert result[1]['id']=='living-lock'
 assert shortcuts('Open the door',result[1]['id']).action=='unlock'
 assert shortcuts('Close the door',result[1]['id']).action=='lock'

@pytest.mark.parametrize('text',["Don't open the fan",'Close the bedroom door','Turn on the bedroom light','Open the garage door','Turn on the fan and close the door'])
def test_unsupported_or_ambiguous_prototype_request_does_not_execute(text):
 assert shortcuts(text).tool=='clarify'
