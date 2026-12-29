"""Isolated loopback server. Never uses the production database or Pi tokens."""
import argparse
import os
import sys
from pathlib import Path

WORK = Path(__file__).resolve().parent
p = argparse.ArgumentParser()
p.add_argument('--port', type=int, required=True)
p.add_argument('--state', required=True)
a = p.parse_args()
os.environ['SAFEPLACE_ROOT'] = str(WORK / 'import-only-state')
os.environ['SAFEPLACE_PAIR_CODE'] = 'F1A17E57'
sys.path.insert(0, str(WORK / 'snapshot'))
from backend.app.main import create_app
from backend.app.voice import VoiceService
import uvicorn

app = create_app(Path(a.state))
# Reuse model binaries read-only; speech temporary files stay in an OS temp folder.
reference = VoiceService(Path('C:/IOT Project/SafePlace-Home'))
# The routes close over this existing service; change its resource paths, not
# app.state.voice's identity. Inference/locks/temp audio stay isolated.
app.state.voice.folder = reference.folder
app.state.voice.exe = reference.exe
app.state.voice.model = reference.model
uvicorn.run(app, host='127.0.0.1', port=a.port, log_level='warning')
