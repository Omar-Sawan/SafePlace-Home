"""Install/verify the one pinned local model. Model inference stays on localhost."""
import argparse
import os
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path
import httpx

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--existing-gguf',type=Path,help='Optional locally owned model file; requires --sha256')
parser.add_argument('--sha256',help='Expected SHA256 for an imported GGUF')
args=parser.parse_args()
lock=json.loads((ROOT/'models/models.lock.json').read_text(encoding='utf-8'))
client=httpx.Client(base_url='http://127.0.0.1:11436',timeout=3600,trust_env=False)
try:
    client.get('/api/version').raise_for_status()
except httpx.HTTPError:
    raise SystemExit('Start START-SafePlace-Home.bat to launch the isolated bundled/installed runtime, then run setup again.')
if args.existing_gguf:
    path=args.existing_gguf.resolve()
    if not args.sha256:raise SystemExit('An expected --sha256 is required for local GGUF import.')
    with path.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=args.sha256.lower():raise SystemExit('GGUF integrity check failed')
    with tempfile.TemporaryDirectory() as temp:
        spec=Path(temp)/'Modelfile';spec.write_text('FROM '+json.dumps(str(path))+'\n',encoding='utf-8')
        subprocess.run(['ollama','create','safeplace-import','-f',str(spec)],check=True,env={**os.environ,'OLLAMA_HOST':'127.0.0.1:11436'})
    print('Imported as safeplace-import. This is a custom model, not the pinned tested model.')
    print('Re-evaluate its prompts/license/memory before enabling it in application configuration.')
else:
    print('Downloading/verifying',lock['model'],flush=True)
    response=client.post('/api/pull',json={'model':lock['model'],'stream':False});response.raise_for_status()
    result=next((m for m in client.get('/api/tags').json()['models'] if m['name']==lock['model']),None)
    if not result or result['digest']!=lock['digest']:
        raise SystemExit('Model tag differs from models.lock.json. Do not silently use a new model; import the matching offline bundle.')
    print('Pinned model digest verified. AI will be available in SafePlace after startup.')
print('Use the dashboard AI settings to select CPU-only or partial GPU mode.')
