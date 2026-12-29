"""Avoid launching a second backend over an occupied port/PID file."""
import json
import re
import sys
import webbrowser
from pathlib import Path
from urllib.request import urlopen
from urllib.error import URLError

try:
    with urlopen('http://127.0.0.1:8010/api/health',timeout=1) as response:
        health=json.load(response)
except URLError:
    sys.exit(1) # Not running: the launcher may start it.
if health.get('home_version')!='2.0.0':
    print('Port 8010 is already in use by another service/version. Stop it before starting SafePlace Home.')
    sys.exit(2)
print('SafePlace Home is already running: http://localhost:8010')
log=Path(__file__).resolve().parents[1]/'data/server-output.log'
if log.exists():
    match=re.search(r'Pairing code.*?: ([A-F0-9]+)',log.read_text(encoding='utf-8',errors='replace'))
    if match:print('Current server log pairing code:',match[1])
else:print('Use the pairing code in the original server window.')
webbrowser.open('http://localhost:8010')
sys.exit(0)
