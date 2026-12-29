# SafePlace remote access with a separate account

## Current status
The original ngrok account/domain is reserved ONLY for Bank AI, pointing to its original
local server on port8502. Shared-account switching has been retired and disabled in code.
The former shared desktop shortcuts were archived. Use the original Start Bank AI Online
shortcut for Bank AI, and the new SafePlace Local shortcut for local SafePlace access.
SafePlace remains at http://localhost:8010. No SafePlace public endpoint is active.

## Later setup for SafePlace
Use a SECOND ngrok account with its own public domain. Do not reuse Bank AI's domain.
When ready, run SETUP-NGROK.bat and enter the second account authtoken in its hidden local
prompt, then that account's public domain. This creates only SafePlace's private config
under data/ngrok-safeplace.yml. The token is not sent in chat or included in downloads.
START-NGROK.bat then runs a separate agent on localhost:4048 forwarding only port8010.
STOP-NGROK.bat stops only that verified SafePlace-owned agent/endpoint. It never changes
the Bank AI agent/account. Domain collision checks reject a domain used by another local
project. No second-account setup window has been opened during this restoration.

## Restoration checks
- Original ngrok endpoint name/domain/local port8502 verified.
- Public Bank AI HTML verified. SafePlace local health remains available.
- Thirteen launcher tests passed, including refusing shared-account operations.
- No Bank AI application files, credentials or original desktop shortcuts were modified.

## On your friend's PC (same local network as their Pi)
The friend package contains the Pi software and optional Android APK. Extract it. Follow
FRIEND-SETUP.md to install the sensor bridge on the Pi and configure the existing log path.
To reach it from the friend's PC, edit the Pi's generated config.json:

```json
"bind": "0.0.0.0"
```

Restart `python3 run.py bridge` on the Pi. Its bearer token remains required. Check the Pi's
LAN IP using `hostname -I` on the Pi. The friend's PC must be able to reach Pi_IP:8081;
guest-Wi-Fi isolation can prevent this. Use the Pi's correct LAN address, not Omar's IP.

On the friend's PC install the official ngrok agent for its OS. Sign in/configure their OWN
ngrok account with its OWN domain, separate from Omar's SafePlace account. Configure the
agent locally with `ngrok config add-authtoken THEIR_TOKEN`, then run:

```text
ngrok http http://PI_LAN_IP:8081
```

Replace PI_LAN_IP with the actual address. Send Omar the displayed Pi HTTPS URL and the
Pi's generated pi_token privately. The ngrok account authtoken is never shared. The Pi
itself needs no ngrok agent in this arrangement. Keep the Pi bridge, friend's PC tunnel,
Omar's dashboard, Omar's AI and Omar's tunnel running during the demonstration.

Alternatively run ngrok ON THE PI using `ngrok http http://127.0.0.1:8081`, leaving bind at
127.0.0.1. Choose one arrangement, not both. No tunnel is needed on the viewing phone.

## Connect actual sensor data in Omar's dashboard
In Settings enter the friend's Pi HTTPS BASE URL and bridge token, set timeout to about
10seconds, polling to about3seconds and stale limit to about30seconds initially. Test the
connection, choose Hardware mode and save after schema/readiness checks. Verify current
timestamps and source=hardware. Two distinct HTTPS URLs are involved:

```text
Friend browser/phone -> Omar dashboard HTTPS URL -> Omar PC :8010
Omar backend -> Friend Pi HTTPS URL + bridge token -> Friend PC -> Pi :8081
```

Opening the dashboard alone shows the existing simulation until hardware mode is configured.
The command service on port8082 is not exposed and physical home controls are not commissioned.
The bridge does not replace the original sensor program. Without its compatible logs there
are no hardware readings. The AI remains on Omar's PC; ngrok relays network traffic.

## Remaining checks
The second-account tunnel is not configured yet. Public SafePlace access and the friend's
Pi connection must be tested after their addresses are available. The original sensor
writer must supply compatible logs; physical home actuators remain simulated. Account
bandwidth/request limits apply. Keep private config and databases out of shared packages.

Official reference: https://ngrok.com/docs/gateway/agent/api
