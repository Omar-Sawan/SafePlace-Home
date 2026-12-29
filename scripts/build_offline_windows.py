"""Build a Windows x64 distribution using the official embeddable Python."""

import argparse
import hashlib
import json
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--python-archive", type=Path)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
target = args.output.resolve()
if target.exists():
    raise SystemExit("Choose a new empty output path")
subprocess.run([sys.executable, str(root / "scripts/package.py")], check=True)
source = root.parent / "SafePlace-portable.zip"
with zipfile.ZipFile(source) as archive:
    for member in archive.infolist():
        relative = Path(member.filename).relative_to("SafePlace")
        if member.is_dir():
            continue
        path = target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(archive.read(member))
runtime = target / "runtime"
runtime.mkdir()
archive_path = args.python_archive
if archive_path is None:
    archive_path = target.parent / "python-3.14.0-embed-amd64.zip"
    urllib.request.urlretrieve(
        "https://www.python.org/ftp/python/3.14.0/python-3.14.0-embed-amd64.zip",
        archive_path,
    )
with zipfile.ZipFile(archive_path) as archive:
    if archive.testzip() is not None:
        raise SystemExit("Runtime archive is corrupt")
    archive.extractall(runtime)
(runtime / "python314._pth").write_text(
    "python314.zip\n.\nLib/site-packages\n..\nimport site\n"
)
subprocess.run(
    [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--no-compile",
        "--only-binary=:all:",
        "--target",
        str(runtime / "Lib/site-packages"),
        "-r",
        str(root / "backend/requirements.txt"),
    ],
    check=True,
)
# Pip console entry-point executables refer to the build interpreter. Launch through runtime/python.exe.
script_dir = runtime / "Lib/site-packages/bin"
if script_dir.exists():
    for file in script_dir.iterdir():
        if file.is_file():
            file.unlink()
    script_dir.rmdir()
manifest = {
    "python": "3.14.0-embed-amd64",
    "runtime_archive_sha256": hashlib.sha256(archive_path.read_bytes()).hexdigest(),
    "target": "Windows 10/11 x64",
    "network_required_for_runtime": False,
}
(target / "DISTRIBUTION.json").write_text(json.dumps(manifest, indent=2))
output = target.with_suffix(".zip")
with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
    for file in target.rglob("*"):
        if (
            file.is_file()
            and "__pycache__" not in file.parts
            and file.suffix not in (".pyc", ".pyo")
        ):
            archive.write(file, Path("SafePlace") / file.relative_to(target))
print(output)
