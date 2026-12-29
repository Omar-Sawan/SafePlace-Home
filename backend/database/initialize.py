from pathlib import Path
import sys

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
from backend.app.storage import Store

if __name__ == "__main__":
    Store(root / "data" / "safeplace.sqlite3")
    print("Database initialized")
