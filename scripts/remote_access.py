"""Isolated SafePlace ngrok configuration. Credentials stay in excluded data/."""
import argparse
import getpass
import json
import os
import re
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
CONFIG = DATA / 'ngrok-safeplace.yml'
SETTINGS = DATA / 'remote-settings.json'
STATE = DATA / 'remote-access.json'
API = 'http://127.0.0.1:4048'
TARGET = 'http://127.0.0.1:8010'
NAME = 'safeplace-home'
EXE = ROOT / 'tools/ngrok/ngrok.exe'
OPENER = build_opener(ProxyHandler({}))


def isolated_agent_environment():
    # Use only this project's explicit config; inherited ngrok credentials may
    # belong to Bank AI or another application in the parent terminal.
    return {key: value for key, value in os.environ.items() if not key.upper().startswith('NGROK_')}


def request(url, method='GET', body=None, timeout=10):
    headers = {'ngrok-skip-browser-warning': '1'}
    if body is not None:
        headers['Content-Type'] = 'application/json'
    req = Request(url, method=method, headers=headers,
                  data=json.dumps(body).encode() if body is not None else None)
    with OPENER.open(req, timeout=timeout) as response:
        raw = response.read()
        return json.loads(raw) if raw else None


def normalize_domain(value):
    text = value.strip().lower()
    parsed = urlsplit(text if '://' in text else 'https://' + text)
    if (parsed.scheme != 'https' or parsed.username or parsed.password or parsed.port
            or parsed.path not in ('', '/') or parsed.query or parsed.fragment
            or not parsed.hostname or not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?', parsed.hostname)
            or '.' not in parsed.hostname):
        raise ValueError('Enter only the HTTPS public domain assigned to your second ngrok account.')
    if parsed.hostname == 'undepraved-caroline-churchlike.ngrok-free.dev':
        raise ValueError('This domain is reserved exclusively for Bank AI. Use a different ngrok account and domain for SafePlace.')
    return parsed.hostname


def all_agent_apis():
    """Discover loopback inspection ports without reading another project's secrets."""
    ports = {4040, 4045, 4048}
    if os.name == 'nt':
        command = "$ids=@(Get-Process ngrok -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id); Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object {$_.OwningProcess -in $ids -and $_.LocalAddress -eq '127.0.0.1'} | Select-Object -ExpandProperty LocalPort"
        result = subprocess.run(['powershell', '-NoProfile', '-Command', command],
                                capture_output=True, text=True, creationflags=0x08000000)
        ports.update(int(v) for v in result.stdout.split() if v.isdigit())
    return ['http://127.0.0.1:' + str(v) for v in sorted(ports)]


def ensure_unique_domain(domain):
    normalize_domain(domain)  # Reserved Bank AI domain stays blocked even while its agent is offline.
    for api in all_agent_apis():
        if api == API:
            continue
        try:
            tunnels = request(api + '/api/tunnels', timeout=1).get('tunnels', [])
        except (OSError, ValueError):
            continue
        for tunnel in tunnels:
            if urlsplit(tunnel.get('public_url', '')).hostname == domain:
                raise RuntimeError('This domain is already used by another local project. Use the SECOND account domain.')


def settings():
    if not SETTINGS.exists() or not CONFIG.exists():
        raise RuntimeError('Run SETUP-NGROK.bat once with your second ngrok account.')
    return json.loads(SETTINGS.read_text())


def owned_agent(action='check'):
    """Validate the executable AND private config before touching the inspection API."""
    if os.name != 'nt':
        raise RuntimeError('These host launchers currently support Windows only.')
    quote = lambda p: "'" + str(p).replace("'", "''") + "'"
    script = ("$rows=@(Get-NetTCPConnection -State Listen -LocalPort 4048 -ErrorAction SilentlyContinue); "
              "if ($rows.Count -eq 0) { exit 3 }; "
              "$p=Get-CimInstance Win32_Process -Filter ('ProcessId='+$rows[0].OwningProcess); "
              "if ($p.ExecutablePath -ne " + quote(EXE) + " -or -not $p.CommandLine.Contains(" + quote(CONFIG) + ")) { exit 4 }; "
              + ("Stop-Process -Id $p.ProcessId -ErrorAction Stop" if action == 'stop' else 'exit 0'))
    result = subprocess.run(['powershell', '-NoProfile', '-Command', script], capture_output=True,
                            text=True, creationflags=0x08000000)
    if result.returncode != 0:
        raise RuntimeError('Port4048 is not owned by this SafePlace configuration. No process or tunnel was changed.')


def setup():
    DATA.mkdir(exist_ok=True)
    if CONFIG.exists():
        if input('Replace ONLY the existing SafePlace ngrok configuration? Type REPLACE: ').strip() != 'REPLACE':
            print('Existing configuration preserved.'); return
    print('Use the SECOND ngrok account. No credentials are sent to this chat.')
    print('Authtoken: https://dashboard.ngrok.com/get-started/your-authtoken')
    print('Domain: https://dashboard.ngrok.com/domains')
    token = getpass.getpass('Paste the second account authtoken (hidden): ').strip()
    if len(token) < 16 or any(c.isspace() for c in token):
        raise ValueError('Authtoken is missing or invalid.')
    domain = normalize_domain(input('Paste the SECOND account public domain: '))
    ensure_unique_domain(domain)
    text = ('version: "2"\nauthtoken: ' + json.dumps(token) + '\nweb_addr: 127.0.0.1:4048\n'
            'tunnels:\n  safeplace-home:\n    proto: http\n    addr: http://127.0.0.1:8010\n'
            '    inspect: false\n    domain: ' + json.dumps(domain) + '\n')
    CONFIG.write_text(text)
    SETTINGS.write_text(json.dumps({'domain': domain}, indent=2))
    # Limit the credential file to the current Windows user and SYSTEM.
    if os.name == 'nt':
        identity = subprocess.check_output(['whoami'], text=True, creationflags=0x08000000).strip()
        subprocess.run(['icacls', str(CONFIG), '/inheritance:r', '/grant:r', identity + ':F', 'SYSTEM:F'],
                       check=True, capture_output=True, creationflags=0x08000000)
    else:
        CONFIG.chmod(0o600)
    print('Saved private SafePlace-only configuration. Run START-NGROK.bat next.')


def get_tunnel():
    tunnels = request(API + '/api/tunnels', timeout=2).get('tunnels', [])
    owned_agent()
    for tunnel in tunnels:
        if tunnel.get('name') == NAME:
            if tunnel.get('config', {}).get('addr', '').rstrip('/') != TARGET:
                raise RuntimeError('SafePlace tunnel name is occupied by a different target. Nothing was changed.')
            return tunnel
    return None


def start():
    options = settings()
    domain = normalize_domain(options['domain'])
    health = request(TARGET + '/api/health', timeout=3)
    if health.get('home_version') != '2.0.0':
        raise RuntimeError('SafePlace Home 2.0 must be running on port8010 before publishing.')
    ensure_unique_domain(domain)
    try:
        tunnel = get_tunnel()
        if tunnel and urlsplit(tunnel['public_url']).hostname != domain:
            raise RuntimeError('Existing SafePlace tunnel uses another domain. Stop it before changing accounts.')
        if tunnel is None:
            # A SafePlace inspection listener exists: create only our named endpoint.
            tunnel = request(API + '/api/tunnels', 'POST', dict(name=NAME, proto='http',
                             addr=TARGET, domain=domain, inspect=False))
    except HTTPError:
        raise
    except URLError:
        if not EXE.exists():
            raise RuntimeError('ngrok executable missing. Run scripts/install_ngrok.ps1.')
        output = (DATA / 'ngrok-output.log').open('wb')
        error = (DATA / 'ngrok-error.log').open('wb')
        try:
            process = subprocess.Popen([str(EXE), 'start', NAME, '--config', str(CONFIG),
                '--log', 'stdout', '--log-format', 'json'], cwd=ROOT, stdout=output, stderr=error,
                env=isolated_agent_environment(),
                creationflags=0x08000000 if os.name == 'nt' else 0)
        finally:
            output.close(); error.close()
        for _ in range(40):
            if process.poll() is not None:
                raise RuntimeError('ngrok could not connect. Check data/ngrok-output.log and ngrok-error.log locally; do not share tokens.')
            try:
                tunnel = get_tunnel()
                if tunnel: break
            except URLError:
                pass
            time.sleep(.5)
        else:
            process.terminate()
            raise RuntimeError('ngrok startup timed out. Confirm the second account/domain and internet connection.')
    url = tunnel['public_url']
    if urlsplit(url).hostname != domain:
        request(API + '/api/tunnels/' + NAME, 'DELETE')
        raise RuntimeError('ngrok returned an unexpected domain; stopped the SafePlace endpoint.')
    STATE.write_text(json.dumps({'name': NAME, 'public_url': url, 'api_url': API, 'target': TARGET}, indent=2))
    # Verify public routing before claiming a working link. Keep request bodies uninspected.
    for _ in range(8):
        try:
            remote = request(url + '/api/health', timeout=10)
            if remote.get('home_version') == '2.0.0': break
        except (OSError, ValueError):
            pass
        time.sleep(1)
    else:
        print('Tunnel created, but public health verification did not pass. Check it before sharing.')
        print(url)
        return 2
    print('PUBLIC DASHBOARD VERIFIED: ' + url)
    print('Your friend opens this HTTPS link and pairs with your current code.')
    log = DATA / 'server-output.log'
    if log.exists():
        match = re.search(r'Pairing code.*?: ([A-F0-9]+)', log.read_text(errors='replace'))
        if match: print('Current pairing code: ' + match[1])
    print('Keep this PC awake. STOP-NGROK.bat closes only the SafePlace public endpoint.')
    webbrowser.open(url)
    return 0


def stop():
    # Never stops another project's agent, service or tunnel.
    try:
        tunnel = get_tunnel()
    except URLError:
        print('SafePlace tunnel agent is not running.'); return
    if tunnel:
        request(API + '/api/tunnels/' + NAME, 'DELETE')
        print('Stopped the SafePlace public endpoint. Local dashboard/AI remain running.')
    else:
        print('No SafePlace endpoint is running.')
    owned_agent('stop')
    print('Stopped the isolated SafePlace ngrok agent. Other projects are unchanged.')
    if STATE.exists(): STATE.unlink()


def status():
    try:
        tunnel = get_tunnel()
        print('SafePlace public URL: ' + tunnel['public_url'] if tunnel else 'SafePlace endpoint is stopped.')
    except URLError:
        print('SafePlace ngrok agent is not running.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['setup', 'start', 'stop', 'status'])
    args = parser.parse_args()
    try:
        raise SystemExit(globals()[args.action]() or 0)
    except HTTPError as exc:
        # Never dump HTTP request headers or configuration (may contain secrets).
        detail = exc.read().decode(errors='replace')
        try:
            error = json.loads(detail)
            message = error.get('msg') or 'ngrok API request rejected'
        except ValueError:
            message = 'Unexpected response from ngrok or its upstream'
        print('ngrok request failed (' + str(exc.code) + '): ' + message)
        raise SystemExit(1)
    except (OSError, ValueError, RuntimeError) as exc:
        print('SafePlace remote access: ' + str(exc))
        raise SystemExit(1)
