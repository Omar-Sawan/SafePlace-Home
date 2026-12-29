import React, {useEffect, useRef, useState} from 'react';
import './home.css';
import {ActionFeedback,useActionFeedback} from './NotificationToast';
import {noticeForResponse,errorNotice} from './actionFeedback';
import {VoiceInput} from './VoiceInput';
import {EdgePanel} from './EdgePanel';
type Api=(path:string,body?:any,method?:string)=>Promise<any>;
const when=(v:string)=>new Date(v).toLocaleString();
const id=()=>crypto.randomUUID();
const deviceLabel=(value:string)=>value==='living-ac'?'Fan':['living-door','living-lock'].includes(value)?'Door':value;

export function HomeAssistant({page,api}:{page:string,api:Api}) {
 const [state,setState]=useState<any>({devices:[],schedules:[],commands:[],rooms:[]});
 const [ai,setAi]=useState<any>({});const [chat,setChat]=useState<any[]>([]);
 const [text,setText]=useState('');const [busy,setBusy]=useState(false);const [error,setError]=useState('');
 const [device,setDevice]=useState('living-ac');
 const [action,setAction]=useState('off');const [delay,setDelay]=useState(15);const [units,setUnits]=useState(60);
 const [voiceBusy,setVoiceBusy]=useState(false);
 const feedback=useActionFeedback(),flight=useRef(false),tracked=useRef<string|null>(null),chatPane=useRef<HTMLElement|null>(null);
 const [retry,setRetry]=useState<{id:string,message:string}|null>(null);
 const load=async()=>{try {const next=await api('home/state');setState({...next,devices:next.prototype_devices||next.devices,rooms:next.prototype_devices?['Prototype']:next.rooms});return true;}catch(e){setError(String(e));return false;}};
 useEffect(()=>{void load();const timer=setInterval(load,2000);return()=>clearInterval(timer);},[]);
 useEffect(()=>{api('home/chat').then(setChat).catch(e=>setError(String(e)));void refreshAI();const timer=setInterval(refreshAI,15000);return()=>clearInterval(timer);},[]);
 async function refreshAI(){try {setAi(await api('home/ai'));}catch(e){setError(String(e));}}
 async function run(path:string,body:any,method='POST'){
  if(flight.current)return null;
  flight.current=true;setBusy(true);setError('');
  feedback.notify({tone:'pending',title:'Sending request',message:'Please wait for the server response…'});
  try {const result=await api('home/'+path,body,method);feedback.notify(noticeForResponse(result,path==='ai'?'AI settings saved':'Request completed'));
   const receipt=result?.result||result;if(['queued','sent','pending'].includes(receipt?.status)&&receipt?.id)tracked.current=receipt.id;
   await load();return result;
  }catch(e){setError(String(e));feedback.notify(errorNotice(e));return null;}finally {flight.current=false;setBusy(false);}
 }
 async function send(voiceText?:string){
  const message=typeof voiceText==='string'?voiceText.trim():text.trim();
  if(!message||busy)return null;
  const request=retry?.message===message?retry:{id:id(),message};setRetry(request);
  const result=await run('chat',{request_id:request.id,message:request.message});
  if(result){setChat(old=>old.some(c=>c.id===result.id)?old:[...old,result]);setText('');setRetry(null);void refreshAI();}
  return result;
 }
 useEffect(()=>{if(chatPane.current)chatPane.current.scrollTop=chatPane.current.scrollHeight;},[chat.length]);
 useEffect(()=>{if(!tracked.current)return;const row=[...(state.commands||[]),...(state.schedules||[])].find((v:any)=>v.id===tracked.current);if(row&&['acknowledged','failed','expired','completed','cancelled','state_verified'].includes(row.status)){tracked.current=null;feedback.notify(noticeForResponse(row));}},[state.commands,state.schedules,feedback.notify]);
 const latestReceipt=(c:any)=>state.commands.find((v:any)=>v.id===c.result?.id)||c.result;
 const selected=state.devices.find((d:any)=>d.id===device);
 const pending=state.schedules.filter((s:any)=>(s.status==='pending'||s.status==='sent'));
 return <div className="home-assistant">
  <ActionFeedback notice={feedback.notice} onDismiss={feedback.dismiss}/>
  <div className="home-disclosure"><b>CHECK EACH DEVICE MODE</b><span>Unbound devices are simulated. The prototype has one fan and one servo door. Commissioned Pi outputs report acknowledgments, without physical position/speed verification.</span></div>
  {error&&<div role="alert" className="home-error">{error}<button onClick={()=>setError('')}>Dismiss</button></div>}
  <div className="home-summary"><span>{state.devices.length} devices</span><span>{pending.length} pending schedules</span><span>{state.devices.filter((d:any)=>!d.online).length} offline</span><span>Shared local home · {state.timezone||'Africa/Cairo'}</span></div>
  {page==='Home Assistant'&&<>
   <section className="card home-ai"><div><h3>SafePlace Home Assistant</h3><p>Ask about your home, control a registered device or set a timer.</p></div><span className={'pill '+(ai.available?'normal':'warning')}>{ai.available?'Local AI ready':'Command shortcuts / AI unavailable'}</span></section>
   <VoiceInput api={api} onText={setText} onCommand={send} onBusyChange={setVoiceBusy} onNotice={feedback.notify} disabled={busy}/>
   <form className="home-composer" onSubmit={e=>{e.preventDefault();void send();}}><label className="sr-only" htmlFor="home-message">Message your home assistant</label><input id="home-message" dir="auto" maxLength={1500} disabled={voiceBusy} placeholder="Ask your home... / اكتب طلبك" value={text} onChange={e=>setText(e.target.value)} /><button className="primary" disabled={busy||voiceBusy||!text.trim()}>{busy?'Processing…':'Send'}</button></form>
   <div className="home-suggestions">{['Open the fan','Close the fan','Open the door','Close the door','Turn off the fan after 15 minutes','What is the gas reading?','What is the temperature?'].map(s=><button key={s} onClick={()=>setText(s)}>{s}</button>)}</div>
   <section className="card home-chat" ref={chatPane} aria-label="Home assistant conversation">
    {!chat.length&&<div className="home-empty"><h2>Your home, one conversation away</h2><p>Try “Open the fan” or “Close the door”.</p></div>}
    {chat.map(c=><article key={c.id} className="home-chat-turn"><div className="home-user" dir="auto">{c.user}</div><div className="home-answer" dir="auto"><small>{c.engine==='local_ai'?'Local AI interpretation':c.engine==='validation_guard'?'Device validation':'Offline command shortcut'} · {c.status}</small>{c.corrections?.length>0&&<div className="home-correction" dir="auto"><small>Spelling corrected / تم تصحيح الكتابة</small><p>{c.interpreted_text}</p></div>}<p>{c.reply}</p>{latestReceipt(c)?.status==='state_verified'&&c.status==='awaiting_confirmation'&&<p>{latestReceipt(c).message}</p>}
      {latestReceipt(c)?.status==='awaiting_confirmation'&&<button disabled={busy} onClick={()=>run('commands/'+c.result.id+'/confirm',{})}>Confirm unlock (check device mode)</button>}
      {c.result?.id&&<code>Reference: {c.result.id}</code>}
      {c.result&&Object.keys(c.result).length>0&&<details><summary>Execution details</summary><pre>{JSON.stringify(c.result,null,2)}</pre></details>}</div></article>)}
   </section>
   <details className="card home-runtime"><summary>Local AI settings</summary><p>Ollama runs on the laptop at localhost. Model weights are a separate offline download. No RAG or cloud API is required.</p>
    <label>Model<select value={ai.model||'qwen3:4b'} onChange={e=>setAi({...ai,model:e.target.value})}><option>qwen3:4b</option><option disabled>qwen3:1.7b (not included)</option></select></label>
    <label>Compute profile<select value={ai.num_gpu===0?'cpu':'hybrid'} onChange={e=>setAi({...ai,num_gpu:e.target.value==='cpu'?0:20})}><option value="hybrid">4 GB budget · partial GPU (20 layers)</option><option value="cpu">CPU only · no GPU allocation</option></select></label>
    <label><input type="checkbox" checked={ai.enabled??true} onChange={e=>setAi({...ai,enabled:e.target.checked})}/> Enable local AI</label>
    <label>Chat retention days<input type="number" min={1} max={365} value={ai.chat_retention_days||30} onChange={e=>setAi({...ai,chat_retention_days:Number(e.target.value)})}/></label>
    <button disabled={busy} onClick={async()=>{await run('ai',{model:ai.model||'qwen3:4b',num_gpu:ai.num_gpu??20,num_ctx:2048,enabled:ai.enabled??true,chat_retention_days:ai.chat_retention_days||30},'PUT');void refreshAI();}}>Save AI settings</button> <button disabled={busy} onClick={async()=>{try{const next=await api('home/ai');setAi(next);feedback.notify({tone:next.available?'success':'warning',title:next.available?'Local AI is ready':'Local AI unavailable',message:next.available?'The local model is available.':'Command shortcuts may still work. Check the runtime settings.'});}catch(e){feedback.notify(errorNotice(e));}}}>Check runtime</button><p>{ai.state} · {ai.last_error}</p><small>Check GPU memory during operation; use CPU mode if total use approaches 4 GB. This limit is not inferred from download size.</small>
   </details>
  </>}
  {page==='Home Assistant'&&<EdgePanel edge={state.edge} api={api} reload={load} notify={feedback.notify}/>}
  {page==='Devices'&&<><div className="toolbar"><button disabled={busy} onClick={async()=>{const ok=await load();feedback.notify(ok?{tone:'info',title:'Devices refreshed',message:'The latest server state is displayed.'}:{tone:'error',title:'Refresh failed',message:'Check the host connection and try again.'});}}>Refresh devices</button></div>
   <div className="home-devices">{state.devices.map((d:any)=><section className="card home-device" key={d.id}><div><span className="pill simulation">{d.mode}</span><span className={'pill '+(d.online?'normal':'warning')}>{d.online?'Online':'Offline'}</span></div><h2>{d.name}</h2><p>{d.kind==='fan'?'ON/OFF fan':'Servo door'}</p><strong>{d.state}</strong><div className="home-actions">{d.capabilities.map((a:string)=><button key={a} disabled={busy||!d.online} onClick={()=>run('commands',{device_id:d.id,action:a,request_id:id()})}>{a}</button>)}</div>
    <label><input type="checkbox" checked={d.online} onChange={e=>run('devices/'+d.id+'/online',{online:e.target.checked})}/> Simulated connection online</label><small>Last update {when(d.last_update)}</small></section>)}</div>
   {state.commands.filter((c:any)=>c.status==='awaiting_confirmation'&&c.can_confirm).map((c:any)=><section className="card" key={c.id}><p>{c.message}</p><button disabled={busy} onClick={()=>run('commands/'+c.id+'/confirm',{})}>Confirm unlock</button></section>)}
   <section className="card"><h3>Existing physical sensors</h3><p>Gas, shaking and tilt remain in the existing monitoring pages. No home-control button changes safety alarm outputs or thresholds.</p></section>
  </>}
  {page==='Schedules'&&<><section className="card"><h2>Create a device action</h2><div className="home-schedule-form"><label>Device<select value={device} onChange={e=>{setDevice(e.target.value);setAction(state.devices.find((d:any)=>d.id===e.target.value).capabilities[0]);}}>{state.devices.map((d:any)=><option value={d.id} key={d.id}>{d.name}</option>)}</select></label><label>Action<select value={action} onChange={e=>setAction(e.target.value)}>{(selected?.capabilities||['off']).filter((a:string)=>a!=='unlock').map((a:string)=><option key={a}>{a}</option>)}</select></label><label>After<input type="number" min={1} max={525600} value={delay} onChange={e=>setDelay(Number(e.target.value))}/></label><label>Unit<select value={units} onChange={e=>setUnits(Number(e.target.value))}><option value={60}>minutes</option><option value={1}>seconds (demo)</option></select></label><button disabled={busy||delay<=0||action==='unlock'} onClick={()=>run('schedules',{request_id:id(),device_id:device,action,due_at:new Date(Date.now()+delay*units*1000).toISOString()})}>Save schedule</button></div><p>Simulation timers need the laptop. Pi timers run locally after Pi acceptance. Actions more than 30 seconds late expire. Unlocking cannot be scheduled.</p></section>
   {state.schedules.map((s:any)=><section className="card" key={s.id}><b>{deviceLabel(s.device_id)} → {s.action}</b><p>{s.mode} · {s.status} · {when(s.due_at)}</p>{(s.status==='pending'||s.status==='sent')&&<><p>Due in {Math.max(0,Math.ceil((Date.parse(s.due_at)-Date.now())/1000))} seconds</p><button disabled={busy} onClick={()=>run('schedules/'+s.id,{cancel:true},'PATCH')}>Cancel</button> <button disabled={busy} onClick={()=>{const v=window.prompt('Run after how many minutes?','15');if(v&&Number(v)>0)void run('schedules/'+s.id,{due_at:new Date(Date.now()+Number(v)*60000).toISOString()},'PATCH');}}>Reschedule</button></>}<p>{s.message}</p><small>Reference: {s.id}</small></section>)}{!state.schedules.length&&<p>No schedules yet.</p>}
  </>}
  {page==='Command history'&&<section className="card"><h2>Command receipts</h2><p>State verified here means a simulated state was saved. It is not evidence of physical movement.</p>{state.commands.map((c:any)=><details key={c.id} className="home-command"><summary>{deviceLabel(c.device_id)} → {c.action} · {c.status} · {when(c.created_at)}</summary><p>{c.message}</p><p>Transitions: {c.transitions?.join(' → ')}</p><code>{c.id}</code><p>Client: {c.actor.slice(0,12)}…</p></details>)}{!state.commands.length&&<p>No commands yet.</p>}</section>}
 </div>;
}
