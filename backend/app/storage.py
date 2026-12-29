import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS migrations(version INTEGER PRIMARY KEY);
            INSERT OR IGNORE INTO migrations VALUES(1);
            CREATE TABLE IF NOT EXISTS records(
              kind TEXT, source TEXT, device TEXT, uid TEXT, timestamp TEXT, body TEXT,
              PRIMARY KEY(kind,source,device,uid));
            CREATE INDEX IF NOT EXISTS record_time ON records(kind,source,timestamp);
            CREATE TABLE IF NOT EXISTS acknowledgments(
              source TEXT, device TEXT, uid TEXT, timestamp TEXT,
              PRIMARY KEY(source,device,uid));
            CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY CHECK(id=1),body TEXT);
            CREATE TABLE IF NOT EXISTS clients(token_hash TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS help_requests(
              request_id TEXT PRIMARY KEY, source TEXT, device TEXT, event_id TEXT,
              timestamp TEXT, message TEXT, status TEXT);
            CREATE INDEX IF NOT EXISTS help_time ON help_requests(source,timestamp);
            INSERT OR IGNORE INTO migrations VALUES(2);
            """)

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def put(self, kind, item):
        uid = item.get("event_id") or (
            str(item.get("seq", ""))
            + ":"
            + item.get("timestamp", item.get("generated_at", ""))
        )
        stamp = item.get("timestamp", item.get("generated_at", ""))
        with self.connect() as db:
            count = db.execute(
                "INSERT OR IGNORE INTO records VALUES(?,?,?,?,?,?)",
                (
                    kind,
                    item["source"],
                    item.get("device_id", "unknown"),
                    uid,
                    stamp,
                    json.dumps(item, allow_nan=False),
                ),
            ).rowcount
        return bool(count)

    def query(
        self, kind, source, start=None, end=None, limit=1000, offset=0, device=None
    ):
        sql = "SELECT body FROM records WHERE kind=? AND source=?"
        values = [kind, source]
        for column, op, value in (
            ("timestamp", ">=", start),
            ("timestamp", "<=", end),
            ("device", "=", device),
        ):
            if value is not None:
                sql += f" AND {column}{op}?"
                values.append(value)
        sql += " ORDER BY timestamp DESC,uid DESC LIMIT ? OFFSET ?"
        with self.connect() as db:
            rows = [
                json.loads(row[0]) for row in db.execute(sql, values + [limit, offset])
            ]
            if kind == "event":
                ack = {
                    (r[0], r[1])
                    for r in db.execute(
                        "SELECT device,uid FROM acknowledgments WHERE source=?",
                        (source,),
                    )
                }
                for row in rows:
                    row["acknowledged"] = (row["device_id"], row["event_id"]) in ack
        return rows

    def acknowledge(self, source, device, uid, stamp):
        with self.connect() as db:
            exists = db.execute(
                "SELECT 1 FROM records WHERE kind='event' AND source=? AND device=? AND uid=?",
                (source, device, uid),
            ).fetchone()
            if not exists:
                return False
            db.execute(
                "INSERT OR IGNORE INTO acknowledgments VALUES(?,?,?,?)",
                (source, device, uid, stamp),
            )
        return True

    def settings(self, default=None):
        with self.connect() as db:
            if default is not None:
                db.execute(
                    "INSERT INTO settings VALUES(1,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                    (json.dumps(default),),
                )
            row = db.execute("SELECT body FROM settings WHERE id=1").fetchone()
        return json.loads(row[0]) if row else None

    def mobile_alerts(self, source, since, limit=100):
        """Unreviewed hazard starts include missed/cleared alarms, not just active flags."""
        with self.connect() as db:
            rows = db.execute(
                """SELECT r.body FROM records r
                LEFT JOIN acknowledgments a ON a.source=r.source AND a.device=r.device AND a.uid=r.uid
                WHERE r.kind='event' AND r.source=? AND r.timestamp>=? AND a.uid IS NULL
                AND json_extract(r.body,'$.state') IN ('start','started','active')
                AND json_extract(r.body,'$.type') IN ('gas_detected','suspected_earthquake','tilt_threshold_exceeded')
                ORDER BY r.timestamp DESC,r.uid DESC LIMIT ?""", (source, since, limit)
            ).fetchall()
        return [{**json.loads(row[0]), "acknowledged": False} for row in rows]

    def help_request(self, item, stamp):
        """Commit once per request ID. Reusing an ID for another payload is a conflict."""
        values = (item['request_id'], item['source'], item['device_id'], item['event_id'], stamp, item['message'], 'logged')
        with self.connect() as db:
            prior = db.execute("SELECT * FROM help_requests WHERE request_id=?", (item['request_id'],)).fetchone()
            if prior:
                if (prior[1], prior[2], prior[3], prior[5]) != (values[1], values[2], values[3], values[5]):
                    raise ValueError('Request ID already used for a different message')
                return self._help_dict(prior)
            event = db.execute("SELECT body FROM records WHERE kind='event' AND source=? AND device=? AND uid=?",
                               (item['source'], item['device_id'], item['event_id'])).fetchone()
            if not event:
                raise LookupError('Event not found')
            body = json.loads(event[0])
            if body.get('type') not in ('gas_detected','suspected_earthquake','tilt_threshold_exceeded') or body.get('state') not in ('start','started','active'):
                raise ValueError('Help requests must reference a hazard start')
            db.execute("INSERT OR IGNORE INTO help_requests VALUES(?,?,?,?,?,?,?)", values)
            saved = db.execute("SELECT * FROM help_requests WHERE request_id=?", (item['request_id'],)).fetchone()
            if (saved[1], saved[2], saved[3], saved[5]) != (values[1], values[2], values[3], values[5]):
                raise ValueError('Request ID already used for a different message')
        return self._help_dict(saved)

    @staticmethod
    def _help_dict(row):
        return dict(zip(('request_id','source','device_id','event_id','timestamp','message','status'), row))

    def help_requests(self, source, limit=100):
        with self.connect() as db:
            return [self._help_dict(r) for r in db.execute(
                "SELECT * FROM help_requests WHERE source=? ORDER BY timestamp DESC,request_id DESC LIMIT ?", (source, limit))]

    def cleanup(self, days):
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        with self.connect() as db:
            db.execute("DELETE FROM records WHERE timestamp<?", (cutoff,))
            db.execute("DELETE FROM help_requests WHERE timestamp<?", (cutoff,))
            db.execute(
                "DELETE FROM acknowledgments WHERE NOT EXISTS (SELECT 1 FROM records WHERE kind='event' AND records.source=acknowledgments.source AND records.device=acknowledgments.device AND records.uid=acknowledgments.uid)"
            )
