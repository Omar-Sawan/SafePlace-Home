import os
import sys
import threading
import time
import webbrowser
from urllib.request import urlopen
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
os.chdir(root)
import uvicorn

if __name__ == "__main__":
    port = int(os.environ.get("SAFEPLACE_PORT", "8000"))
    pidfile = root / "data" / "server.pid"
    pidfile.parent.mkdir(parents=True, exist_ok=True)
    pidfile.write_text(str(os.getpid()))

    def open_dashboard():
        for _ in range(30):
            try:
                with urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1):
                    webbrowser.open(f"http://localhost:{port}")
                    return
            except OSError:
                time.sleep(1)

    threading.Thread(target=open_dashboard, daemon=True).start()
    try:
        uvicorn.run(
            "backend.app.main:app",
            host=os.environ.get("SAFEPLACE_BIND", "0.0.0.0"),
            port=port,
        )
    finally:
        if pidfile.exists() and pidfile.read_text() == str(os.getpid()):
            pidfile.unlink()
