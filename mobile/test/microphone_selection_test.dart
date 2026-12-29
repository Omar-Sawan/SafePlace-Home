import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:safeplace/client.dart';
import 'package:safeplace/voice_controls.dart';

class MicClient extends SafePlaceClient {
  int requests = 0;
  @override
  Future<dynamic> request(
    String path, {
    Json? body,
    String method = 'GET',
    String? server,
  }) async {
    requests++;
    return {'text': 'Turn on the fan'};
  }
}

void main() {
  setUp(() {
    SharedPreferencesAsyncPlatform.instance =
        InMemorySharedPreferencesAsync.empty();
  });
  const channel = MethodChannel('safeplace/voice');
  testWidgets('saved input is loaded, changed and passed to native recording', (
    tester,
  ) async {
    String saved = '11';
    String? started;
    int captures = 0, lists = 0;
    final client = MicClient();
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, (
      call,
    ) async {
      if (call.method == 'inputs') {
        lists++;
        return {
          'selectedId': saved,
          'devices': [
            {'id': '11', 'label': 'Phone microphone'},
            {'id': '22', 'label': 'USB test mic'},
          ],
        };
      }
      if (call.method == 'selectInput') {
        saved = call.arguments['id'] as String;
        return true;
      }
      if (call.method == 'start') {
        captures++;
        started = call.arguments['inputId'] as String;
        return true;
      }
      if (call.method == 'inputStatus') {
        return {'recording': true, 'activeInput': 'USB test mic', 'level': .05};
      }
      return true;
    });
    Widget screen() => MaterialApp(
      home: Scaffold(
        body: VoiceControls(client: client, onText: (_) {}, disabled: false),
      ),
    );
    await tester.pumpWidget(screen());
    await tester.pumpAndSettle();
    expect(captures, 0);
    await tester.tap(find.byTooltip('Voice options'));
    await tester.pumpAndSettle();
    final finder = find.byKey(const Key('voice-microphone'));
    expect(tester.widget<DropdownButton<String>>(finder).value, '11');
    await tester.tap(finder);
    await tester.pumpAndSettle();
    await tester.tap(find.text('USB test mic').last);
    await tester.pumpAndSettle();
    expect(saved, '22');
    await tester.tap(find.byTooltip('Refresh microphones'));
    await tester.pumpAndSettle();
    expect(lists, 2);
    expect(captures, 0);
    await tester.tap(find.text('Record request'));
    await tester.pumpAndSettle();
    expect(started, '22');
    expect(find.text('Active input: USB test mic'), findsOneWidget);
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(client.requests, 0);
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pumpAndSettle();
    await tester.pumpWidget(screen());
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Voice options'));
    await tester.pumpAndSettle();
    expect(tester.widget<DropdownButton<String>>(finder).value, '22');
    await tester.pumpWidget(const SizedBox.shrink());
    client.dispose();
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      channel,
      null,
    );
  });
  testWidgets('missing selected input reports error and never submits', (
    tester,
  ) async {
    final client = MicClient();
    int sent = 0;
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, (
      call,
    ) async {
      if (call.method == 'inputs') {
        return {'selectedId': 'missing', 'devices': <dynamic>[]};
      }
      if (call.method == 'start') {
        throw PlatformException(
          code: 'VOICE',
          message: 'Selected microphone is unavailable. Refresh inputs or choose System default.',
        );
      }
      return true;
    });
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: VoiceControls(
            client: client,
            onText: (_) {},
            disabled: false,
            onCommand: (_) async {
              sent++;
              return {};
            },
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Record request'));
    await tester.pumpAndSettle();
    expect(
      find.textContaining('Selected microphone is unavailable'),
      findsOneWidget,
    );
    expect(sent, 0);
    expect(client.requests, 0);
    await tester.pumpWidget(const SizedBox.shrink());
    client.dispose();
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      channel,
      null,
    );
  });
  testWidgets(
    'route loss cancels capture before any transcription or command',
    (tester) async {
      final client = MicClient();
      int sent = 0, cancels = 0;
      tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, (
        call,
      ) async {
        if (call.method == 'inputs') {
          return {'selectedId': 'default', 'devices': <dynamic>[]};
        }
        if (call.method == 'inputStatus') {
          return {
            'recording': false,
            'error': 'Selected microphone disconnected. Record again.',
          };
        }
        if (call.method == 'cancel') cancels++;
        return true;
      });
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: VoiceControls(
              client: client,
              onText: (_) {},
              disabled: false,
              onCommand: (_) async {
                sent++;
                return {};
              },
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('Record request'));
      await tester.pumpAndSettle();
      expect(
        find.text('Selected microphone disconnected. Record again.'),
        findsOneWidget,
      );
      expect(sent, 0);
      expect(client.requests, 0);
      expect(cancels, greaterThan(0));
      await tester.pumpWidget(const SizedBox.shrink());
      client.dispose();
      tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
        channel,
        null,
      );
    },
  );
}
