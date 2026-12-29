import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';

import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:safeplace/client.dart';
import 'package:safeplace/voice_controls.dart';

class VoiceClient extends SafePlaceClient {
  final calls = <String>[];
  Completer<Json>? pending;
  @override
  Future<dynamic> request(
    String path, {
    Json? body,
    String method = 'GET',
    String? server,
  }) async {
    calls.add(path);
    expect(path, 'voice/transcribe');
    expect(body!['language'], 'ar');
    return pending == null
        ? {'text': 'Turn on the fan', 'review_required': true}
        : pending!.future;
  }
}

dynamic nativeDefault(MethodCall call) {
  if (call.method == 'inputs') {
    return {'selectedId': 'default', 'devices': <dynamic>[]};
  }
  if (call.method == 'inputStatus') {
    return {
      'recording': true,
      'activeInput': 'Phone microphone',
      'level': 0.05,
    };
  }
  return call.method == 'stop' ? 'WAV_BASE64' : true;
}

void main() {
  setUp(() {
    SharedPreferencesAsyncPlatform.instance =
        InMemorySharedPreferencesAsync.empty();
  });
  const channel = MethodChannel('safeplace/voice');
  testWidgets(
    'Voice command mode uses Arabic and returns a brief acknowledgment',
    (tester) async {
      final native = <String>[];
      final client = VoiceClient();
      String draft = '';
      tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, (
        call,
      ) async {
        native.add(call.method);
        return nativeDefault(call);
      });
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: VoiceControls(
              client: client,
              onText: (s) => draft = s,
              disabled: false,
              onCommand: (_) async => {
                'status': 'queued',
                'result': <String, dynamic>{},
              },
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(native, ['inputs']);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Record request'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Stop & send command'));
      await tester.pumpAndSettle();
      expect(draft, 'Turn on the fan');
      expect(native.where((method) => method == 'speak'), isEmpty);
      expect(client.calls, ['voice/transcribe']);
      expect(find.text('تم إرسال الطلب.'), findsOneWidget);
      await tester.pumpWidget(const SizedBox.shrink());
      client.dispose();
      tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
        channel,
        null,
      );
    },
  );
  testWidgets('Cancel ignores a late transcription', (tester) async {
    final client = VoiceClient()..pending = Completer<Json>();
    String draft = '';
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      channel,
      (call) async => nativeDefault(call),
    );
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: VoiceControls(
            client: client,
            onText: (s) => draft = s,
            disabled: false,
            onCommand: (_) async => {
              'status': 'queued',
              'result': <String, dynamic>{},
            },
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Record request'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Stop & send command'));
    await tester.pump();
    await tester.tap(find.text('Cancel'));
    await tester.pump();
    client.pending!.complete({'text': 'Late result'});
    await tester.pumpAndSettle();
    expect(draft, isEmpty);
    expect(find.text('Recording cancelled.'), findsOneWidget);
    await tester.pumpWidget(const SizedBox.shrink());
    client.dispose();
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      channel,
      null,
    );
  });
  testWidgets('Permission denial is shown without sending anything', (
    tester,
  ) async {
    final client = VoiceClient();
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, (
      call,
    ) async {
      if (call.method == 'start') {
        throw PlatformException(
          code: 'VOICE',
          message: 'Microphone permission denied',
        );
      }
      return nativeDefault(call);
    });
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: VoiceControls(
            client: client,
            onText: (_) {},
            disabled: false,
            onCommand: (_) async => {
              'status': 'queued',
              'result': <String, dynamic>{},
            },
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Record request'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Microphone permission denied'), findsOneWidget);
    expect(client.calls, isEmpty);
    await tester.pumpWidget(const SizedBox.shrink());
    client.dispose();
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      channel,
      null,
    );
  });
  testWidgets('Transcribe only fills the draft without sending', (
    tester,
  ) async {
    final client = VoiceClient();
    int sent = 0;
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      channel,
      (call) async => nativeDefault(call),
    );
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: VoiceControls(
            client: client,
            onText: (_) {},
            disabled: false,
            onCommand: (_) async {
              sent++;
              return {'status': 'queued'};
            },
          ),
        ),
      ),
    );
    await tester.tap(find.byTooltip('Voice options'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Run command'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Transcribe only').last);
    await tester.pumpAndSettle();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Record request'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Stop & transcribe'));
    await tester.pumpAndSettle();
    expect(sent, 0);
    expect(find.textContaining('Transcribed only.'), findsOneWidget);
    await tester.pumpWidget(const SizedBox.shrink());
    client.dispose();
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      channel,
      null,
    );
  });
  testWidgets('Capture limit cancels rather than sending a truncated request', (
    tester,
  ) async {
    final client = VoiceClient();
    int sent = 0;
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      channel,
      (call) async => nativeDefault(call),
    );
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
    await tester.pump(const Duration(seconds: 20));
    await tester.pumpAndSettle();
    expect(sent, 0);
    expect(client.calls, isEmpty);
    expect(find.textContaining('20-second limit reached'), findsOneWidget);
    await tester.pumpWidget(const SizedBox.shrink());
    client.dispose();
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      channel,
      null,
    );
  });
  testWidgets('Brief speech cannot bypass an unlock confirmation', (
    tester,
  ) async {
    final client = VoiceClient();
    final speech = <String>[];
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, (
      call,
    ) async {
      if (call.method == 'speak') {
        speech.add(call.arguments['text'] as String);
      }
      return nativeDefault(call);
    });
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: VoiceControls(
            client: client,
            onText: (_) {},
            disabled: false,
            onCommand: (_) async => {
              'status': 'awaiting_confirmation',
              'reply': 'long pretend success',
              'result': {'status': 'awaiting_confirmation'},
            },
          ),
        ),
      ),
    );
    await tester.tap(find.byTooltip('Voice options'));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(Checkbox));
    await tester.pumpAndSettle();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Record request'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Stop & send command'));
    await tester.pumpAndSettle();
    expect(speech, ['أكد فتح القفل أولاً.']);
    await tester.pumpWidget(const SizedBox.shrink());
    client.dispose();
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      channel,
      null,
    );
  });
}
