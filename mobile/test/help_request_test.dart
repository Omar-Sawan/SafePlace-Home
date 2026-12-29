import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:safeplace/client.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';

void main() {
  test(
    'Lost help response retries the same authenticated request ID',
    () async {
      SharedPreferencesAsyncPlatform.instance =
          InMemorySharedPreferencesAsync.empty();
      final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
      final received = <Json>[];
      final auth = <String?>[];
      final subscription = server.listen((request) async {
        expect(request.uri.path, '/api/help-requests');
        auth.add(request.headers.value('Authorization'));
        received.add(
          jsonDecode(await utf8.decoder.bind(request).join()) as Json,
        );
        request.response.statusCode = received.length == 1 ? 503 : 200;
        request.response.write(jsonEncode({'status': 'logged'}));
        await request.response.close();
      });
      final client = SafePlaceClient();
      client.address = 'http://127.0.0.1:${server.port}';
      client.token = 'private-test-token';
      final event = <String, dynamic>{
        'source': 'simulation',
        'device_id': 'test-pi',
        'event_id': 'test-gas',
      };
      try {
        await expectLater(
          client.requestHelp(event, 'Please help'),
          throwsA(isA<HttpException>()),
        );
        await client.requestHelp(event, 'Please help');
        expect(received[0], received[1]);
        expect(received[1]['request_id'], matches(RegExp(r'^[a-f0-9]{32}$')));
        expect(auth, everyElement('Bearer private-test-token'));
        await client.requestHelp(event, 'Another message');
        expect(received[2]['request_id'], isNot(received[1]['request_id']));
      } finally {
        client.dispose();
        await subscription.cancel();
        await server.close(force: true);
      }
    },
  );
}
