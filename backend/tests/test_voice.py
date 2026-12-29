"""Voice never executes commands; malformed/untrusted/silent input is rejected first."""
import base64,io,wave,struct,json,asyncio
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from backend.app.main import create_app
from backend.app.voice import validate_audio,VoiceService

def wav(level=1000,rate=16000,seconds=1):
    b=io.BytesIO()
    with wave.open(b,'wb') as w:
        w.setparams((1,2,rate,0,'NONE','not compressed'))
        w.writeframes(struct.pack('<h',level)*int(rate*seconds))
    return base64.b64encode(b.getvalue()).decode()

@pytest.fixture
def voice(tmp_path):
    app=create_app(tmp_path)
    with TestClient(app) as c:
        token=c.post('/api/pair',json={'code':app.state.runtime.pair_code}).json()['token']
        c.headers['Authorization']='Bearer '+token
        yield c,app

def test_voice_auth(tmp_path):
    with TestClient(create_app(tmp_path)) as c:
        assert c.get('/api/voice/status').status_code==401
        assert c.post('/api/voice/transcribe',json={}).status_code==401

def test_voice_bounds_and_silence(voice):
    c,app=voice
    for body in [{},[],{'audio':'bad'},{'audio':wav(0)},{'audio':wav(rate=8000)},{'audio':wav(seconds=21)},{'audio':wav(),'language':'shell'},{'audio':wav(),'command':'on'}]:
        assert c.post('/api/voice/transcribe',json=body).status_code==422
    assert c.post('/api/voice/transcribe',content=b'x'*950001).status_code==413
    assert c.get('/api/voice/status').json()['ready'] is False
    assert c.post('/api/voice/transcribe',json={'audio':wav()}).status_code==503

def test_voice_only_returns_reviewable_text(voice):
    c,app=voice
    before=c.get('/api/home/state').json()['commands']
    async def fake(raw,language):
        assert raw[:4]==b'RIFF' and language=='ar'
        return {'text':'اقفل باب الصالة','review_required':True}
    app.state.voice.transcribe=fake
    result=c.post('/api/voice/transcribe',json={'audio':wav(),'language':'ar'})
    assert result.status_code==200 and result.json()['review_required']
    assert c.get('/api/home/state').json()['commands']==before

def test_busy_service(voice):
    c,app=voice;s=app.state.voice
    s.ready=lambda:True
    async def check():
        await s.busy.acquire()
        try:
            with pytest.raises(HTTPException) as e:await s.transcribe(b'','en')
            assert e.value.status_code==429
        finally:s.busy.release()
    asyncio.run(check())


def test_cli_cpu_arguments_and_temporary_cleanup(tmp_path,monkeypatch):
    from pathlib import Path
    from backend.app import voice as module
    service=VoiceService(tmp_path);service.ready=lambda:True
    seen=[]
    class Proc:
        returncode=0
        async def wait(self):return 0
    async def launch(*args,**kw):
        assert '-ng' in args and '-l' in args and args[args.index('-l')+1]=='ar'
        assert 'shell' not in kw
        out=Path(args[args.index('-of')+1]);seen.append(out.parent)
        out.with_suffix('.json').write_text(json.dumps({'transcription':[{'text':'اقفل الباب'}],'result':{'language':'ar'}}),encoding='utf-8')
        return Proc()
    monkeypatch.setattr(module.asyncio,'create_subprocess_exec',launch)
    result=asyncio.run(service.transcribe(validate_audio(wav()),'ar'))
    assert result['text']=='اقفل الباب' and result['review_required']
    assert not seen[0].exists()

def test_timeout_kills_engine_and_removes_audio(tmp_path,monkeypatch):
    from pathlib import Path
    from backend.app import voice as module
    service=VoiceService(tmp_path);service.ready=lambda:True;service.timeout_seconds=0.01
    seen=[]
    class Proc:
        returncode=None
        killed=False
        async def wait(self):
            if self.killed:return -9
            await asyncio.sleep(999)
        def kill(self):self.killed=True;self.returncode=-9
    proc=Proc()
    async def launch(*args,**kw):
        seen.append(Path(args[args.index('-f')+1]).parent)
        return proc
    monkeypatch.setattr(module.asyncio,'create_subprocess_exec',launch)
    with pytest.raises(HTTPException) as e:asyncio.run(service.transcribe(validate_audio(wav()),'en'))
    assert e.value.status_code==504 and proc.killed
    assert not seen[0].exists() and not service.busy.locked()
