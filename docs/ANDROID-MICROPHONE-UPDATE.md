Prototype command update: one Fan and one Door. Use Open the fan, Close the fan, Open the door or Close the door. Room names are no longer required. Legacy internal IDs are preserved for existing hardware bindings.

# SafePlace Android 2.3.3 (build 10)

## Install and use
1. Install SafePlace-Android-2.3.3-Prototype.apk on your Android phone. If Android asks,
   allow this APK installation from the app you used to open it. Install over the old
   SafePlace app; the package name and signing certificate remain the same.
2. Open Home Assistant and tap Voice options (the sliders icon).
3. Under Microphone input choose System default, Phone microphone, or a connected
   wired/USB headset microphone. Tap Refresh microphones after plugging in a device.
4. Tap Record request, allow microphone access, and check Active input and the level
   meter. Say one short Arabic or English command and stop to send it automatically.
   Transcribe only is still available. Unlock still requires confirmation.

The preference is stored only on the phone. If an input is disconnected or its Android
ID changes, select an available input again. Explicit input selection is checked against
Android's reported recording route. An unverified or changed route stops capture and
no audio/command is submitted. System default lets Android choose the input.
Bluetooth microphones appear only when Android exposes them as inputs; some phones
cannot route speech-recognition capture to them. Try System default or a wired/USB mic
if Android rejects the selected route. No Bluetooth pairing, global volume changes or
background microphone listening are added. Recording stays foreground-only, in memory,
with the existing 20-second limit.

Speech recognition and typo interpretation use the updated host server, so keep its PC
awake. Keep the existing ngrok server address in the app:
https://YOUR-SAFEPLACE-DOMAIN
Friends can install this same APK and pair their own phones with your host.

## Build and verification
The release uses the existing package org.safeplace.safeplace and the existing local
university demonstration signing certificate. The APK has a higher version code (10)
than 2.3.2 (9). No dashboard/server/Pi restart is required for this Android-only change.
Flutter analysis, widget tests and the signed APK are checked before publication.
Tests use a mocked Android method channel for input selection, persistence, refresh,
missing inputs, route loss, cancellation and existing Arabic automatic submission.
Real microphone acoustics and headset compatibility require tests on the team's phones.

Android routing reference:
https://developer.android.com/reference/android/media/AudioRouting
