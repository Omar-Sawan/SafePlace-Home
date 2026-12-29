import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:safeplace/client.dart';
import 'package:safeplace/main.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';

class ScreenClient extends SafePlaceClient {
  @override
  Future<dynamic> request(
    String path, {
    Json? body,
    String method = 'GET',
    String? server,
  }) async => [];
}

void main() {
  setUp(() {
    SharedPreferencesAsyncPlatform.instance =
        InMemorySharedPreferencesAsync.empty();
  });
  testWidgets('Phone layout renders unavailable sensors and navigation', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final client = ScreenClient();
    client.snapshot = {
      'status': {'mode': 'simulation', 'connected': false, 'stale': true},
      'telemetry': {
        'gas_sensor_ok': false,
        'tilt_valid': false,
        'calibration_valid': false,
        'timestamp': '2026-01-01T00:00:00Z',
        'alarms': <String, dynamic>{},
      },
      'history': [],
      'events': [],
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
    expect(find.text('SIMULATION MODE'), findsOneWidget);
    expect(find.textContaining('Unavailable or stale'), findsWidgets);
    expect(tester.takeException(), isNull);
    await tester.tap(find.text('Sensors'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Tilt'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Tilt temporarily unavailable'), findsOneWidget);
    expect(tester.takeException(), isNull);
    await tester.tap(find.text('Alerts'));
    await tester.pumpAndSettle();
    expect(find.text('No matching events'), findsOneWidget);
    await tester.tap(find.text('History'));
    await tester.pumpAndSettle();
    expect(find.text('Load history'), findsOneWidget);
    expect(tester.takeException(), isNull);
    client.dispose();
  });
}
