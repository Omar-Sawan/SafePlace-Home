import {test} from 'node:test';
import assert from 'node:assert/strict';
import {encodeVoiceWav,audioLevel,captureConstraints} from '../src/voiceAudio.ts';
const tone=(rate,amp=.04)=>Float32Array.from({length:rate},(_,i)=>Math.sin(2*Math.PI*440*i/rate)*amp);
test('selected microphone is exact and capture requests speech processing',()=>{const c=captureConstraints('usb-mic');assert.deepEqual(c.deviceId,{exact:'usb-mic'});assert.equal(c.autoGainControl,true);assert.equal(c.echoCancellation,true);assert.equal(c.noiseSuppression,true);assert.equal(captureConstraints('').deviceId,undefined);});
test('encoder resamples full phrase and produces bounded mono PCM16',()=>{const b=encodeVoiceWav([tone(48000)],48000),v=new DataView(b);assert.equal(b.byteLength,32044);assert.equal(v.getUint32(24,true),16000);assert.equal(v.getUint16(22,true),1);assert.ok(v.getInt16(44+80,true)!==0);});
test('silence, short recording and severe clipping cannot be submitted',()=>{assert.throws(()=>encodeVoiceWav([new Float32Array(16000)],16000),/quiet/);assert.throws(()=>encodeVoiceWav([tone(16000).slice(0,100)],16000),/short/);assert.throws(()=>encodeVoiceWav([new Float32Array(16000).fill(1)],16000),/distorted/);});
test('level meter distinguishes a quiet signal and clipping',()=>{assert.equal(audioLevel(new Float32Array(100)).rms,0);assert.equal(audioLevel(new Float32Array(100).fill(1)).clipped,1);});
