import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'client.dart';
import 'voice_command.dart';

/// Native foreground microphone capture, followed by local laptop transcription.
class VoiceControls extends StatefulWidget {
  final SafePlaceClient client;
  final ValueChanged<String> onText;
  final bool disabled;
  final Future<Json?> Function(String)? onCommand;
  final ValueChanged<bool>? onBusyChanged;
  const VoiceControls({
    super.key,
    required this.client,
    required this.onText,
    required this.disabled,
    this.onCommand,
    this.onBusyChanged,
  });
  @override
  State<VoiceControls> createState() => _VoiceControlsState();
}

class _VoiceControlsState extends State<VoiceControls>
    with WidgetsBindingObserver {
  static const channel = MethodChannel('safeplace/voice');
  bool recording = false, working = false;
  String language = 'ar', note = '', transcript = '';
  bool commandMode = true,
      brief = false,
      submitting = false,
      optionsOpen = false;
  void notifyBusy() {
    widget.onBusyChanged?.call(recording || working);
  }

  List<Json> inputs = [];
  String inputId = 'default',
      inputNote = '',
      activeInput = '',
      originalTranscript = '';
  bool loadingInputs = false;
  double inputLevel = 0;
  Timer? inputPoll;
  bool pollingInput = false;

  Future<void> refreshInputs() async {
    if (recording || working || loadingInputs) return;
    setState(() => loadingInputs = true);
    try {
      final data = await channel.invokeMapMethod<String, dynamic>('inputs');
      if (!mounted) return;
      setState(() {
        inputs = ((data?['devices'] as List?) ?? [])
            .map((v) => Json.from(v as Map))
            .toList();
        inputId = data?['selectedId'] as String? ?? 'default';
        inputNote = '';
      });
    } catch (e) {
      if (mounted) setState(() => inputNote = 'Could not list microphones: $e');
    } finally {
      if (mounted) setState(() => loadingInputs = false);
    }
  }

  Future<void> selectInput(String id) async {
    setState(() => loadingInputs = true);
    try {
      await channel.invokeMethod<bool>('selectInput', {'id': id});
      if (mounted) {
        setState(() {
          inputId = id;
          inputNote = 'Microphone preference saved.';
        });
      }
    } catch (e) {
      if (mounted) setState(() => inputNote = '$e');
    } finally {
      if (mounted) setState(() => loadingInputs = false);
    }
  }

  Future<void> pollInput(int key) async {
    if (pollingInput || !recording || key != generation) return;
    pollingInput = true;
    try {
      final value = await channel.invokeMapMethod<String, dynamic>(
        'inputStatus',
      );
      if (!mounted || !recording || key != generation) return;
      final error = value?['error'] as String?;
      if (error != null && error.isNotEmpty) {
        cancel();
        setState(() => note = error);
        return;
      }
      setState(() {
        activeInput =
            value?['activeInput'] as String? ?? 'Checking microphone route';
        inputLevel = ((value?['level'] as num?)?.toDouble() ?? 0) * 5;
      });
    } catch (_) {
      // Recording failure is also checked by native stop before any submission.
    } finally {
      pollingInput = false;
    }
  }

  Timer? limit;
  int generation = 0;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    unawaited(refreshInputs());
  }

  Future<void> nativeCancel() async {
    try {
      await channel.invokeMethod<void>('cancel');
    } catch (_) {}
  }

  void cancel() {
    generation++;
    limit?.cancel();
    inputPoll?.cancel();
    unawaited(nativeCancel());
    if (mounted) {
      setState(() {
        recording = false;
        working = false;
        submitting = false;
        note = 'Recording cancelled.';
        inputLevel = 0;
      });
      notifyBusy();
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      unawaited(refreshInputs());
    }
    if (state == AppLifecycleState.paused) {
      cancel();
      unawaited(channel.invokeMethod<void>('stopSpeech').catchError((_) {}));
    }
  }

  Future<void> start() async {
    final key = ++generation;
    setState(() {
      working = true;
      transcript = '';
      originalTranscript = '';
      activeInput = 'Checking microphone route';
      inputLevel = 0;
      optionsOpen = false;
      note = 'Allow microphone access if asked.';
    });
    notifyBusy();
    try {
      await channel.invokeMethod<bool>('start', {'inputId': inputId});
      if (!mounted || key != generation) {
        await nativeCancel();
        return;
      }
      setState(() {
        working = false;
        recording = true;
        note = 'Listening · maximum 20 seconds.';
      });
      notifyBusy();
      inputPoll?.cancel();
      inputPoll = Timer.periodic(
        const Duration(milliseconds: 250),
        (_) => unawaited(pollInput(key)),
      );
      unawaited(pollInput(key));
      limit = Timer(const Duration(seconds: 20), () {
        cancel();
        if (mounted) {
          setState(
            () => note = '20-second limit reached. Record a shorter request.',
          );
        }
      });
    } catch (e) {
      if (mounted && key == generation) {
        setState(() {
          working = false;
          note = '$e';
        });
        notifyBusy();
      }
    }
  }

  Future<void> stop() async {
    if (!recording) return;
    limit?.cancel();
    inputPoll?.cancel();
    final key = generation;
    setState(() {
      recording = false;
      working = true;
      note = 'Transcribing locally on the laptop…';
    });
    notifyBusy();
    try {
      final audio = await channel.invokeMethod<String>('stop');
      if (!mounted || key != generation) return;
      final value = await widget.client.request(
        'voice/transcribe',
        body: {'audio': audio, 'language': language},
        method: 'POST',
      ) as Json;
      if (mounted && key == generation) {
        final words = value['text'] as String;
        widget.onText(words);
        setState(() {
          transcript = words;
          originalTranscript =
              (value['corrections'] as List?)?.isNotEmpty == true
              ? value['original_text'] as String? ?? ''
              : '';
        });
        if (commandMode) {
          setState(() {
            submitting = true;
            note = 'Sending the home request…';
          });
          final outcome = await widget.onCommand?.call(words);
          if (mounted && key == generation) {
            final ack = shortVoiceAcknowledgment(outcome, language);
            setState(() => note = ack);
            if (brief) {
              await speak(ack);
            }
          }
        } else {
          setState(
            () => note =
                'Transcribed only. Edit the words or press Send when ready.',
          );
        }
      }
    } catch (e) {
      if (mounted && key == generation) setState(() => note = '$e');
    } finally {
      if (mounted && key == generation) {
        setState(() {
          working = false;
          submitting = false;
        });
        notifyBusy();
      }
    }
  }

  Future<void> speak(String acknowledgment) async {
    try {
      await channel.invokeMethod<bool>('speak', {'text': acknowledgment});
    } catch (e) {
      if (mounted) {
        setState(
          () => note =
              '$acknowledgment · Offline voice unavailable for this language.',
        );
      }
    }
  }

  @override
  void dispose() {
    generation++;
    limit?.cancel();
    inputPoll?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    unawaited(nativeCancel());
    unawaited(channel.invokeMethod<void>('stopSpeech').catchError((_) {}));
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(horizontal: 14),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (optionsOpen) ...[
          const Text('Microphone input'),
          Row(
            children: [
              Expanded(
                child: DropdownButton<String>(
                  key: const Key('voice-microphone'),
                  isExpanded: true,
                  value: inputId,
                  onChanged:
                      recording || working || loadingInputs || widget.disabled
                      ? null
                      : (v) {
                          if (v != null) unawaited(selectInput(v));
                        },
                  items: [
                    const DropdownMenuItem(
                      value: 'default',
                      child: Text(
                        'System default microphone',
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                    if (inputId != 'default' &&
                        !inputs.any((v) => v['id'] == inputId))
                      DropdownMenuItem(
                        value: inputId,
                        child: const Text(
                          'Saved microphone (unavailable)',
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ...inputs.map(
                      (v) => DropdownMenuItem<String>(
                        value: v['id'] as String,
                        child: Text(
                          v['label'] as String,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              IconButton(
                tooltip: 'Refresh microphones',
                onPressed:
                    recording || working || loadingInputs || widget.disabled
                    ? null
                    : refreshInputs,
                icon: const Icon(Icons.refresh),
              ),
            ],
          ),
          const Text(
            'Connect a wired / USB headset, then refresh. Android controls which inputs are available.',
            style: TextStyle(fontSize: 12),
          ),
          if (inputNote.isNotEmpty)
            Text(inputNote, style: Theme.of(context).textTheme.bodySmall),
          const SizedBox(height: 8),
        ],
        Wrap(
          spacing: 8,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            FilledButton.icon(
              onPressed: widget.disabled || working || loadingInputs
                  ? null
                  : () => recording ? stop() : start(),
              icon: Icon(recording ? Icons.stop : Icons.mic),
              label: Text(
                recording
                    ? (commandMode
                          ? 'Stop & send command'
                          : 'Stop & transcribe')
                    : 'Record request',
              ),
            ),
            if ((recording || working) && !submitting)
              TextButton(onPressed: cancel, child: const Text('Cancel')),
            IconButton(
              tooltip: 'Voice options',
              onPressed: recording || working
                  ? null
                  : () => setState(() => optionsOpen = !optionsOpen),
              icon: const Icon(Icons.tune),
            ),
            IconButton(
              tooltip: 'Stop sound',
              onPressed: () => channel.invokeMethod<void>('stopSpeech'),
              icon: const Icon(Icons.volume_off),
            ),
          ],
        ),
        if (recording) ...[
          const SizedBox(height: 8),
          Text(
            'Active input: $activeInput',
            style: Theme.of(context).textTheme.bodySmall,
          ),
          Semantics(
            label: 'Microphone input level',
            child: LinearProgressIndicator(value: inputLevel.clamp(0.0, 1.0)),
          ),
          Text(
            inputLevel < .04
                ? 'Quiet — speak closer to the microphone'
                : 'Microphone input detected',
            style: Theme.of(context).textTheme.bodySmall,
          ),
          const SizedBox(height: 8),
        ],
        if (optionsOpen)
          Wrap(
            spacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              DropdownButton<String>(
                value: language,
                onChanged: recording || working
                    ? null
                    : (v) => setState(() => language = v!),
                items: const [
                  DropdownMenuItem(
                    value: 'ar',
                    child: Text('Arabic / العربية'),
                  ),
                  DropdownMenuItem(value: 'en', child: Text('English')),
                  DropdownMenuItem(value: 'auto', child: Text('Auto language')),
                ],
              ),
              DropdownButton<bool>(
                value: commandMode,
                onChanged: recording || working
                    ? null
                    : (v) => setState(() => commandMode = v!),
                items: const [
                  DropdownMenuItem(value: true, child: Text('Run command')),
                  DropdownMenuItem(
                    value: false,
                    child: Text('Transcribe only'),
                  ),
                ],
              ),
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Checkbox(
                    value: brief,
                    onChanged: recording || working
                        ? null
                        : (v) => setState(() => brief = v!),
                  ),
                  const Flexible(child: Text('Brief spoken acknowledgment')),
                ],
              ),
            ],
          ),
        Text(
          '${language == 'ar'
              ? 'Arabic / العربية'
              : language == 'en'
              ? 'English'
              : 'Auto language'} · ${commandMode ? 'Run command' : 'Transcribe only'}',
          style: Theme.of(context).textTheme.bodySmall,
        ),
        if (transcript.isNotEmpty)
          Text(
            '${originalTranscript.isEmpty ? 'Recognized' : 'Corrected request'}: $transcript',
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            textDirection: RegExp(r'[\u0600-\u06ff]').hasMatch(transcript)
                ? TextDirection.rtl
                : TextDirection.ltr,
          ),
        if (originalTranscript.isNotEmpty)
          Text(
            'Heard: $originalTranscript',
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: Theme.of(context).textTheme.bodySmall,
          ),
        Text(
          note.isEmpty
              ? (commandMode
                    ? 'Stop recording to send one request. Unlock needs confirmation.'
                    : 'Transcription only. No command until Send.')
              : note,
          maxLines: 3,
          overflow: TextOverflow.ellipsis,
          style: Theme.of(context).textTheme.bodySmall,
        ),
      ],
    ),
  );
}
