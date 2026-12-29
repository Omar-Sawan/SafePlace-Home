"""Switch ONE existing ngrok HTTPS domain, preserving the previous project mapping."""
import argparse
import json
import os
import re
import sys
import time
import uuid
import webbrowser
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.error import HTTPError
sys.path.insert(0, str(Path(__file__).resolve().parent))
from remote_access import request, all_agent_apis

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
STATE = DATA / 'ngrok-switch.json'
TARGET = 'http://127.0.0.1:8010'
NAME = 'safeplace-home'
SHARED_SWITCHING_RETIRED = True


def save(value):
    DATA.mkdir(exist_ok=True)
    temp = STATE.with_suffix('.tmp')
    temp.write_text(json.dumps(value, indent=2))
    temp.replace(STATE)


def read():
    value = json.loads(STATE.read_text())
    parsed = urlsplit(value['agent_api'])
    if parsed.scheme != 'http' or parsed.hostname != '127.0.0.1' or parsed.path:
        raise RuntimeError('Saved ngrok control API is not local. No changes made.')
    return value


def payload(tunnel):
    # Refuse features the old API cannot reconstruct safely from its response.
    config = tunnel.get('config', {})
    if set(config) - {'addr', 'inspect'}:
        raise RuntimeError('Existing endpoint has additional settings. Automatic switching was not applied.')
    parsed = urlsplit(tunnel['public_url'])
    if parsed.scheme != 'https' or not parsed.hostname:
        raise RuntimeError('An HTTPS endpoint is required.')
    target = urlsplit(config['addr'])
    if target.hostname not in ('localhost','127.0.0.1'):
        raise RuntimeError('Only a local application endpoint can be switched automatically.')
    return dict(name=tunnel['name'], proto='http', addr=config['addr'],
                domain=parsed.hostname, inspect=config.get('inspect', False))


def initialize():
    if SHARED_SWITCHING_RETIRED:
        raise RuntimeError('Shared-account switching has been retired. This account belongs only to Bank AI. Use a separate account for SafePlace.')
    if STATE.exists():
        state = read()
        try:
            request(state['agent_api']+'/api/tunnels', timeout=3)
        except OSError as exc:
            raise RuntimeError('The shared ngrok agent is stopped. Start the original other-project ngrok launcher, then retry START-NGROK.bat.') from exc
        print('Using saved switch configuration: ' + state['public_url'])
        return state
    found = []
    for api in all_agent_apis():
        try:
            tunnels = request(api+'/api/tunnels', timeout=1).get('tunnels', [])
        except (OSError, ValueError):
            continue
        for tunnel in tunnels:
            if tunnel.get('proto') == 'https' and tunnel.get('name') != NAME:
                found.append((api, tunnel))
    if len(found) != 1:
        raise RuntimeError('Start the existing OTHER project ngrok launcher first. Exactly one HTTPS endpoint is required for first setup.')
    api, tunnel = found[0]
    previous = payload(tunnel)
    state = dict(agent_api=api, public_url=tunnel['public_url'], previous=previous,
                 safeplace=dict(name=NAME, proto='http', addr=TARGET,
                                domain=previous['domain'], inspect=False))
    save(state)
    print('Saved previous project mapping. No credentials copied or changed.')
    return state


def probe(base, safeplace=False):
    if safeplace:
        health = request(base.rstrip('/')+'/api/health', timeout=12)
        if not isinstance(health, dict) or health.get('home_version') != '2.0.0':
            raise RuntimeError('The endpoint did not return SafePlace Home 2.0.')
    else:
        # The previous app may serve HTML/redirects; only verify HTTP reachability.
        from remote_access import OPENER
        from urllib.request import Request
        with OPENER.open(Request(base, headers={'ngrok-skip-browser-warning':'1'}), timeout=12) as response:
            if response.status >= 400:
                raise RuntimeError('The previous application is not reachable.')


def active(state):
    rows = request(state['agent_api']+'/api/tunnels', timeout=3).get('tunnels', [])
    return [t for t in rows if urlsplit(t.get('public_url','')).hostname == state['previous']['domain']]


def matches(tunnel, expected):
    return tunnel.get('name') == expected['name'] and tunnel.get('config',{}).get('addr','').rstrip('/') == expected['addr'].rstrip('/')


def remove(api, name):
    request(api+'/api/tunnels/'+quote(name, safe=''), 'DELETE')


def switch(which):
    state = initialize()
    desired = state[which]
    safeplace = which == 'safeplace'
    probe(desired['addr'], safeplace)  # Never disconnect a working endpoint for a dead destination.
    current = active(state)
    if len(current) > 1:
        raise RuntimeError('Multiple endpoints use this domain. Resolve that conflict before switching.')
    if current and matches(current[0], desired):
        probe(state['public_url'], safeplace)
        print('Already selected: ' + which)
        show(state, which)
        return
    if current and not any(matches(current[0], state[key]) for key in ('safeplace','previous')):
        raise RuntimeError('The domain now points to an unexpected application. Nothing was changed.')
    old = payload(current[0]) if current else None
    # Baseline and both mappings are saved before the first DELETE, for recovery.
    if old:
        remove(state['agent_api'], old['name'])
    created = False
    try:
        response = request(state['agent_api']+'/api/tunnels', 'POST', desired)
        created = True
        if urlsplit(response['public_url']).hostname != desired['domain']:
            raise RuntimeError('ngrok returned an unexpected public domain.')
        for attempt in range(8):
            try:
                probe(state['public_url'], safeplace)
                break
            except (OSError, ValueError, RuntimeError):
                if attempt == 7: raise
                time.sleep(1)
    except Exception as exc:
        try:
            # POST can time out after ngrok created the endpoint. Query before rollback.
            for tunnel in active(state):
                if matches(tunnel, desired):remove(state['agent_api'], desired['name'])
            if old:
                request(state['agent_api']+'/api/tunnels', 'POST', old)
                print('Restored the previous endpoint after the failed switch.')
        except Exception:
            print('Automatic rollback failed. Saved mappings remain in data/ngrok-switch.json; retry the previous-project launcher.')
        raise RuntimeError('Switch did not complete: '+str(exc)) from exc
    state['selected'] = which
    save(state)
    show(state, which)


def show(state, which):
    print('VERIFIED public project: ' + ('SafePlace Home' if which == 'safeplace' else 'Previous project'))
    print('HTTPS URL: ' + state['public_url'])
    if which == 'safeplace':
        log = DATA/'server-output.log'
        if log.exists():
            found = re.search(r'Pairing code.*?: ([A-F0-9]+)',log.read_text(errors='replace'))
            if found:print('Current SafePlace pairing code: '+found[1])
    print('Only the public tunnel changed. Both local applications remain running.')


def fresh_browser_url(base, which):
    """A shared domain can cache the other app's HTML; bypass it on every launch."""
    project = 'safeplace' if which == 'safeplace' else 'bank-ai'
    return base.rstrip('/') + '/?project=' + project + '&switch=' + uuid.uuid4().hex


@contextmanager
def lock():
    DATA.mkdir(exist_ok=True)
    with (DATA/'ngrok-switch.lock').open('a+b') as file:
        file.seek(0);file.write(b'0');file.flush();file.seek(0)
        if os.name == 'nt':
            import msvcrt
            try:msvcrt.locking(file.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:raise RuntimeError('A tunnel switch is already in progress.')
        try:yield
        finally:
            if os.name == 'nt':
                file.seek(0);msvcrt.locking(file.fileno(),msvcrt.LK_UNLCK,1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['setup','safeplace','previous','status'])
    parser.add_argument('--open',action='store_true')
    args = parser.parse_args()
    try:
        with lock():
            if args.action == 'setup':initialize()
            elif args.action == 'status':
                state=initialize()
                for row in active(state):print(row['public_url']+' -> '+row['config']['addr'])
            else:
                switch(args.action)
                if args.open:webbrowser.open(fresh_browser_url(read()['public_url'], args.action))
    except HTTPError as exc:
        print('ngrok HTTP request failed: '+str(exc.code)+'. Check your agent/account and retry.')
        raise SystemExit(1)
    except (OSError,ValueError,RuntimeError,KeyError) as exc:
        print('SafePlace switch: '+str(exc))
        raise SystemExit(1)
