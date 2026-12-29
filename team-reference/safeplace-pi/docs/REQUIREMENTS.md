# Course requirements and remaining submission work

Prepared for the requested Raspberry Pi milestone. The user named Sunday as
submission day; from the current Monday 23 November 2026, that is Sunday
29 November 2026, subject to the instructor's exact deadline/time.

## Sources reviewed

The uploaded `Lab Project Details-20261123.zip` contains:

- `1_IOT Lab Project Description.pdf`
- `2.1_IOT Lab Project Suggestions.pdf`
- `2.2_Automotive Ideas.pdf`
- `3_Lab and final projects discussion and presentation.pdf`
- `4_Lab Project common notes to be considered.pdf`

Also reviewed the provided Lectures 2, 3, 4_updated, 5 and 7 and the
industrialization slides. Original course slides are not redistributed in this
software package. They are reference material, not the implementation.

## Traceability

| Requirement | Status in this Pi milestone |
| --- | --- |
| Working hardware | Drivers implemented; physical circuit, timing and calibration still need testing on the user's Pi |
| IPC using message queues/sockets | Implemented System V message queue between two separate C++ processes |
| Smartphone interface | Pending; explicitly excluded from this milestone |
| Cloud platform interface | Pending; required by the brief even with a local dashboard |
| Local dashboard | Pending at user's request; files/schema prepared |
| C++ implementation bonus | Application implementation is C++17; no Python application dependency |
| SOME/IP bonus | Not implemented; current queue is not SOME/IP |
| AI bonus | Not claimed; current projections are least-squares/persistence baselines |
| Commented source | Included |
| Boot startup | Systemd files included; must be installed and verified on the Pi |
| Report and PowerPoint | Pending; architecture and decisions are documented to support them |
| Demo video | Pending; brief specifies at most one minute |

The course brief labels the project Level 3 and explicitly requires IPC, phone
and cloud interfaces. Lecture 4's Level 3 illustration additionally shows
independent interaction with another IoT device. This two-process Pi design
demonstrates IPC, not a second physical IoT node. Confirm the instructor's
expected peer-device demonstration before claiming complete Level 3 compliance.

The common notes particularly emphasize architecture, product value, packaging
and boot startup (the strict no-terminal startup instruction is stated for the
final project). The discussion rules specify a ten-minute group presentation
and that anyone may be selected; each member should understand the system.

## Suggested order before Sunday

1. Build and demonstrate simulation + IPC from this package.
2. Verify I²C, output button test, sensor readings and conditioning.
3. Calibrate and run repeatable tilt/shaking model tests; record actual results.
4. Agree on the API boundary, then implement local dashboard and mobile app.
5. Add and test the required cloud connection, including offline behavior.
6. Install startup services, package the hardware and rehearse reboot/demo.
7. Prepare the report, presentation and one-minute video from measured results.

These are milestones, not a claim that the future work is already complete.
