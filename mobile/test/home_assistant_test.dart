import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter/services.dart';
import 'package:safeplace/client.dart';
import 'package:safeplace/home_assistant.dart';

class HomeClient extends SafePlaceClient {
  final calls = <String>[];
  @override
  Future<dynamic> request(
    String path, {
    Json? body,
    String method = 'GET',
    String? server,
  }) async {
    calls.add(path);
    if (path == 'home/state') {
      return <String, dynamic>{
        'rooms': ['Prototype'],
        'prototype_devices': [
          {
            'id': 'living-ac',
            'name': 'Fan',
            'room': 'Prototype',
            'kind': 'fan',
            'capabilities': ['on', 'off'],
            'mode': 'simulation',
            'state': 'on',
            'online': true,
            'last_update': DateTime.now().toUtc().toIso8601String(),
          },
        ],
        'devices': [
          {
            'id': 'living-ac',
            'name': 'Fan',
            'room': 'Living room',
            'kind': 'ac',
            'capabilities': ['on', 'off'],
            'mode': 'simulation',
            'state': 'on',
            'online': true,
            'last_update': DateTime.now().toUtc().toIso8601String(),
          },
        ],
        'commands': [],
        'schedules': [],
      };
    }
    if (path == 'home/chat' && method == 'GET') return [];
    if (path == 'home/ai') {
      return <String, dynamic>{
        'available': true,
        'model': 'qwen3:4b',
        'num_gpu': 20,
      };
    }
    if (path == 'home/chat') {
      return <String, dynamic>{
        'id': body!['request_id'],
        'user': body['message'],
        'reply': 'SIMULATION: Fan is now off.',
        'status': 'state_verified',
        'engine': 'local_ai',
        'result': <String, dynamic>{},
      };
    }
    return <String, dynamic>{};
  }
}

void main() {
  testWidgets(
    'Home assistant works at phone width and keeps simulation explicit',
    (tester) async {
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      SharedPreferencesAsyncPlatform.instance =
          InMemorySharedPreferencesAsync.empty();
      const voice = MethodChannel('safeplace/voice');
      tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
        voice,
        (call) async => call.method == 'inputs'
            ? {'selectedId': 'default', 'devices': <dynamic>[]}
            : true,
      );
      addTearDown(
        () => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
          voice,
          null,
        ),
      );
      final client = HomeClient();
      await tester.pumpWidget(
        MaterialApp(home: HomeAssistantScreen(client: client)),
      );
      await tester.pumpAndSettle();
      expect(find.text('PROTOTYPE · FAN AND SERVO DOOR'), findsOneWidget);
      await tester.enterText(find.byType(TextField), 'Turn off the AC');
      await tester.tap(find.byTooltip('Send message'));
      await tester.pumpAndSettle();
      expect(find.text('SIMULATION: Fan is now off.'), findsOneWidget);
      await tester.tap(find.text('Devices'));
      await tester.pumpAndSettle();
      expect(find.text('Fan'), findsOneWidget);
      await tester.tap(find.text('off'));
      await tester.pumpAndSettle();
      expect(client.calls, contains('home/commands'));
      await tester.tap(find.text('Schedules'));
      await tester.pumpAndSettle();
      expect(find.text('New schedule'), findsOneWidget);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox.shrink());
      client.dispose();
    },
  );
}
