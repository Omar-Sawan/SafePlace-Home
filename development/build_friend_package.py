"""Build a Pi/friend handoff without laptop state, model weights or credentials."""
from pathlib import Path
import hashlib
import json
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'SafePlace-Home-Downloads'
STAGE = OUT / 'SafePlace-Friend-Package'
PI = STAGE / 'pi'
if STAGE.exists():
    raise SystemExit('Package folder already exists; review it before rebuilding.')


def write(name, value):
    p = STAGE / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(value.strip() + '\n', encoding='utf-8', newline='\n')


def copy(source, target):
    p = STAGE / target
    p.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / source, p)


for name in ['bridge.py', 'home_commands.py']:
    copy('raspberry-pi/network-service/' + name, 'pi/raspberry-pi/network-service/' + name)
for name in ['__init__.py', 'storage.py', 'home_store.py', 'home_routes.py', 'assistant.py']:
    copy('backend/app/' + name, 'pi/backend/app/' + name)
write('pi/backend/__init__.py', '')
for name in ['HARDWARE.md', 'API.md']:
    copy('docs/' + name, 'docs/' + name)
copy('mobile/apk/SafePlace-Home-Android.apk', 'android/SafePlace-Home-Android.apk')
write('pi/requirements-commands.txt', '''
# Optional simulated command service only. The sensor bridge uses Python stdlib.
fastapi==0.165.0
uvicorn==0.54.0
httpx==0.28.1
pydantic==2.14.4
''')
write('pi/config.example.json', '''
{
  "data_dir": "/home/YOUR_PI_USER/EXISTING_SENSOR_PROJECT/data/hardware",
  "bind": "127.0.0.1",
  "bridge_port": 8081,
  "pi_token": "GENERATED_BY_CONFIGURE_PY",
  "command_token": "SEPARATE_SECRET_GENERATED_BY_CONFIGURE_PY"
}
''')
write('pi/configure.py', r'''
"""Create private per-Pi configuration; never replaces an existing configuration."""
import argparse, json, os, secrets
from pathlib import Path

root = Path(__file__).resolve().parent
p = argparse.ArgumentParser()
p.add_argument('--data', required=True, help='Existing directory containing telemetry-*.csv')
args = p.parse_args()
data = Path(args.data).expanduser().resolve()
if not data.is_dir():
    p.error('Data directory must already exist. Do not guess the sensor log path.')
target = root / 'config.json'
config = dict(data_dir=str(data), bind='127.0.0.1', bridge_port=8081,
              pi_token=secrets.token_urlsafe(32), command_token=secrets.token_urlsafe(32))
try:
    with os.fdopen(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as f:
        json.dump(config, f, indent=2)
        f.write('\n')
except FileExistsError:
    raise SystemExit('config.json already exists; preserved. Edit it manually if needed.')
print('Created private config.json. Share ONLY pi_token with the dashboard owner privately.')
print('This does not install or start the physical sensor software.')
''')
write('pi/run.py', r'''
"""Run the read-only bridge or optional simulated command foundation."""
import argparse, json, os, subprocess, sys
from pathlib import Path
root = Path(__file__).resolve().parent
p = argparse.ArgumentParser()
p.add_argument('service', choices=['bridge', 'commands'])
args = p.parse_args()
try:
    config = json.loads((root / 'config.json').read_text())
except (OSError, ValueError):
    p.error('First run: python3 configure.py --data /REAL/EXISTING/LOG/DIRECTORY')
env = os.environ.copy()
if args.service == 'bridge':
    token = config.get('pi_token', '')
    data = Path(config['data_dir'])
    if not data.is_dir(): p.error('Configured log directory does not exist.')
    command = [sys.executable, str(root/'raspberry-pi/network-service/bridge.py'),
               '--data', str(data), '--bind', config.get('bind', '127.0.0.1'),
               '--port', str(config.get('bridge_port', 8081))]
    env['SAFEPLACE_PI_TOKEN'] = token
else:
    token = config.get('command_token', '')
    env['SAFEPLACE_COMMAND_TOKEN'] = token
    env['SAFEPLACE_COMMAND_BIND'] = config.get('bind', '127.0.0.1')
    command = [sys.executable, str(root/'raspberry-pi/network-service/home_commands.py')]
if len(token) < 24 or 'GENERATED' in token: p.error('A generated secret of at least 24 characters is required.')
try:
    raise SystemExit(subprocess.call(command, env=env, cwd=root))
except KeyboardInterrupt:
    raise SystemExit(130)
''')
write('pi/setup.sh', r'''
#!/usr/bin/env bash
# Run as the normal Pi user. The bridge needs no downloaded Python libraries.
set -euo pipefail
cd -- "$(dirname -- "$0")"
command -v python3 >/dev/null || { echo 'Install python3 using Raspberry Pi OS packages.'; exit 1; }
python3 -c 'import sys; assert sys.version_info >= (3,10), "Python 3.10+ required"'
python3 -m compileall -q raspberry-pi/network-service backend configure.py run.py check_connection.py
echo 'Bridge files checked. No physical sensor services were changed.'
if [[ "${1:-}" == '--commands' ]]; then
  python3 -m venv .venv || { echo 'Install python3-venv, then retry.'; exit 1; }
  .venv/bin/python -m pip install -r requirements-commands.txt
  echo 'Optional SIMULATED command dependencies installed in .venv.'
fi
echo 'Next: python3 configure.py --data /REAL/EXISTING/LOG/DIRECTORY'
''')
write('pi/check_connection.py', r'''
"""Check the local bridge or its HTTPS tunnel; does not expose the bearer token."""
import argparse, getpass, json
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen
p = argparse.ArgumentParser()
p.add_argument('--url', default='http://127.0.0.1:8081')
p.add_argument('--prompt-token', action='store_true', help='Use when checking from another PC')
args = p.parse_args()
u = urlparse(args.url)
if u.scheme not in ('http', 'https') or not u.hostname or u.username or u.password:
    p.error('Use an HTTP/HTTPS base URL without credentials.')
if u.scheme != 'https' and u.hostname not in ('localhost','127.0.0.1','::1'):
    p.error('Use HTTPS for a remote internet connection.')
if args.prompt_token:
    token = getpass.getpass('Pi bridge token: ')
else:
    try: token = json.loads((Path(__file__).parent/'config.json').read_text())['pi_token']
    except (OSError, ValueError, KeyError): p.error('Configure first, or use --prompt-token.')
request = Request(args.url.rstrip('/')+'/api/snapshot', headers={
    'Authorization':'Bearer '+token, 'ngrok-skip-browser-warning':'1'})
try:
    with urlopen(request, timeout=20) as response: data = json.load(response)
except Exception as exc:
    raise SystemExit('Connection check failed: '+str(exc))
if not isinstance(data, dict) or 'diagnostics' not in data:
    raise SystemExit('Unexpected response: this is not the SafePlace Pi snapshot endpoint.')
print('Authenticated bridge connection: OK')
telemetry = data.get('telemetry')
if telemetry:
    print('Source:',telemetry.get('source'),'Timestamp:',telemetry.get('timestamp'))
    print('Schema/hardware validation and freshness still need checking in the dashboard.')
else:
    print('NO TELEMETRY. Connection works, but sensor data is missing/unreadable.')
print('File diagnostics:',json.dumps(data['diagnostics']))
''')
write('pi/verify_package.py', r'''
"""Software smoke checks with temporary synthetic data; never touches hardware."""
import importlib.util, json, secrets, socket, subprocess, sys, tempfile, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
def load(name, file):
    spec = importlib.util.spec_from_file_location(name, file)
    module = importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module
with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    (data/'telemetry-demo.csv').write_text('device_id,source,seq,timestamp,gas_adc_v\nsmoke-test,simulation,1,2026-01-01T00:00:00Z,0.42\n')
    (data/'latest_analysis.json').write_text('{}')
    bridge = load('bridge', ROOT/'raspberry-pi/network-service/bridge.py')
    snapshot = bridge.Files(data).snapshot()
    assert snapshot['telemetry']['source'] == 'simulation'
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    import os
    token=secrets.token_urlsafe(32);env=os.environ.copy();env['SAFEPLACE_PI_TOKEN']=token
    process=subprocess.Popen([sys.executable,str(ROOT/'raspberry-pi/network-service/bridge.py'),
        '--bind','127.0.0.1','--port',str(port),'--data',str(data)],env=env,
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        url=f'http://127.0.0.1:{port}/api/snapshot'
        for attempt in range(50):
            try:
                urlopen(url,timeout=1)
                raise AssertionError('Unauthenticated request was accepted')
            except HTTPError as exc:
                assert exc.code==401;break
            except URLError:time.sleep(.1)
        else:raise AssertionError('Bridge did not start')
        with urlopen(Request(url,headers={'Authorization':'Bearer '+token}),timeout=3) as r:
            assert json.load(r)['telemetry']['gas_adc_v']==0.42
        print('PASS: bridge CSV parsing, HTTP authentication and snapshot')
    finally:process.terminate();process.wait(timeout=10)
    if '--commands' in sys.argv:
        from fastapi.testclient import TestClient
        service=load('commands',ROOT/'raspberry-pi/network-service/home_commands.py')
        client=TestClient(service.create_command_app(data,token=token))
        assert client.get('/devices').status_code==401
        client.headers['Authorization']='Bearer '+token
        assert len(client.get('/devices').json())==5
        body={'request_id':'friend-smoke-command','device_id':'bedroom-light','action':'on',
              'expires_at':(datetime.now(timezone.utc)+timedelta(seconds=30)).isoformat()}
        receipt=client.post('/commands',json=body)
        assert receipt.status_code==200,receipt.text
        assert receipt.json()['status']=='state_verified'
        assert client.post('/commands',json=body).json()==receipt.json()
        print('PASS: optional simulated command authentication, execution and deduplication')
print('No physical sensor, actuator, ngrok tunnel or phone was tested.')
''')
write('START-HERE.txt', '''
SAFEPLACE HOME - FRIEND HANDOFF

This ZIP is for the Raspberry Pi owner. No Windows dashboard or AI model is needed here.
1. Read FRIEND-SETUP.md.
2. Copy the complete pi folder to the Raspberry Pi (not only bridge.py).
3. The existing hardware sensor program must already create compatible log files.
4. Run the bridge, then follow NGROK-CONNECTION.md when the owner is ready.
5. Open the owner's DASHBOARD URL in your browser and enter their pairing code.
6. Optional: install android/SafePlace-Home-Android.apk on Android 7+.

The dashboard URL and the Raspberry Pi bridge URL are TWO DIFFERENT URLs.
No passwords, pairing codes, ngrok account tokens or private databases are included.
Do not send your generated config.json back inside a public ZIP.

Included services do NOT directly read GPIO/I2C or operate physical home appliances.
Original embedded sensor code was not supplied; this package cannot replace it.
The separate commands service is SIMULATION ONLY and is not linked to the dashboard's
active home-device registry. Remote physical actuation needs further commissioning.
''')
write('FRIEND-SETUP.md', '''
# Raspberry Pi handoff

## What runs where
Omar's Windows PC runs the dashboard, database, AI and schedules. This Pi reads existing
sensor output files through a read-only bridge. Your browser needs only Omar's dashboard
URL and pairing code. The Android APK is optional. No model is downloaded onto the Pi.

## 1. Prerequisites
- Raspberry Pi OS with Python 3.10+ (Bookworm or newer recommended), network and working power.
- Existing MQ-5/ADS1115/ADXL345 hardware program and compatible sensor log files.
- The original embedded sensor program, wiring and calibration remain your responsibility;
  they were not available in this project. See docs/HARDWARE.md and docs/API.md.
- Internet is needed for ngrok and optional command dependency installation.

Extract the ZIP, copy the ENTIRE `pi` directory to your Pi, for example to
`/home/YOUR_USER/SafePlace-Pi`. You can use a USB drive, SFTP or your normal transfer method.
In a Pi terminal, replacing YOUR_USER and the log directory with real paths:

```bash
cd "/home/YOUR_USER/SafePlace-Pi"
bash setup.sh
python3 configure.py --data "/REAL/EXISTING/SENSOR/LOG/DIRECTORY"
python3 verify_package.py
python3 run.py bridge
```

The bridge runs in the foreground; leave this terminal open. Ctrl+C stops it. It listens
on loopback 127.0.0.1:8081 for use by ngrok ON THIS PI. It does not change existing sensor
services, logs, calibration or physical alarms. No sudo is needed to run the bridge.
If your Pi has older Python, upgrade its OS/Python first. Do not replace system Python.

## 2. Verify in a second Pi terminal
```bash
cd "/home/YOUR_USER/SafePlace-Pi"
python3 check_connection.py
```
An authenticated connection can work even when telemetry is missing. Missing data must
be fixed in the existing sensor writer/path/schema. This bridge never invents hardware
readings. It reads `telemetry-*.csv`, `events-*.jsonl` and `latest_analysis.json`.
Only complete records are read. Telemetry timestamps need a timezone. See docs/API.md.

`config.json` is generated locally with two independent random secrets and restricted
file permissions. It is never included in the handoff. To read the bridge token privately:
```bash
python3 -c "import json; print(json.load(open('config.json'))['pi_token'])"
```
Send **only that pi_token** and the Pi ngrok HTTPS URL privately to Omar. This bridge token
is different from the dashboard pairing code and the ngrok account authtoken.

## 3. Internet connection
Follow NGROK-CONNECTION.md. Keep the bridge and ngrok running. Omar configures hardware
mode only after the bridge endpoint, token and actual sensor schema have been verified.

## 4. Optional Android app
Install `android/SafePlace-Home-Android.apk` on Android 7+. If Android asks, allow installation
from the app used to open this trusted APK. Enter Omar's DASHBOARD HTTPS URL and pairing code,
not your Pi URL. The previous prototype APK can be updated with this same package/signature.
Tap the robot icon for the assistant. Enable notification permissions and background
monitoring in the app. Test sound/locked-screen delivery on the actual phone. The browser
is also available; there is no native iOS app in this package.

## 5. Optional command-service foundation (not needed for sensor monitoring)
This is a separate SIMULATED service on port8082. The main dashboard's home controls still
use its laptop simulation registry; starting this service does not redirect them to the Pi.
Do not expose this service through ngrok for the sensor demonstration.
```bash
cd "/home/YOUR_USER/SafePlace-Pi"
bash setup.sh --commands
.venv/bin/python verify_package.py --commands
.venv/bin/python run.py commands
```
It creates `data/pi-command-simulation.sqlite3`. Unlocking is rejected. No GPIO is operated.
The backend modules included here support this service; they are not a second dashboard.

## Keeping services running
For the first demo keep the Pi terminals open and prevent Omar's PC sleeping. Rebooting
stops foreground processes; rerun the bridge and ngrok commands. Automatic startup can be
configured later once the actual user, log path and connection have been tested.

## Files
- `pi/raspberry-pi/network-service/bridge.py`: authenticated read-only log bridge.
- `pi/raspberry-pi/network-service/home_commands.py`: optional simulated command API.
- `pi/backend/app/`: shared command validation/storage dependencies.
- `pi/configure.py`, `run.py`, `setup.sh`: setup and launch helpers.
- `pi/check_connection.py`: local/HTTPS authenticated connection check.
- `pi/verify_package.py`: synthetic software checks using temporary files only.
- `docs/`: hardware assumptions and API/schema reference.
- `android/`: optional signed Android app.
- `SHA256SUMS.txt`: checksums for included files.
''')
write('NGROK-CONNECTION.md', '''
# Two locations: two separate connections

```text
Friend browser / Android -- HTTPS dashboard URL --> ngrok --> Omar PC :8010
Omar backend -- HTTPS Pi URL + bridge bearer token --> ngrok --> Friend Pi :8081
```

These are two endpoints. A dashboard tunnel does not provide access to a Pi on another LAN.
Each agent needs an ngrok account configuration; do not exchange account authtokens.
Check current endpoint/session/data quotas for the selected plan. Frequent polling uses
requests and bandwidth; this is a demonstration setup, not a guaranteed continuous service.

## Friend: Raspberry Pi side (when ready)
1. Install the official ngrok agent for the Pi OS/CPU architecture. Confirm `ngrok version`.
   Use the official installer instructions: https://ngrok.com/download/linux
2. Configure the agent using YOUR ngrok account authtoken. Enter the real token locally:
   `ngrok config add-authtoken YOUR_OWN_NGROK_AUTHTOKEN`
3. Keep `python3 run.py bridge` running. In another Pi terminal:
   `ngrok http http://127.0.0.1:8081`
4. Send the displayed HTTPS forwarding URL and the generated **pi_token** privately to Omar.
   Keep the bridge and agent terminals running. Do not expose port8082.
5. Test using: `python3 check_connection.py --url https://YOUR-PI-ENDPOINT`

## Omar: Windows side (when ready)
1. Start SafePlace Home at http://localhost:8010.
2. Configure your own ngrok agent/account locally, then run:
   `ngrok http http://127.0.0.1:8010`
3. Give your friend that DASHBOARD HTTPS URL and the currently displayed pairing code.
4. In SafePlace Settings set Pi URL to the friend's Pi HTTPS BASE URL (no /api/snapshot)
   and Pi token to the friend's pi_token. Use Test connection, then select Hardware mode
   and save when data/schema are valid. Leave home controls visibly simulated.
5. Confirm source=hardware, fresh timestamps, sensor readiness and expected events.
   Failure/missing/stale sensor data must stay visibly unavailable; simulation is not proof
   of physical operation. If the Pi is offline, the bridge cannot supply current readings.

## Boundaries and troubleshooting
- No tunnel is created by this ZIP. Real credentials/domains are added later on each host.
- Stop ngrok to stop internet access. Keep pairing/bearer authentication enabled.
- Protect and restrict access to the public dashboard URL; pairing alone is a prototype
  mechanism, not a completed production account/roles system.
- Do not add interactive OAuth to the Pi API tunnel: the backend needs bearer-token API
  access, not a browser login page. Extra access restrictions must support machine clients.
- Browser free-tier warning pages may require visiting the dashboard URL once. The Pi
  checker sends the ngrok-skip-browser-warning header. Investigate HTML responses instead
  of treating them as sensor JSON. Check HTTPS/proxy/WebSocket behavior during commissioning.
- 401: wrong bridge token or unpaired dashboard client. Missing telemetry: log path/writer/schema.
- Tunnel offline: check both agents, both host internet connections and host sleep settings.
- No port forwarding or ngrok agent is needed on your friend's viewing laptop/phone.
- Local AI stays on Omar's PC; internet traffic passes through ngrok infrastructure.

Official references checked while preparing this package:
https://ngrok.com/docs/gateway/endpoints/agent-cli-quickstart
https://ngrok.com/docs/gateway/endpoints/http

Remote end-to-end operation is NOT yet verified. It requires the real Pi, its sensor logs
and the two live tunnel addresses. Physical home actuator integration remains future work.
''')
write('VERIFICATION.txt', '''
The handoff copies the current sensor bridge and command foundation from SafePlace Home.
Generated configuration/secrets, sensor databases, laptop runtime, dashboard and AI models
are excluded. Software checks use synthetic logs and simulated devices only.
Run pi/verify_package.py on the Pi to check its Python/runtime after transfer.
Physical Pi sensors, ARM dependency installation, ngrok, remote connectivity, and Android
installation/locked-screen alerts still require verification on the real devices.
''')
checks=[]
for p in sorted(STAGE.rglob('*')):
    if p.is_file():
        checks.append(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(STAGE).as_posix())
write('SHA256SUMS.txt','\n'.join(checks))
archive=OUT/'SafePlace-Friend-Package.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for p in sorted(STAGE.rglob('*')):
        if p.is_file(): z.write(p,STAGE.name+'/'+p.relative_to(STAGE).as_posix())
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
print(json.dumps({'zip':str(archive),'bytes':archive.stat().st_size,'files':len(checks)+1},indent=2))
