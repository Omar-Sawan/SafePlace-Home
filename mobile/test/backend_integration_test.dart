import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:safeplace/client.dart';

const server = String.fromEnvironment('SAFEPLACE_TEST_SERVER');
const code = String.fromEnvironment('SAFEPLACE_TEST_PAIR');

Future<void> awaitCondition(bool Function() condition) async {
  for (var i = 0; i < 100; i++) {
    if (condition()) {
      return;
    }
    await Future<void>.delayed(const Duration(milliseconds: 100));
  }
  throw StateError('Live update timed out');
}

void main() {
  test(
    'Flutter client pairs and receives real FastAPI hazard transitions',
    () async {
      SharedPreferencesAsyncPlatform.instance =
          InMemorySharedPreferencesAsync.empty();
      final client = SafePlaceClient();
      var notices = 0;
      client.onHazard = (event) async {
        notices++;
      };
      try {
        await client.pair(server, code);
        await awaitCondition(
          () => client.connected && client.reading.raw.isNotEmpty,
        );
        expect(client.status['mode'], 'simulation');
        await client.request(
          'simulation',
          body: {'scenario': 'gas_leak', 'action': 'start'},
          method: 'POST',
        );
        await awaitCondition(
          () => (client.reading.raw['alarms'] as Json)['gas'] == true,
        );
        await awaitCondition(() => notices == 1);
        final event = client.events.firstWhere(
          (event) =>
              event['type'] == 'gas_detected' && event['state'] == 'start',
        );
        await client.requestHelp(event, 'Integration help request');
        final requests = await client.request('help-requests') as List;
        expect(requests.single['event_id'], event['event_id']);
        expect(requests.single['status'], 'logged');
        final alertsBefore = await client.request(
          'mobile/alerts?since=2026-01-01T00:00:00Z',
        ) as List;
        expect(
          alertsBefore.any((value) => value['event_id'] == event['event_id']),
          isTrue,
        );
        await client.acknowledge(event);
        final alertsAfter = await client.request(
          'mobile/alerts?since=2026-01-01T00:00:00Z',
        ) as List;
        expect(
          alertsAfter.any((value) => value['event_id'] == event['event_id']),
          isFalse,
        );
        final stored = await client.request('events') as List;
        expect(
          stored.any(
            (value) =>
                value['event_id'] == event['event_id'] &&
                value['acknowledged'] == true,
          ),
          isTrue,
        );
        expect(await client.request('telemetry/history'), isNotEmpty);
        await client.request(
          'simulation',
          body: {'scenario': 'normal', 'action': 'reset'},
          method: 'POST',
        );
        await awaitCondition(
          () => (client.reading.raw['alarms'] as Json)['gas'] == false,
        );
        expect(client.stale, isFalse);
      } finally {
        client.dispose();
      }
    },
    skip: server.isEmpty || code.isEmpty,
  );
}
