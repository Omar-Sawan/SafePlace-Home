# Automatic ON OFF fan and motion

Release2.2.1 uses a simple fan with ON/OFF control only. PWM speed control and RPM
feedback are disabled. The system reports the commanded output, not measured rotation.
You do not need the earlier4-pin fan or D4184 specifically for the software logic.

## What continues to work
- Chatbot/manual ON and OFF commands, including old AC aliases.
- Automatic ON above28C and OFF below26C, with configured hold time and anti-chatter interval.
- Persistent Pi timers, temporary manual override and return to approved automatic control.
- HC-SR501 motion sensing, warm-up, armed alerts, optional motion requirement for cooling,
  and optional fan-off after a no-motion timeout. No-motion is not proof of an empty room.
- Web and Android controls, event history and existing notifications.

## Replacement switching module
The module you bought has not been identified. Its name/photo, input voltage, signal
polarity, electrical isolation and fan load rating must be checked before wiring.
The fan needs its own correctly rated power supply. Do not connect the fan motor load
to Pi GPIO. For a relay use normally-open contacts when the required default is OFF.
Confirm that a loss of Pi power also leaves the intended default output OFF.

Use raspberry-pi/edge-config.example.json. fan.control_mode is on_off. Configure the
actual BCM CONTROL pin; switch_type must be relay,mosfet or transistor only after the
actual circuit is identified. Set active_high=true or false to match the verified module.
Only after power, voltage compatibility and polarity checks set electrical_verified=true,
enabled=true and commissioned=true. Defaults remain disabled/unconfigured with a null pin.
This supports suitable relay or electronic switches; it cannot make an unknown module
Pi-compatible. A5V input-only module may require a suitable interface stage.

## No speed or rotation feedback
ON/OFF is the only fan action. There is no speed slider or PWM waveform. Tach/RPM input
is rejected if enabled; old four-wire configurations must be replaced with the new example.
The dashboard/phone hide RPM/spinning fields. Acknowledged means the switching output was
commanded. Without separate feedback it cannot prove that the fan is physically spinning.

## Install and test
Use the updated laptop/Pi ZIP and Android APK. Existing SafePlace Online opens this same
project. Back up any custom pi-config.json and merge the new fan block; do not overwrite
private tokens. Run explicit simulation first, then verify real switching on the assembled
low-voltage prototype. Physical hardware remains untested on the development laptop.
