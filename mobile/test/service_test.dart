import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:safeplace/client.dart';

class MemoryPreferences extends SharedPreferencesAsync {
  final Map<String, Object> values = {};
  @override
  Future<String?> getString(String key) async => values[key] as String?;
  @override
  Future<List<String>?> getStringList(String key) async =>
      values[key] as List<String>?;
  @override
  Future<void> setString(String key, String value) async {
    values[key] = value;
  }

  @override
  Future<void> setStringList(String key, List<String> value) async {
    values[key] = value;
  }
}

void main() {
  setUp(() {
    SharedPreferencesAsyncPlatform.instance =
        InMemorySharedPreferencesAsync.empty();
  });
  test('Client authenticates, caches, deduplicates and reconnects', () async {
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    final sockets = <WebSocket>[];
    final event = {
      'event_id': 'e1',
      'device_id': 'demo',
      'source': 'simulation',
      'state': 'start',
      'type': 'gas_detected',
      'timestamp': DateTime.now().toUtc().toIso8601String(),
    };
    final payload = {
      'api_version': '1.0',
      'status': {'mode': 'simulation', 'connected': true, 'stale': false},
      'telemetry': {
        'source': 'simulation',
        'gas_sensor_ok': true,
        'gas_adc_v': 1.2,
      },
      'events': [event],
      'history': [],
    };
    var connections = 0;
    final listener = server.listen((request) async {
      final socket = await WebSocketTransformer.upgrade(request);
      sockets.add(socket);
      connections++;
      socket.listen((message) {
        expect((jsonDecode(message as String) as Json)['token'], 'saved-token');
        socket.add(jsonEncode(payload));
      });
    });
    final prefs = MemoryPreferences();
    final client = SafePlaceClient(preferences: prefs)
      ..address = 'http://127.0.0.1:${server.port}'
      ..token = 'saved-token';
    var notifications = 0;
    client.onHazard = (event) async {
      notifications++;
    };
    await client.connect();
    await Future<void>.delayed(const Duration(milliseconds: 200));
    expect(client.connected, isTrue);
    expect(client.stale, isFalse);
    expect(client.reading.gas, 1.2);
    expect(notifications, 1);
    expect(prefs.values['cached'], isA<String>());
    sockets.first.add(jsonEncode(payload));
    await Future<void>.delayed(const Duration(milliseconds: 100));
    expect(notifications, 1);
    await sockets.first.close();
    await Future<void>.delayed(const Duration(milliseconds: 100));
    expect(client.stale, isTrue);
    await Future<void>.delayed(const Duration(milliseconds: 3300));
    expect(connections, 2);
    expect(client.connected, isTrue);
    expect(notifications, 1);
    client.dispose();
    for (final socket in sockets) {
      await socket.close();
    }
    await listener.cancel();
    await server.close(force: true);
  });
}
