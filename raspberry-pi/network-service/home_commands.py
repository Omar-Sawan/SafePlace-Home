"""Separate authenticated HTTP actuation FOUNDATION, with simulated devices only.

Run from project root: python raspberry-pi/network-service/home_commands.py
No GPIO or hardware actuators are enabled. The original sensor bridge is unchanged.
"""
import hmac
import os
import sys
from pathlib import Path
from datetime import datetime, timezone
from fastapi import FastAPI, Header, HTTPException
import uvicorn

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.app.storage import Store
from backend.app.home_store import HomeStore, HomeError
from backend.app.home_routes import Command


class PiCommand(Command):
    expires_at: datetime


def create_command_app(root=ROOT, token=None):
    secret = token or os.environ.get('SAFEPLACE_COMMAND_TOKEN','')
    if len(secret) < 24:
        raise RuntimeError('Set a separate SAFEPLACE_COMMAND_TOKEN of at least 24 characters.')
    db=Store(Path(root)/'data/pi-command-simulation.sqlite3')
    store=HomeStore(db.path)
    app=FastAPI(title='SafePlace separate simulated command service')
    def auth(authorization):
        if not hmac.compare_digest(authorization or '', 'Bearer '+secret):
            raise HTTPException(401,'Command service authentication required')

    @app.get('/health')
    def health():return {'mode':'simulation','physical_actuation_enabled':False}

    @app.get('/devices')
    def devices(authorization: str = Header(default='')):
        auth(authorization);return store.devices()

    @app.post('/commands')
    def command(body:PiCommand,authorization: str = Header(default='')):
        auth(authorization)
        if body.expires_at.tzinfo is None or body.expires_at <= datetime.now(timezone.utc):
            raise HTTPException(409,'Command expired or missing timezone')
        # Remote unlocking requires an eventual physical commissioning/confirmation
        # design; this foundation deliberately rejects it rather than inventing one.
        if body.action=='unlock':raise HTTPException(409,'Remote unlocking is not commissioned')
        try:return store.command(body.device_id,body.action,body.request_id,'pi-command-client')
        except HomeError as e:raise HTTPException(409,str(e))
    return app


if __name__=='__main__':
    uvicorn.run(create_command_app(),host=os.environ.get('SAFEPLACE_COMMAND_BIND','0.0.0.0'),port=8082)
