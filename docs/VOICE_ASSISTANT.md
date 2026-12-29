Prototype command update: one Fan and one Door. Use Open the fan, Close the fan, Open the door or Close the door. Room names are no longer required. Legacy internal IDs are preserved for existing hardware bindings.

# Microphone and spelling update — speech-v2

## Activation on this host
The microphone controls and speech-v2 backend are now active on the local and ngrok
endpoints. The server was restarted with its pairing code preserved. Existing
Android clients receive the new recognition and spelling interpretation through the
same server API. Refresh web clients with Ctrl+F5. Actual phone acoustics still need
a user check. Activation verification: development/voice-update-activation.json.

## Using it on the dashboard
1. Refresh the local or HTTPS online dashboard (Ctrl+F5).
2. In Home Assistant, press **Enable / refresh inputs**. Allow microphone access.
   This only obtains the microphone list; it does not send audio or run a command.
3. Choose **Microphone input**, such as a USB headset or the built-in microphone.
   The selection is remembered only in that browser/origin. Use System default if
   a saved input is disconnected. Some mobile browsers expose only the default input.
4. Press Record request and check the live input-level meter. Speak one complete
   short sentence, closer to the mic if quiet and farther away if distorted.
5. Stop recording. Run command still sends automatically. Transcribe only still
   waits for Send. The text panel shows the heard phrase and any spelling repairs.

## Recognition and corrections
- Browser capture requests echo cancellation, noise suppression and automatic gain
  where supported. An 80 Hz high-pass and 7.2 kHz low-pass filter reduce rumble and
  high-frequency noise before resampling to mono 16 kHz PCM16.
- Level adjustment is capped at 3x. Silence, very short or severely clipped recordings
  are rejected. No leading words are trimmed: negation must not be lost.
- The existing local multilingual Whisper small-q5_1 model now uses beam size 5,
  deterministic initial temperature and a small English/Arabic home vocabulary.
  This may use more CPU time. The model and GPU budget have not changed.
- Clearly low token-probability results are rejected with a repeat-recording message.
  This is a heuristic, not a calibrated measure of transcript accuracy.
- Typed and spoken requests share a bounded table of common English/Arabic spelling
  repairs, for example `clsoe` -> `close`, `minues` -> `minutes`, and المروحه -> المروحة.
  Local Qwen is also instructed to interpret clear spelling/transcription errors and
  request clarification when meaning is uncertain. There is no guarantee of recovering
  the words that were actually spoken, especially if a wrong word sounds plausible.
- Short ambiguous words such as `of` are not converted to `off`. Negation, numbers,
  room identity and opposing actions are not fuzzy-corrected. `Turn of the fan`
  asks whether ON or OFF was intended. Unknown rooms and unlock confirmation remain
  subject to the existing validation. Corrections are displayed in typed chat and
  retained with the original request under the existing chat retention policy.
- The updated host interpretation/recognition is shared by existing Android clients.
  The new microphone input selector and meter are web controls; no new APK is required
  for the backend changes. Native Android microphone routing UI is unchanged.

## Validation and limits
91 backend tests and 18 frontend tests passed. Browser checks used an isolated fake
USB/built-in input and synthetic audio to verify device selection, persisted choice,
recording meter, automatic submission and correction display. The existing English
speech WAV was recognized by the real local Whisper binary. Real microphone acoustics,
Egyptian dialect/noise accuracy and physical hardware execution need user testing.
All preview actions used mocks or temporary simulated databases, not live Pi controls.

Implementation references: [browser device enumeration](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/enumerateDevices),
[browser capture constraints](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia),
[whisper.cpp CLI](https://github.com/ggml-org/whisper.cpp/tree/master/examples/cli).

---

# SafePlace Voice Assistant — 2.3

## Short home commands (2.3.1)
1. Keep the host running. Refresh the dashboard, or install Android 2.3.1 (build 8).
2. Open Home Assistant. Arabic is selected by default. English and Auto remain available.
3. Tap Record request, allow microphone access and say one short home request.
4. Tap Stop and send command. The recognized request is sent automatically through
   the existing validated chat API. The transcript stays visible. Check the receipt.
5. Unlocking still requires the separate confirmation button. Nothing bypasses device
   mode, online/commissioning, allowed-action or request-ID checks.
6. For dictation without an action, choose Transcribe only before recording. Then the
   text box fills and no request is sent until Send. On Android open Voice options
   (the sliders icon) to change the mode or language.
7. Voice output is OFF by default. Enable Brief spoken acknowledgment only if desired.
   It reads a fixed short receipt-based acknowledgment, never the full chatbot reply.
   No spoken conversation, wake-word listener or continuous recording is added.

The 20-second recording limit now cancels the capture rather than submitting a
potentially cut-off command. Cancel during capture/transcription prevents submission.
Once a request is submitted, leaving the page or pressing Stop sound does not undo it.
For a saved timer, use Schedules to request cancellation as supported by the existing Pi.

Examples: “Open the fan”, “Close the door”,
“Turn off the fan after fifteen minutes”, “What is the temperature?”,
“شغل المروحة”, “اقفل الباب”. AC is an alias for this project's ON/OFF fan.
The fan has no speed control or rotation feedback. Existing device validation,
mode labels, Pi acknowledgments, timers and unlock confirmation still apply.
Only devices/requests supported by the existing assistant can be controlled.

## Web microphone requirement
Laptop: http://localhost:8010 works. A phone/remote browser needs **HTTPS**,
for example your existing ngrok dashboard link. Plain http://192.168.x.x:8010
can display the dashboard but browsers normally block its microphone.
Android native microphone capture can use the same reachable LAN server address.
Grant permissions only when recording. On iPhone use Safari/Chrome HTTPS;
there is no separate iOS app.

## How it works
Microphone → short WAV → authenticated SafePlace backend → whisper.cpp CPU
transcription → editable message → existing local Qwen/command validation →
registered device → Raspberry Pi queue → acknowledgment.
The transcription endpoint itself never controls a device. In Run command mode the
client sends its transcript to the normal chat API automatically after Stop. In
Transcribe only mode the client waits for Send. There is no always-on microphone
or background recording.
English and Arabic are supported by the multilingual model; dialect/noise accuracy
varies. Arabic is selected by default; change the language if needed.

## Local processing and privacy
Speech recognition runs on the hosting laptop, using the free MIT-licensed
whisper.cpp runtime and multilingual small-q5_1 model (~190 MB). It uses CPU,
not the chatbot's GPU budget. On this laptop an English synthetic test phrase
was correctly recognized in about three seconds; this is not a speed guarantee.
Recordings stay in client memory while recording, travel to your server and use
short-lived temporary WAV/JSON files during inference. Temporary files are deleted
after success/failure; recordings are not added to SQLite or event logs. An abrupt
OS/power failure can leave OS temporary files. Only messages actually sent through
the normal chat are saved under its existing retention policy.
For ngrok use, traffic passes through ngrok HTTPS infrastructure. This is remote
transport; recognition itself stays on the laptop. Protect pairing/Pi credentials.
Cancel stops capture and ignores late results; an already-started server inference
may finish before its temporary files are removed. The transcription endpoint never sends a device command itself.
Optional brief acknowledgments use installed offline browser/Android voices. No cloud speech API
or paid account is required. Missing offline voices leave the text available.

## Installation and portability
**Complete-With-AI.zip** includes speech runtime/model, chatbot model bundle,
backend, dashboard, Android installer and Pi package for a new Windows x64 laptop.
**Home-Windows-x64.zip** includes speech runtime/model but the Qwen chatbot weights
remain in the separate Home-Model.zip. The **Source.zip** is editable code and
excludes binary runtimes/models. For a source-only Windows installation run:

    python scripts/setup_voice.py

This optional setup downloads official runtime/model files, verifies the pinned
model SHA256 and needs internet once. No speech model download occurs during use.
Source-only Linux hosts must compile whisper.cpp and place its CLI at
voice-runtime/bin/whisper-cli, with the same model at voice-runtime/ggml-small-q5_1.bin.
The small Pi ZIP does not need these models: the Pi receives validated commands,
not microphone audio. Keep existing wiring/commissioning instructions.
If the Windows speech CLI cannot start on a fresh PC, install Microsoft's Visual
C++ 2015–2022 x64 Redistributable from https://aka.ms/vs/17/release/vc_redist.x64.exe.
Use a writable local extraction folder. Do not run from inside the ZIP.

## Troubleshooting
- Permission denied: allow microphone access for SafePlace/browser in settings.
- Silent/too quiet: move closer, check the microphone, record another short phrase.
- Busy: one transcription runs at a time; retry when the current one finishes.
- Timeout: shorten the request; CPU speed varies between laptops.
- Recognition mistake: edit it before Send. Speak one action at a time.
- Fan/servo does not move: check real device mode, Pi connection, commissioning
  and power. A transcript or simulated receipt does not prove physical movement.
- Never tested here: actual phone microphones, Egyptian dialect recognition,
  installed Android TTS voices or physical hardware. These require your team.

Sources: https://github.com/ggml-org/whisper.cpp and
https://huggingface.co/ggerganov/whisper.cpp . Licenses and pinned model manifest
are included in voice-runtime/ in the Windows/Complete packages.
