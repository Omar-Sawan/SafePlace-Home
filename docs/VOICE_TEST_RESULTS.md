# Voice command update — 2.3.1 (Android build 8)

- Arabic and Run command are the default client settings. Microphone capture still
  starts only after the user presses Record.
- Stop sends one transcript through the existing chat path. Transcribe only remains
  available. Optional spoken acknowledgments default OFF and never read model prose.
- 10 dashboard model tests passed (6 Extras checks and 4 short-acknowledgment checks).
- Flutter analysis passed. 17 Flutter tests passed; 2 optional live-server tests skipped.
  Cases cover auto-send after Stop, dictation-only mode, late transcription cancellation,
  20-second capture cancellation, silent default, brief speech and unlock confirmation.
- Existing typed Arabic shortcuts for fan ON, door close and delayed fan OFF were
  verified without operating any device. The pretrained multilingual Whisper model is
  unchanged; real Arabic microphone/noise accuracy was not measured in this update.
- Live web controls show Arabic, Run command and an unchecked acknowledgment option.
  Backend/Pi execution logic and server process were not restarted or modified.
- Actual Android microphone capture, installed offline Arabic TTS and physical outputs
  still require team testing. The baseline backend evidence below is historical.

# Voice release validation — 2.3.0 (Android build 7)

- Official multilingual ggml-small-q5_1.bin SHA256 verified against model repository metadata.
- Whisper CLI CPU test with original English sentence synthesized locally through Windows SAPI: “Turn on the living room fan.” Exact transcript returned.
- Authenticated API test: WAV → transcription → explicit chat send → simulated living-ac ON receipt. No command was created by transcription alone. About 2.84 seconds for this short local test; not a general latency benchmark.
- 90 backend tests passed. Tests cover pairing requirements, invalid WAV/base64/body/language, 20-second limit, silence, missing model, serialization, CPU CLI arguments, timeout process termination and temporary-file cleanup.
- 12 Flutter tests passed (2 live-service tests skipped), and analysis reported no issues. Voice tests cover no automatic mic access, reviewable transcript, no implicit command send, permission denial and late-result cancellation. Existing app tests remain.
- Web TypeScript/Vite production build passed. Voice controls visible on refreshed local dashboard.
- Android release APK compiled and signature matches the prior APK. Microphone is an optional hardware feature and permission is requested only after Record.
- No phone/physical Raspberry Pi is attached here. Actual microphones, Android TTS, Safari microphone capture, Egyptian Arabic/noisy speech and fan/servo behavior require team testing.
- ZIPs exclude credentials, private state, SDKs/build caches and development test recordings. The Windows/Complete ZIPs include CPU speech binaries/model/licenses; Source/Pi ZIPs do not.
