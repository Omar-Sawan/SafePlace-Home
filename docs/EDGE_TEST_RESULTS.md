# Connected upgrade verification

- Backend suite:84 tests passed, including original monitoring and13 edge/fan/motion tests.
- Dashboard TypeScript and production build passed; existing chunk size warning remains.
- Flutter analyze passed with no issues.
- Flutter local tests:9 passed;2 optional live tests skipped without their external test server.
- Android release2.2.1 (build6) compiled. Signature verified against the previous app certificate.
- Real separate HTTP/WebSocket processes: outgoing Pi demo connected, chat command acknowledged,
  timer persisted and executed while backend was stopped, then receipt/schedule reconciled after restart.
- Simulated IO only. GPIO wiring, Pi ARM driver installation, physical motion/speed, RFID hardware,
  and locked-phone notifications were not verified on physical equipment.
- Existing warnings: Starlette/httpx test client deprecation and Vite bundle size notice.

APK SHA256: 1fcd0ff4ea5c2496d98e3057c059ca040d67b47162b22f2b1bcb24e9120e761b

ON/OFF-only update: PWM/tach operation disabled; unrecognized replacement switches cannot be commissioned. Motion events and cooling/timers retained. 84 backend tests and nine Flutter tests passed. Hardware remains untested.
