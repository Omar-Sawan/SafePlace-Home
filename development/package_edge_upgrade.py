"""Final portable handoff: one full Windows+model ZIP and a small Pi edge ZIP."""
from pathlib import Path
import hashlib,json,zipfile

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'SafePlace-Home-Downloads'
pi=OUT/'SafePlace-Pi-Edge.zip'
paths=list((ROOT/'edge').glob('*.py'))
paths += [ROOT/'raspberry-pi'/name for name in ['edge-config.example.json','demo-readings.example.json','requirements-edge.txt','requirements-hardware.txt','install-edge.sh','start-edge.sh','systemd/safeplace-edge.service.example','network-service/bridge.py']]
paths += [ROOT/'docs'/name for name in ['EDGE_SETUP.md','EDGE_TEST_RESULTS.md','FAN_AND_MOTION.md','HARDWARE.md','API.md']]
with zipfile.ZipFile(pi,'w',zipfile.ZIP_DEFLATED) as z:
    for p in paths:z.write(p,'SafePlace-Pi/'+p.relative_to(ROOT).as_posix())
    z.writestr('SafePlace-Pi/START-HERE.txt','Read docs/EDGE_SETUP.md. Keep edge/ and raspberry-pi/ together. Start in simulation mode. No private tokens, calibrated hardware writer or laptop AI weights are included.\n')
with zipfile.ZipFile(pi) as z:assert z.testzip() is None

complete=OUT/'SafePlace-Complete-With-AI.zip'
with zipfile.ZipFile(OUT/'SafePlace-Home-Windows-x64.zip') as source,zipfile.ZipFile(complete,'w',zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as target:
    for name in source.namelist():
        assert '/data/' not in name and not name.endswith('/pi-config.json')
        target.writestr(name,source.read(name))
    target.write(OUT/'SafePlace-Home-Model.zip','SafePlace-Home-Model.zip',compress_type=zipfile.ZIP_STORED)
    target.write(pi,pi.name,compress_type=zipfile.ZIP_STORED)
    target.writestr('START-HERE.txt','''SAFEPLACE CONNECTED UPGRADE 2.3 — LOCAL VOICE

Everything for a standalone Windows x64 laptop is included: backend, web dashboard,
Python, CPU AI runtime, chatbot model bundle, local Whisper speech model, Android APK and editable source.

1. Extract this COMPLETE ZIP to a writable folder (allow several GB free space).
2. Open SETUP-FIRST-TIME.bat. It imports/verifies the model, then starts SafePlace.
3. Open http://localhost:8010 and pair using the code displayed on that laptop.
4. Android installer: SafePlace-Home/mobile/apk/SafePlace-Home-Android.apk
5. Hardware instructions: SafePlace-Home/docs/EDGE_SETUP.md
Voice guide: SafePlace-Home/docs/VOICE_ASSISTANT.md
6. Copy SafePlace-Pi-Edge.zip to your Raspberry Pi for its software installation.

No hardware is enabled by default. Use the explicit software demo first.
Do not reuse or share another person's Pi token, laptop pairing token or ngrok account.
Remote hosting uses the recipient's own account; local operation needs no ngrok.
Physical wiring, power/driver suitability and actual hardware behavior need commissioning.
''')
    target.writestr('SETUP-FIRST-TIME.bat','''@echo off\r
cd /d "%~dp0"\r
call "SafePlace-Home\\IMPORT-OFFLINE-MODEL.bat" "%CD%\\SafePlace-Home-Model.zip"\r
cd /d "%~dp0"\r
call "SafePlace-Home\\START-SafePlace-Home.bat"\r
''')
with zipfile.ZipFile(complete) as z:assert z.testzip() is None
checks={}
for name in ['SafePlace-Complete-With-AI.zip','SafePlace-Pi-Edge.zip','SafePlace-Home-Windows-x64.zip','SafePlace-Home-Source.zip','SafePlace-Home-Android.apk','SafePlace-Home-Model.zip']:
    p=OUT/name
    with p.open('rb') as stream:sha=hashlib.file_digest(stream,'sha256').hexdigest()
    checks[name]=dict(bytes=p.stat().st_size,sha256=sha)
    print(name,p.stat().st_size,'bytes',flush=True)
(OUT/'package-checksums.json').write_text(json.dumps(checks,indent=2))
print('ZIP integrity and SHA256 checks completed.',flush=True)
