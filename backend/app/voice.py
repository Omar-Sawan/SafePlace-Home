"""Authenticated, bounded local transcription. Recordings are temporary, never commands."""
import os
import asyncio, base64, binascii, io, json, math, struct, tempfile, wave
from pathlib import Path
from .command_text import prepare_request
from fastapi import Depends, HTTPException, Request

MAX_BYTES=700000

def validate_audio(encoded):
    try:
        if not isinstance(encoded,str) or len(encoded)>940000: raise ValueError()
        raw=base64.b64decode(encoded,validate=True)
        if len(raw)>MAX_BYTES: raise ValueError()
        with wave.open(io.BytesIO(raw),'rb') as w:
            if (w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getcomptype())!=(1,2,16000,'NONE'): raise ValueError()
            n=w.getnframes()
            if not 4000<=n<=320000: raise ValueError()
            pcm=w.readframes(n)
            if len(pcm)!=n*2: raise ValueError()
        values=struct.unpack('<'+'h'*(len(pcm)//2),pcm)
        if math.sqrt(sum(v*v for v in values)/len(values))<60:
            raise HTTPException(422,'Recording is silent or too quiet. Please try again.')
        return raw
    except HTTPException: raise
    except (ValueError,TypeError,binascii.Error,wave.Error,EOFError,struct.error):
        raise HTTPException(422,'Use a mono 16 kHz PCM16 WAV recording between 0.25 and 20 seconds.')

class VoiceService:
    def __init__(self,root):
        self.folder=Path(root)/'voice-runtime'
        self.exe=self.folder/('Release/whisper-cli.exe' if os.name=='nt' else 'bin/whisper-cli')
        self.model=self.folder/'ggml-small-q5_1.bin'
        self.busy=asyncio.Lock();self.timeout_seconds=120
    def ready(self):return self.exe.is_file() and self.model.is_file()
    async def transcribe(self,raw,language):
        if not self.ready(): raise HTTPException(503,'Local Whisper runtime/model missing. Use the Windows or Complete package.')
        if self.busy.locked():raise HTTPException(429,'Voice recognition is busy. Try again shortly.')
        async with self.busy:
            with tempfile.TemporaryDirectory(prefix='safeplace-voice-') as td:
                folder=Path(td); wav=folder/'input.wav'; out=folder/'result'
                wav.write_bytes(raw)
                try:
                    proc=await asyncio.create_subprocess_exec(str(self.exe),'-m',str(self.model),'-f',str(wav),'-l',language,'-ojf','-of',str(out),'-np','-nt','-ng','-t','4','-bs','5','-bo','5','-tp','0','--prompt',('مروحة، تكييف، باب، قفل، نور، حرارة، رطوبة، غاز، دقائق، ثواني.' if language=='ar' else 'SafePlace, fan, air conditioner, door, lock, light, temperature, humidity, gas, minutes, seconds.' if language=='en' else 'SafePlace, fan, door, temperature. مروحة، تكييف، باب، حرارة، غاز.'),stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
                except OSError:
                    raise HTTPException(503,'Speech engine could not start. Check Windows x64 runtime dependencies; see docs/VOICE_ASSISTANT.md.')
                try:
                    await asyncio.wait_for(proc.wait(),self.timeout_seconds)
                except (asyncio.TimeoutError,asyncio.CancelledError) as e:
                    if proc.returncode is None:proc.kill()
                    await proc.wait()
                    if isinstance(e,asyncio.CancelledError):raise
                    raise HTTPException(504,'Voice recognition timed out. Try a shorter phrase.')
                result=out.with_suffix('.json')
                if proc.returncode or not result.is_file():raise HTTPException(503,'Local speech recognition failed. Check the voice runtime installation.')
                try:
                    value=json.loads(result.read_text(encoding='utf-8'))
                    if not isinstance(value,dict) or not isinstance(value.get('transcription'),list):raise ValueError()
                except (OSError,ValueError):raise HTTPException(503,'Speech engine returned an invalid result. Try again.')
                text=' '.join(s.get('text','').strip() for s in value.get('transcription',[])).strip()
                if not text or text.startswith('['):raise HTTPException(422,'No clear speech detected. Please try again.')
                if len(text)>1500:raise HTTPException(422,'Transcript too long. Use one short request.')
                # Token probabilities are a rejection heuristic, not calibrated confidence.
                probabilities=[tok['p'] for segment in value['transcription'] for tok in segment.get('tokens',[])
                               if isinstance(tok.get('p'),(int,float)) and 0<=tok['p']<=1
                               and not str(tok.get('text','')).strip().startswith('[')]
                if len(probabilities)>=3 and sum(probabilities)/len(probabilities)<0.40:
                    raise HTTPException(422,'Speech was unclear. Move closer to the microphone and repeat one short request.')
                prepared=prepare_request(text)
                return {'text':prepared.text,'original_text':text,'corrections':prepared.corrections,'language':value.get('result',{}).get('language',language),'review_required':True,'engine':'whisper.cpp · small-q5_1 · CPU'}

def attach_voice(app,root,auth):
    service=VoiceService(root);app.state.voice=service
    @app.get('/api/voice/status')
    async def status(actor=Depends(auth)):
        return {'ready':service.ready(),'busy':service.busy.locked(),'max_seconds':20,'languages':['auto','en','ar'],'local':True,'recognition_profile':'speech-v2','decoding_beam_size':5,'bounded_spelling_correction':True}
    @app.post('/api/voice/transcribe')
    async def transcribe(request:Request,actor=Depends(auth)):
        chunks=[];size=0
        async for chunk in request.stream():
            size+=len(chunk)
            if size>950000:raise HTTPException(413,'Recording too large. Maximum 20 seconds.')
            chunks.append(chunk)
        try:
            data=json.loads(b''.join(chunks))
            if not isinstance(data,dict) or set(data)-{'audio','language'}:raise ValueError()
            language=data.get('language','auto')
            if language not in ('auto','en','ar'):raise ValueError()
        except (ValueError,UnicodeDecodeError):raise HTTPException(422,'Invalid voice request.')
        raw=validate_audio(data.get('audio'))
        return await service.transcribe(raw,language)
