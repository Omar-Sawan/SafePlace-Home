import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import httpx

root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix='safeplace-flutter-home-') as temporary:
    env={**os.environ,'SAFEPLACE_ROOT':temporary,'SAFEPLACE_PAIR_CODE':'flutter-home-test-code'}
    with (Path(temporary)/'server.log').open('w') as log:
        process=subprocess.Popen([sys.executable,'-m','uvicorn','backend.app.main:app','--host','127.0.0.1','--port','18767','--log-level','warning'],env=env,cwd=root,stdout=log,stderr=log,creationflags=0x08000000)
        try:
            for _ in range(100):
                try:httpx.get('http://127.0.0.1:18767/api/health',trust_env=False).raise_for_status();break
                except httpx.HTTPError:time.sleep(.1)
            result=subprocess.run(['cmd','/c','R:\\flutter\\bin\\flutter.bat','--no-version-check','test','test/home_integration_test.dart','--dart-define=SAFEPLACE_HOME_SERVER=http://127.0.0.1:18767','--dart-define=SAFEPLACE_HOME_PAIR=flutter-home-test-code'],cwd='R:/home-build')
            if result.returncode:print((Path(temporary)/'server.log').read_text())
            sys.exit(result.returncode)
        finally:process.terminate();process.wait(timeout=10)
