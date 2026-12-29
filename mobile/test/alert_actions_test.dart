import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:safeplace/client.dart';
import 'package:safeplace/main.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';

class ResponseClient extends SafePlaceClient {
  final calls = <String>[];
  final bodies = <Json?>[];
  @override
  Future<dynamic> request(
    String path, {
    Json? body,
    String method = 'GET',
    String? server,
  }) async {
    calls.add(path);
    bodies.add(body);
    return <String, dynamic>{'status': 'logged'};
  }
}

void main() {
  testWidgets('Phone can confirm an incident and send a help message', (
    tester,
  ) async {
    SharedPreferencesAsyncPlatform.instance =
        InMemorySharedPreferencesAsync.empty();
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final client = ResponseClient();
    client.address = 'http://127.0.0.1:8000';
    client.snapshot = {
      'status': {'mode': 'simulation', 'connected': true, 'stale': false},
      'events': [
        {
          'event_id': 'gas-1',
          'device_id': 'demo',
          'source': 'simulation',
          'origin': 'test',
          'state': 'start',
          'type': 'gas_detected',
          'timestamp': DateTime.now().toUtc().toIso8601String(),
          'acknowledged': false,
        },
      ],
    };
    await tester.pumpWidget(
      MaterialApp(
        home: Home(
          client: client,
          light: false,
          sound: true,
          vibrate: true,
          notificationStatus: '',
          onNotifications: () {},
          onSettings: (key, value) async {},
        ),
      ),
    );
    await tester.tap(find.text('Alerts'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('gas detected'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Confirm alert'));
    await tester.pumpAndSettle();
    expect(client.calls.single, contains('events/gas-1/acknowledge'));
    await tester.tap(find.text('gas detected'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Request help'));
    await tester.pumpAndSettle();
    expect(find.text('Request help from laptop operator'), findsOneWidget);
    expect(
      find.textContaining('does not contact emergency services'),
      findsOneWidget,
    );
    await tester.enterText(
      find.byType(TextField).last,
      'Please check the gas alarm',
    );
    await tester.tap(find.text('Send request'));
    await tester.pumpAndSettle();
    expect(client.calls.last, 'help-requests');
    expect(client.bodies.last?['message'], 'Please check the gas alarm');
    expect(
      find.textContaining('Help request logged by laptop'),
      findsOneWidget,
    );
    expect(tester.takeException(), isNull);
    await tester.pump(const Duration(seconds: 2));
    await tester.pumpWidget(const SizedBox.shrink());
    client.dispose();
  });
}
