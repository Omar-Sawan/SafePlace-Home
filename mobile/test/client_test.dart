import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:safeplace/client.dart';

void main() {
  test('Invalid and null readings stay unavailable', () {
    final reading = Reading({
      'gas_sensor_ok': false,
      'gas_adc_v': 1.5,
      'tilt_valid': false,
      'tilt_change_deg': 0,
    });
    expect(reading.gas, isNull);
    expect(reading.tilt, isNull);
    expect(Reading({'gas_sensor_ok': true, 'gas_adc_v': null}).gas, isNull);
  });
  test('Strong shaking invalidates tilt', () {
    expect(
      Reading({
        'tilt_valid': true,
        'tilt_change_deg': 3,
        'alarms': {'suspected_earthquake': true},
      }).tilt,
      isNull,
    );
  });
  test('Server address validation', () {
    expect(
      SafePlaceClient.validateAddress('http://laptop.local:8000').host,
      'laptop.local',
    );
    expect(
      () => SafePlaceClient.validateAddress('ftp://laptop'),
      throwsFormatException,
    );
  });
  test('WebSocket authentication and shared payload decoding', () async {
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    final done = server.listen((request) async {
      final ws = await WebSocketTransformer.upgrade(request);
      ws.listen((message) {
        expect((jsonDecode(message as String) as Json)['token'], 'test-token');
        ws.add(
          jsonEncode({
            'api_version': '1.0',
            'telemetry': {'gas_adc_v': null, 'source': 'simulation'},
          }),
        );
      });
    });
    final socket = await WebSocket.connect(
      'ws://127.0.0.1:${server.port}/ws/live',
    );
    socket.add(jsonEncode({'token': 'test-token'}));
    final message = jsonDecode(await socket.first as String) as Json;
    expect(message['api_version'], '1.0');
    expect((message['telemetry'] as Json)['gas_adc_v'], isNull);
    await socket.close();
    await done.cancel();
    await server.close(force: true);
  });
}
