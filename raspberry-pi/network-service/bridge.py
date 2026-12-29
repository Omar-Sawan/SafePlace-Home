"""Read-only file bridge. Never opens GPIO, I2C, or a System V queue."""

import base64
import csv
import hashlib
import io
import json
import math
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

MAX_BYTES = 16 * 1024 * 1024


def stable_read(path, tail=False, limit=MAX_BYTES):
    """Reject files modified during reads and omit unfinished lines."""
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        if before.st_size > limit:
            if not tail:
                raise ValueError("Snapshot exceeds 16 MiB")
            stream.seek(before.st_size - limit)
            stream.readline()
        content = stream.read(limit)
        after = os.fstat(stream.fileno())
    if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
        raise ValueError("Concurrent write")
    return content


def scalar(value):
    if value in ("", "null", "None", "nan", "NaN", "inf", "-inf"):
        return None
    if value in ("true", "True"):
        return True
    if value in ("false", "False"):
        return False
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return value


def inflate(row):
    result = {}
    for key, value in row.items():
        if key is None:
            continue
        current = result
        parts = key.split(".")
        for part in parts[:-1]:
            current = current.setdefault(part, {})
        current[parts[-1]] = scalar(value)
    return result


def normalize(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: normalize(v) for k, v in value.items()}
    if isinstance(value, list):
        return [normalize(v) for v in value]
    return value


class Files:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.lock = threading.Lock()
        self.cached = {"telemetry": None, "analysis": None}

    def history_page(self, cursor=None):
        try:
            state = json.loads(base64.urlsafe_b64decode(cursor)) if cursor else {}
            if not isinstance(state, dict):
                state = {}
        except (ValueError, TypeError):
            state = {}
        paths = sorted(self.directory.glob("telemetry-*.csv"))
        names = [p.name for p in paths]
        start = names.index(state["file"]) if state.get("file") in names else 0
        rows = []
        next_cursor = cursor
        for path in paths[start:]:
            try:
                with path.open("rb") as stream:
                    stat = os.fstat(stream.fileno())
                    header = stream.readline()
                    columns = next(csv.reader([header.decode("utf-8-sig")]))
                    signature = (
                        str(stat.st_ino) + ":" + hashlib.sha256(header).hexdigest()
                    )
                    offset = (
                        state.get("offset", 0)
                        if state.get("file") == path.name
                        and state.get("signature") == signature
                        else 0
                    )
                    if (
                        not isinstance(offset, int)
                        or offset < len(header)
                        or offset > stat.st_size
                    ):
                        offset = len(header)
                    stream.seek(offset)
                    while stream.tell() < stat.st_size:
                        position = stream.tell()
                        line = stream.readline()
                        if not line.endswith(b"\n") or stream.tell() > stat.st_size:
                            stream.seek(position)
                            break
                        try:
                            fields = next(csv.reader([line.decode("utf-8")]))
                            if len(fields) == len(columns):
                                row = inflate(dict(zip(columns, fields)))
                                if isinstance(row.get("timestamp"), str):
                                    rows.append(row)
                        except (ValueError, UnicodeError, csv.Error):
                            pass
                        next_cursor = base64.urlsafe_b64encode(
                            json.dumps(
                                {
                                    "file": path.name,
                                    "offset": stream.tell(),
                                    "signature": signature,
                                }
                            ).encode()
                        ).decode()
                        if len(rows) >= 1000:
                            return rows, next_cursor
            except (OSError, ValueError, UnicodeError):
                continue
        return rows, next_cursor

    def snapshot(self, cursor=None, history_cursor=None):
        with self.lock:
            errors = []
            latest = self.cached["telemetry"]
            for path in sorted(self.directory.glob("telemetry-*.csv"), reverse=True):
                try:
                    raw = stable_read(path, True, 65536)
                    if path.stat().st_size > 65536:
                        with path.open("rb") as stream:
                            raw = stream.readline() + raw
                    if not raw.endswith(b"\n"):
                        raw = raw[: raw.rfind(b"\n") + 1]
                    rows = [
                        inflate(row)
                        for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
                        if None not in row and all(v is not None for v in row.values())
                    ]
                    rows = [
                        row for row in rows if isinstance(row.get("timestamp"), str)
                    ]
                    if rows:
                        latest = rows[-1]
                        break
                except (OSError, ValueError, UnicodeError):
                    errors.append(path.name)
            events = []
            for path in sorted(self.directory.glob("events-*.jsonl")):
                try:
                    for line in stable_read(path, True).splitlines(keepends=True):
                        if not line.endswith(b"\n"):
                            continue
                        try:
                            item = json.loads(line)
                            if isinstance(item, dict) and item.get("event_id"):
                                events.append(item)
                        except ValueError:
                            errors.append(path.name)
                except (OSError, ValueError):
                    errors.append(path.name)
            analysis = self.cached["analysis"]
            try:
                value = json.loads(stable_read(self.directory / "latest_analysis.json"))
                if isinstance(value, dict):
                    analysis = value
            except (OSError, ValueError):
                errors.append("latest_analysis.json")
            offset = 0
            if cursor:
                for i, event in enumerate(events):
                    if str(event["event_id"]) == cursor:
                        offset = i + 1
            batch = events[offset : offset + 1000]
            history, next_history = self.history_page(history_cursor)
            self.cached = {"telemetry": latest, "analysis": analysis}
            return {
                **self.cached,
                "history": history,
                "history_cursor": next_history,
                "events": batch,
                "cursor": str(batch[-1]["event_id"]) if batch else cursor,
                "diagnostics": {
                    "read_errors": errors,
                    "adapter": "provisional-schema-v1",
                },
            }


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--data", required=True, help="Existing data/hardware directory"
    )
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument("--bind", default="0.0.0.0")
    args = parser.parse_args()
    token = os.environ.get("SAFEPLACE_PI_TOKEN")
    if not token:
        parser.error("Set SAFEPLACE_PI_TOKEN to a long random secret")
    files = Files(args.data)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if not secrets.compare_digest(
                self.headers.get("Authorization", ""), "Bearer " + token
            ):
                self.send_error(401)
                return
            url = urlparse(self.path)
            if url.path != "/api/snapshot":
                self.send_error(404)
                return
            content = json.dumps(
                normalize(
                    files.snapshot(
                        parse_qs(url.query).get("cursor", [None])[0],
                        parse_qs(url.query).get("history_cursor", [None])[0],
                    )
                ),
                allow_nan=False,
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

    ThreadingHTTPServer((args.bind, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
