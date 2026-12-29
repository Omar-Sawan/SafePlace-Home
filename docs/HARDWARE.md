# Hardware integration
The supplied hardware list is Raspberry Pi 3 Model B+, MQ-5, ADS1115, ADXL345, red LED, active buzzer, physical active-low test pushbutton, 2N2222 transistor and supporting components.

| Interface | Configuration from the requirements |
|---|---|
| I2C | /dev/i2c-1 |
| ADS1115 | 0x48, AIN0 |
| ADXL345 | 0x53 |
| SDA | BCM2, physical 3 |
| SCL | BCM3, physical 5 |
| LED | BCM17, physical 11 |
| Buzzer | BCM27, physical 13 |
| Test button | BCM22, physical 15, active-low pull-up |
| MQ-5 supply | 5 V |
| ADC/accelerometer supply | 3.3 V |
| MQ-5 analog divider | Two equal 10 kΩ resistors |

These values come from the prompt. The original safeplace.conf, schematics, calibration and hardware drivers were unavailable. This project does not alter wiring or read these pins directly.

Before attaching the bridge, inspect the original README, Makefile, configuration, main/core/hardware/header files, architecture/features/requirements/validation documents, systemd units, tests and real data. Run the original regression tests on Raspberry Pi OS. Confirm physical alarm operation with the network disconnected and analysis service stopped, according to the original test procedure.

The last reported hardware condition in the requirements was working acceleration, invalid ADC gas measurement and incomplete tilt calibration. The UI supports that combination with unavailable gas and tilt while keeping acceleration visible. Actual hardware validation remains pending.

MQ-5 voltage is a sensor response. Gas identification and concentration are unavailable without supported calibration. Strong shaking has an unconfirmed origin. Tilt monitoring reports movement relative to a saved reference. No startup operation in this project resets the reference.

Use the physical test button and labeled simulation scenarios for demonstrations. Gas-release testing near powered electronics is inappropriate.
