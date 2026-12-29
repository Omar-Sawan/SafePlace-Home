import 'package:flutter_test/flutter_test.dart';
import 'package:safeplace/client.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';

const server=String.fromEnvironment('SAFEPLACE_HOME_SERVER');
const code=String.fromEnvironment('SAFEPLACE_HOME_PAIR');

void main(){
 test('Real Flutter client uses local AI, controls devices and observes a completed timer',()async{
  SharedPreferencesAsyncPlatform.instance=InMemorySharedPreferencesAsync.empty();
  final client=SafePlaceClient();
  try{
   await client.pair(server,code);
   final chat=await client.request('home/chat',method:'POST',body:{'request_id':'flutter-live-chat-123','message':'Close the living-room door'}) as Json;
   expect(chat['engine'],'local_ai');expect(chat['status'],'state_verified');
   expect(chat['result']['mode'],'simulation');
   var state=await client.request('home/state') as Json;
   expect((state['devices'] as List).firstWhere((d)=>d['id']=='living-door')['state'],'closed');
   await client.request('home/schedules',method:'POST',body:{'request_id':'flutter-live-schedule-123','device_id':'living-ac','action':'off','due_at':DateTime.now().toUtc().add(const Duration(seconds:3)).toIso8601String()});
   for(var i=0;i<100;i++){
    state=await client.request('home/state') as Json;
    if((state['schedules'] as List).any((s)=>s['id']=='flutter-live-schedule-123'&&s['status']=='completed')) break;
    await Future<void>.delayed(const Duration(milliseconds:100));
   }
   expect((state['devices'] as List).firstWhere((d)=>d['id']=='living-ac')['state'],'off');
   expect((state['commands'] as List).where((v)=>v['schedule_id']=='flutter-live-schedule-123').length,1);
   await client.request('home/devices/bedroom-light/online',method:'POST',body:{'online':false});
   final failed=await client.request('home/commands',method:'POST',body:{'request_id':'flutter-offline-command-123','device_id':'bedroom-light','action':'on'}) as Json;
   expect(failed['status'],'failed');expect(failed['state_verified'],false);
   expect(await client.request('live'),isNotEmpty);
  }finally{client.dispose();}
 },skip:server.isEmpty||code.isEmpty,timeout:const Timeout(Duration(minutes:3)));
}
