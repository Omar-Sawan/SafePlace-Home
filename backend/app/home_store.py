"""Durable home state. Simulated actuation and its receipt commit atomically.

No GPIO, arbitrary shell, or language-model generated code is executed here.
"""
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone


def utcnow():
    return datetime.now(timezone.utc)


def stamp():
    return utcnow().isoformat()


class HomeError(ValueError):
    pass


SEEDS = [
    ('living-door', 'Living-room door', 'Living room', 'door', ['open', 'close'], 'open'),
    ('bedroom-door', 'Bedroom door', 'Bedroom', 'door', ['open', 'close'], 'closed'),
    ('living-lock', 'Living-room lock', 'Living room', 'lock', ['lock', 'unlock'], 'locked'),
    ('living-ac', 'Living-room fan', 'Living room', 'fan', ['on', 'off'], 'off'),
    ('bedroom-light', 'Bedroom light', 'Bedroom', 'light', ['on', 'off'], 'off'),
]


class HomeStore:
    def __init__(self, path):
        self.path = path
        with self.connect() as db:
            db.executescript('''
              CREATE TABLE IF NOT EXISTS home_devices(id TEXT PRIMARY KEY, body TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS home_commands(id TEXT PRIMARY KEY, actor TEXT NOT NULL,
                created TEXT NOT NULL, body TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS home_schedules(id TEXT PRIMARY KEY, actor TEXT NOT NULL,
                due TEXT NOT NULL, status TEXT NOT NULL, body TEXT NOT NULL);
              CREATE INDEX IF NOT EXISTS home_due ON home_schedules(status,due);
              CREATE TABLE IF NOT EXISTS home_chat(id TEXT PRIMARY KEY, actor TEXT NOT NULL,
                created TEXT NOT NULL, body TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS home_settings(id INTEGER PRIMARY KEY,body TEXT NOT NULL);
              INSERT OR IGNORE INTO migrations VALUES(3);
            ''')
            for ident, name, room, kind, capabilities, state in SEEDS:
                body = dict(id=ident, name=name, room=room, kind=kind, capabilities=capabilities,
                            mode='simulation', state=state, online=True, last_update=stamp())
                db.execute('INSERT OR IGNORE INTO home_devices VALUES(?,?)', (ident, json.dumps(body)))
            old=db.execute("SELECT body FROM home_devices WHERE id='living-ac'").fetchone()
            if old:
                fan=json.loads(old[0])
                if fan['name']=='Living-room air conditioner':fan['name']='Living-room fan'
                fan['kind']='fan'
                db.execute("UPDATE home_devices SET body=? WHERE id='living-ac'",(json.dumps(fan),))

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def devices(self):
        with self.connect() as db:
            values=[json.loads(r['body']) for r in db.execute('SELECT body FROM home_devices ORDER BY id')]
            if hasattr(self,'edge'):
                import time
                for v in values:
                    if v['mode'] in ['hardware','edge_simulation']:
                        row=db.execute('SELECT n.last FROM edge_bindings b JOIN edge_nodes n ON n.id=b.node WHERE b.device=?',(v['id'],)).fetchone()
                        v['online']=bool(row and time.time()-row[0]<20)
            return values

    def commands(self, limit=100):
        with self.connect() as db:
            return [json.loads(r['body']) for r in db.execute('SELECT body FROM home_commands ORDER BY created DESC,rowid DESC LIMIT ?', (limit,))]

    def schedules(self):
        with self.connect() as db:
            return [json.loads(r['body']) for r in db.execute('SELECT body FROM home_schedules ORDER BY due DESC LIMIT 200')]

    def _save_command(self, db, value):
        db.execute('INSERT INTO home_commands VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body',
                   (value['id'], value['actor'], value['created_at'], json.dumps(value)))

    def _device(self, db, ident, action):
        row = db.execute('SELECT body FROM home_devices WHERE id=?', (ident,)).fetchone()
        if not row:
            raise HomeError('Unknown device. No action was performed.')
        device = json.loads(row['body'])
        if action not in device['capabilities']:
            raise HomeError('Action is not permitted for this device.')
        if device['mode'] != 'simulation' and not (device['mode'] in ['hardware','edge_simulation'] and hasattr(self,'edge')):
            raise HomeError('Physical actuation is not commissioned. No physical command was sent.')
        if ident in ('living-ac','living-door','living-lock'):
            device={**device,'name':{'living-ac':'Fan','living-door':'Door','living-lock':'Door lock'}[ident],'room':'Prototype'}
        return device

    def command(self, ident, action, request_id, actor, confirm=False):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            existing = db.execute('SELECT body FROM home_commands WHERE id=?', (request_id,)).fetchone()
            if existing:
                old = json.loads(existing['body'])
                if (old['actor'], old['device_id'], old['action']) != (actor, ident, action):
                    raise HomeError('Request ID already used for different content or client.')
                if confirm and old['status'] == 'awaiting_confirmation':
                    if utcnow() > datetime.fromisoformat(old['expires_at']):
                        old['status'] = 'expired'; old['message'] = 'Confirmation expired. Request the action again.'
                    else:
                        self._execute(db, old)
                    self._save_command(db, old)
                return old
            if confirm:
                raise HomeError('Confirmation request not found.')
            device=self._device(db, ident, action)
            value = dict(id=request_id, actor=actor, device_id=ident, action=action, mode=device['mode'],
                         created_at=stamp(), expires_at=(utcnow()+timedelta(seconds=120 if action=='unlock' else 30)).isoformat(),
                         status='understood', state_verified=False, transitions=['understood'])
            if action == 'unlock':
                value.update(status='awaiting_confirmation', message='Confirm unlocking '+device['name']+'. Device mode: '+device['mode']+'. A physical binding may move the model servo.')
                value['transitions'].append('awaiting_confirmation')
            else:
                self._execute(db, value)
            self._save_command(db, value)
            return value

    def _execute(self, db, command):
        device = self._device(db, command['device_id'], command['action'])
        if device['mode'] in ['hardware','edge_simulation']:
            self.edge.enqueue(db,command)
            return
        if not device['online']:
            command.update(status='failed', state_verified=False, message='Device offline. No action performed; no deferred replay.')
            command['transitions'].append('failed')
        else:
            state = {'close':'closed', 'open':'open', 'lock':'locked', 'unlock':'unlocked', 'on':'on', 'off':'off'}[command['action']]
            device.update(state=state, last_update=stamp())
            db.execute('UPDATE home_devices SET body=? WHERE id=?', (json.dumps(device), device['id']))
            command.update(status='state_verified', state_verified=True, state=state,
                           message=f"SIMULATION: {device['name']} is now {state}. No physical actuator was operated.")
            command['transitions'] += ['sent', 'device_acknowledged', 'state_verified']
        command['completed_at'] = stamp()

    def online(self, ident, online):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT body FROM home_devices WHERE id=?', (ident,)).fetchone()
            if not row: raise HomeError('Unknown device')
            d = json.loads(row['body']); d.update(online=online, last_update=stamp())
            db.execute('UPDATE home_devices SET body=? WHERE id=?', (json.dumps(d), ident))
            return d

    def schedule(self, ident, action, due, request_id, actor):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            self._device(db, ident, action)
            if action == 'unlock': raise HomeError('Unlocking cannot be scheduled. Request an immediate action and confirm it.')
            prior = db.execute('SELECT body FROM home_schedules WHERE id=?', (request_id,)).fetchone()
            if prior:
                old = json.loads(prior['body'])
                if (old['actor'],old['device_id'],old['action'],old['due_at']) != (actor,ident,action,due.isoformat()): raise HomeError('Schedule ID conflict')
                return old
            if due <= utcnow() or due > utcnow()+timedelta(days=365): raise HomeError('Schedule must be in the future, within one year.')
            v = dict(id=request_id, actor=actor, device_id=ident, action=action, due_at=due.isoformat(),
                     status='pending', created_at=stamp(), mode='simulation', grace_seconds=30)
            db.execute('INSERT INTO home_schedules VALUES(?,?,?,?,?)', (request_id,actor,v['due_at'],'pending',json.dumps(v)))
            device=self._device(db,ident,action)
            if device['mode'] in ['hardware','edge_simulation']:
                self.edge.queue_schedule(db,v)
                db.execute('UPDATE home_schedules SET status=?,body=? WHERE id=?',(v['status'],json.dumps(v),request_id))
            return v

    def edit_schedule(self, ident, actor, due=None, cancel=False):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT body FROM home_schedules WHERE id=?', (ident,)).fetchone()
            if not row: raise HomeError('Schedule not found')
            v = json.loads(row['body'])
            # Paired clients share one household; record the editor without losing the creator.
            v['updated_by'] = actor
            v['updated_at'] = stamp()
            if v['status'] not in ['pending','sent']: raise HomeError('Only pending schedules can be changed.')
            if v.get('mode') in ['hardware','edge_simulation']:self.edge.cancel_schedule(db,v)
            if cancel: v.update(status='cancellation_requested' if v.get('mode') in ['hardware','edge_simulation'] else 'cancelled')
            elif due and utcnow() < due <= utcnow()+timedelta(days=365): v.update(due_at=due.isoformat())
            else: raise HomeError('Use a future time within one year.')
            if v.get('mode') in ['hardware','edge_simulation'] and not cancel:self.edge.queue_schedule(db,v)
            db.execute('UPDATE home_schedules SET due=?,status=?,body=? WHERE id=?', (v['due_at'],v['status'],json.dumps(v),ident))
            return v

    def tick(self, now=None):
        """One SQLite transaction owns a due job and its simulated state change.
        Restart/retry cannot double-apply a completed logical command.
        """
        now = now or utcnow()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            rows = db.execute("SELECT body FROM home_schedules WHERE status='pending' AND due<=?", (now.isoformat(),)).fetchall()
            for row in rows:
                v = json.loads(row['body'])
                if (now-datetime.fromisoformat(v['due_at'])).total_seconds() > v['grace_seconds']:
                    v.update(status='expired', message='Deadline missed by more than 30 seconds. Re-arm explicitly.')
                else:
                    cid = 'schedule-'+v['id']
                    old = db.execute('SELECT body FROM home_commands WHERE id=?', (cid,)).fetchone()
                    if old: command = json.loads(old['body'])
                    else:
                        command = dict(id=cid, actor=v['actor'], device_id=v['device_id'], action=v['action'],
                                       mode='simulation', created_at=stamp(), status='queued', transitions=['queued'], state_verified=False,
                                       schedule_id=v['id'])
                        self._execute(db, command); self._save_command(db, command)
                    v.update(status='sent' if command['status']=='queued' else 'completed' if command['state_verified'] else 'failed', command_id=cid, message=command['message'])
                v['finished_at'] = stamp()
                db.execute('UPDATE home_schedules SET status=?,body=? WHERE id=?', (v['status'],json.dumps(v),v['id']))
            return len(rows)

    def chat_history(self, actor):
        with self.connect() as db:
            rows = db.execute('SELECT body FROM home_chat WHERE actor=? ORDER BY created DESC,rowid DESC LIMIT 40', (actor,)).fetchall()
            return [json.loads(r['body']) for r in reversed(rows)]

    def save_chat(self, actor, request_id, value):
        with self.connect() as db:
            db.execute('INSERT INTO home_chat VALUES(?,?,?,?)', (request_id,actor,stamp(),json.dumps(value,ensure_ascii=False)))
            cfg = self.ai_settings()
            cutoff = (utcnow()-timedelta(days=cfg['chat_retention_days'])).isoformat()
            db.execute('DELETE FROM home_chat WHERE created<?', (cutoff,))

    def prune_chat(self):
        cutoff = (utcnow()-timedelta(days=self.ai_settings()['chat_retention_days'])).isoformat()
        with self.connect() as db:
            db.execute('DELETE FROM home_chat WHERE created<?', (cutoff,))

    def ai_settings(self, value=None):
        defaults = dict(model='qwen3:4b', num_gpu=20, num_ctx=2048, enabled=True, chat_retention_days=30)
        with self.connect() as db:
            if value is not None:
                db.execute('INSERT INTO home_settings VALUES(1,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body', (json.dumps(value),))
            row = db.execute('SELECT body FROM home_settings WHERE id=1').fetchone()
            return {**defaults, **(json.loads(row['body']) if row else {})}
