# SafePlace Home 2.0 verification - 29-30 November 2026

- Backend: 56 pytest tests passed, including all 39 original regression tests.
  Coverage includes authentication, command/schedule idempotency, offline failures,
  unknown devices/actions, owner-only unlock confirmation, shared schedule editing,
  audit identity, restart/expiry behavior, English/Egyptian Arabic command paths,
  no fabricated execution from model prose, and separate Pi-service authentication.
- Flutter: analysis reports no issues; 9 local tests pass. They include the new
  390x844 assistant/device/schedule view test and preserved monitoring/alert tests.
  The two live-server integration files skip without their explicit test parameters.
- Actual Flutter/FastAPI/AI integration: explicitly passed against an isolated server.
  It paired, used the real local model, closed a simulated door, observed a completed
  short AC timer, checked one logical receipt and verified an offline-device failure.
- Actual HTTP restart test: passed with a fresh state directory. A pending schedule,
  paired token, completed AC state and exactly one simulated receipt survived restart.
- Native Android/JVM: 3 AlertPolicy tests passed with the updated Android source.
- Dashboard: TypeScript check and production Vite build passed. Desktop and 390px
  browser layouts were visually inspected. Browser actions verified a real chat
  receipt, explicit unlock confirmation and a completed three-second simulated timer.
- Real local AI: Qwen3 4B Q4_K_M, pinned digest in models.lock.json, Ollama 0.34.2,
  context 2048, one request at a time, max 20 GPU layers. English and Egyptian Arabic
  door/timer requests passed. A deterministic validation guard clarifies ambiguous
  devices instead of relying on the model to guess. Action receipts are generated
  from backend state, not model assertions.
- GPU memory: sampled peak TOTAL GPU usage was 3067 MiB, below the 4096 MiB budget,
  on an RTX 4060 with 8188 MiB available VRAM. This is a measured budget test on an
  8 GB card, not a physical test on a 4 GB card. Other applications affect total use.
- CPU-only: the real app's control request completed in 20.14 s with Ollama reporting
  size_vram=0. Cold starts and other workloads affect latency.
- Bundled portable CPU runtime: tested on isolated port 11437 using the freshly
  imported offline model store; a structured JSON model response passed in 7.68 s.
- Offline model export/import: the pinned model was exported, streamed SHA256 checks
  verified the manifest/blobs, and it was imported into a separate SafePlace store.
- Clean transferred Windows package: passed from a fresh extracted folder with spaces
  in its path. Its bundled Python started the backend, served the dashboard, paired
  a fresh client and verified simulated control, without a developer environment.
  The archive included the CPU AI runtime and excluded private data/local configuration.

APK: org.safeplace.safeplace, version 2.0.0 (3), minimum SDK24, target SDK36,
compile SDK37, arm64-v8a / armeabi-v7a / x86_64. Release compilation passed.
APK Signature Scheme v2 verified; certificate SHA256:
cae7342434f2d94c3402c1adf4d9cd197a86cd36177422ffdb82c69ea287f633
This matches the previous prototype APK and supports a compatible update.
APK SHA256: 1e8c08c06b13b98eb79392d3e28d023ae716df653c1c7939b2ee435d0a2b0b97
ZIP integrity and the personal Windows-user-path scan passed.

No Android phone is connected through adb. Physical installation, locked-phone
sound/vibration and manufacturer battery restrictions require a real device test.
No real door, lock, AC or light actuator was available or operated. The Pi
command service/adapter is a simulated foundation, not commissioned hardware.
Original embedded C++ source/log mapping, Pi power repair and physical gas/tilt
validation remain outside the verified software demonstration.

No cloud/email service, trained sensor anomaly model or voice interface is claimed.
Existing sensor forecasting is still a separate statistical baseline.
Known nonblocking warnings: existing Starlette/httpx test-client deprecation,
existing Android plugin deprecations, and Vite's JavaScript chunk-size warning.
