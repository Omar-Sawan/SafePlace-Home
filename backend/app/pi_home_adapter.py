"""Bounded authenticated HTTP adapter for the optional simulated Pi service.
It is not silently attached to physical devices; hardware commissioning is absent.
"""
import asyncio
import httpx


class PiHomeAdapter:
    def __init__(self, url, token):
        self.url=url.rstrip('/');self.token=token

    async def execute(self, command, expires_at):
        from .home_store import utcnow
        from datetime import datetime
        for attempt in range(2):
            if utcnow()>datetime.fromisoformat(expires_at):
                return {'status':'expired','state_verified':False}
            try:
                async with httpx.AsyncClient(timeout=3,trust_env=False,follow_redirects=False) as client:
                    result=await client.post(self.url+'/commands',json={**command,'expires_at':expires_at},headers={'Authorization':'Bearer '+self.token})
                    result.raise_for_status()
                    receipt=result.json()
                    # A service receipt must retain the simulation/verification labels.
                    if receipt.get('mode')!='simulation':
                        return {'status':'unknown','state_verified':False,'message':'Physical adapter is not commissioned'}
                    return receipt
            except httpx.HTTPStatusError:
                return {'status':'failed','state_verified':False,'message':'Pi rejected the command'}
            except httpx.RequestError:
                if attempt==0:await asyncio.sleep(.25)
        return {'status':'unknown','state_verified':False,'message':'No receipt. Check state before a new command; do not assume success.'}
