/** Normalize quiet speech without amplifying silence or trimming command words. */
export function audioLevel(samples:Float32Array){let energy=0,clipped=0;for(const x of samples){energy+=x*x;if(Math.abs(x)>=.98)clipped++;}return {rms:Math.sqrt(energy/Math.max(1,samples.length)),clipped:clipped/Math.max(1,samples.length)};}
export function captureConstraints(deviceId:string):MediaTrackConstraints{return {channelCount:{ideal:1},echoCancellation:true,noiseSuppression:true,autoGainControl:true,...(deviceId?{deviceId:{exact:deviceId}}:{})};}
export function encodeVoiceWav(chunks:Float32Array[],rate:number):ArrayBuffer{
 if(!Number.isFinite(rate)||rate<16000)throw Error('Microphone sample rate is unsupported.');
 const length=chunks.reduce((n,c)=>n+c.length,0);
 if(length/rate<.25)throw Error('Recording is too short. Say one complete request.');
 if(length/rate>20.01)throw Error('Recording is too long. Keep it under 20 seconds.');
 const samples=new Float32Array(length);let at=0;for(const c of chunks){samples.set(c,at);at+=c.length;}
 const level=audioLevel(samples);
 if(level.rms<.002)throw Error('The microphone is too quiet. Move closer or select another input.');
 if(level.clipped>.2)throw Error('Recording is distorted. Move away from the microphone and repeat.');
 const gain=Math.min(3,Math.max(1,.09/level.rms)),count=Math.floor(length*16000/rate);
 const buf=new ArrayBuffer(44+count*2),v=new DataView(buf);const str=(o:number,t:string)=>{for(let i=0;i<t.length;i++)v.setUint8(o+i,t.charCodeAt(i));};
 str(0,'RIFF');v.setUint32(4,36+count*2,true);str(8,'WAVE');str(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,16000,true);v.setUint32(28,32000,true);v.setUint16(32,2,true);v.setUint16(34,16,true);str(36,'data');v.setUint32(40,count*2,true);
 for(let i=0;i<count;i++){const pos=i*rate/16000,a=Math.floor(pos),f=pos-a;const x=Math.max(-1,Math.min(1,(samples[a]*(1-f)+samples[Math.min(a+1,length-1)]*f)*gain));v.setInt16(44+i*2,x<0?x*32768:x*32767,true);}
 return buf;
}
