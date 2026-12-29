import React,{useRef,useState} from 'react';
import {LoaderCircle} from 'lucide-react';
import {noticeForResponse,errorNotice,type ActionNotice} from './actionFeedback';
type Api=(path:string,body?:any,method?:string)=>Promise<any>;
export function EdgePanel({edge,api,reload,notify}:{edge:any;api:Api;reload:()=>Promise<unknown>;notify:(notice:ActionNotice)=>void}){
 const [node,setNode]=useState('safeplace-pi'),[token,setToken]=useState(''),[error,setError]=useState(''),[pending,setPending]=useState('');
 const flight=useRef(false);
 async function run(path:string,body:any,method='POST',label='Changes saved'){
  if(flight.current)return null;flight.current=true;setError('');setPending(path);
  notify({tone:'pending',title:'Sending request',message:'Please wait for the server response…'});
  try{const value=await api('edge/'+path,body,method);const notice=noticeForResponse(value,label);
   if(notice.tone==='success'&&(path.startsWith('rules/')||path.startsWith('tags/')))notice.message='Saved on the host. The policy syncs to the Pi on its next connection.';
   notify(notice);await reload();return value;
  }catch(e){setError(String(e));notify(errorNotice(e));return null;}finally{flight.current=false;setPending('');}
 }
 const waiting=(path:string)=>pending===path;
 return <section className="card edge-panel" aria-busy={!!pending} aria-label="Raspberry Pi settings">
  <div className="edge-panel-heading"><div><h3>Raspberry Pi and environment</h3><p>Sensor readings, local cooling and device setup</p></div><span className="pill info">Pi workspace</span></div>
  {error&&<p role="alert" className="edge-error">{error}</p>}
  <details className="edge-detail"><summary>Register a Raspberry Pi</summary><div className="edge-detail-body"><label>Node ID<input value={node} onChange={e=>setNode(e.target.value)} disabled={!!pending}/></label><div className="home-actions"><button disabled={!!pending||!node.trim()} onClick={async()=>{const value=await run('enroll',{node_id:node},'POST','Pi registered');if(value)setToken(value.token);}}>{waiting('enroll')?<LoaderCircle size={16} className="ui-spin"/>:null}Generate Pi token</button></div>{token&&<div className="edge-token"><p>Copy this once into the Pi configuration. Keep it private.</p><code>{token}</code><button onClick={()=>setToken('')}>Hide token</button></div>}</div></details>
  {!(edge?.nodes||[]).length&&<p className="edge-empty">No Pi registered. Existing home devices remain simulated.</p>}
  {(edge?.nodes||[]).map((n:any)=><article className="edge-node" key={n.node_id}>
   <div className="edge-node-heading"><h4>{n.node_id}</h4><span className={'pill '+(n.online?'normal':'warning')}>{n.online?'Online':'Offline / stale'}</span><span className="edge-mode">{n.mode||'Not connected'}</span></div>
   <p>{n.clothing}</p><p className="edge-timestamp">Received: {n.last_received?new Date(n.last_received*1000).toLocaleString():'Never'}</p>
   <dl className="edge-readings">{Object.entries(n.sensors||{}).filter(([key])=>!['fan_rpm','fan_spinning'].includes(key)).map(([key,value])=><div key={key}><dt>{key.replaceAll('_',' ')}</dt><dd>{n.online&&value!=null?String(value):'Unavailable / stale'}</dd></div>)}</dl>
   {n.diagnostics&&<p className="edge-diagnostics">{n.diagnostics}</p>}
   <p className="edge-output-state">Fan: <b>{n.outputs?.fan?.state||'unknown'}</b><span>Servo: <b>{n.outputs?.servo?.state||'unknown'}</b></span><small>ON/OFF only. Fan rotation is not measured.</small></p>
   {n.mode==='hardware'&&<div className="home-actions"><button disabled={!!pending} onClick={()=>run('source/'+n.node_id,{},'POST','Monitoring source selected')}>Use this Pi for legacy gas / vibration monitoring</button></div>}
   <form className="edge-rule-form" onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget);void run('rules/'+n.node_id,{...n.rule,enabled:f.get('enabled')==='on',on_c:Number(f.get('on')),off_c:Number(f.get('off')),motion_armed:f.get('armed')==='on',require_motion:f.get('presence')==='on',vacancy_off:f.get('vacancy')==='on',motion_hold_s:Number(f.get('motionhold'))},'PUT','Cooling rule saved');}}>
    <h4>Local cooling rule</h4>
    <label className="home-toggle"><input type="checkbox" name="enabled" defaultChecked={n.rule?.enabled} disabled={!!pending}/><span>Enable approved automatic fan cooling</span></label>
    <div className="edge-fields"><label>ON above °C<input type="number" name="on" min="1" max="50" defaultValue={n.rule?.on_c??28} disabled={!!pending}/></label><label>OFF below °C<input type="number" name="off" min="0" max="49" defaultValue={n.rule?.off_c??26} disabled={!!pending}/></label></div>
    <div className="edge-switches"><label className="home-toggle"><input type="checkbox" name="armed" defaultChecked={n.rule?.motion_armed} disabled={!!pending}/><span>Arm motion notifications</span></label><label className="home-toggle"><input type="checkbox" name="presence" defaultChecked={n.rule?.require_motion} disabled={!!pending}/><span>Start automatic cooling only after recent motion</span></label><label className="home-toggle"><input type="checkbox" name="vacancy" defaultChecked={n.rule?.vacancy_off} disabled={!!pending}/><span>Stop fan after no-motion timeout <small>(not proof of an empty room)</small></span></label></div>
    <label className="edge-timeout">No-motion timeout, seconds<input type="number" min="2" max="86400" name="motionhold" defaultValue={n.rule?.motion_hold_s??300} disabled={!!pending}/></label>
    <div className="home-actions"><button className="primary" disabled={!!pending}>{waiting('rules/'+n.node_id)?<LoaderCircle size={16} className="ui-spin"/>:null}{waiting('rules/'+n.node_id)?'Saving…':'Save rule'}</button><button type="button" disabled={!!pending} onClick={()=>run('resume/'+n.node_id,{},'POST','Resume requested')}>End manual override and resume rule</button></div>
   </form>
   <details className="edge-detail"><summary>Commission one physical output</summary><div className="edge-detail-body"><p>Verify the Pi wiring, driver and power, then explicitly commission its configuration. One servo can serve one mechanism.</p><div className="edge-bindings">{['living-ac','living-door','living-lock'].map(device=><div key={device}><b>{device==='living-ac'?'Fan':device==='living-door'?'Door':'Door lock (alternative servo role)'}</b><div className="home-actions"><button disabled={!!pending} onClick={()=>run('bind',{node_id:n.node_id,device_id:device,output:device==='living-ac'?'fan':'servo',enabled:true},'POST','Device binding updated')}>Bind {device==='living-ac'?'fan':device==='living-door'?'door':'door lock'}</button><button disabled={!!pending} onClick={()=>run('bind',{node_id:n.node_id,device_id:device,output:device==='living-ac'?'fan':'servo',enabled:false},'POST','Device unbound')}>Unbind</button></div></div>)}</div>{n.mode==='simulation'&&<button disabled={!!pending} onClick={()=>run('bind',{node_id:n.node_id,device_id:'living-ac',output:'fan',enabled:true,simulation:true},'POST','Demo fan bound')}>Bind DEMO fan for software testing</button>}</div></details>
   <details className="edge-detail"><summary>RFID access tags</summary><form className="edge-detail-body edge-tag-form" onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget);void run('tags/'+n.node_id+'/'+f.get('tag'),{name:f.get('name'),enabled:f.get('enabled')==='on'},'PUT','Tag policy saved');}}><label>Tag identifier<input name="tag" required pattern="[a-f0-9]{64}" placeholder="SHA256 identifier from access events" disabled={!!pending}/></label><label>Tag name<input name="name" placeholder="A name for this tag" disabled={!!pending}/></label><label className="home-toggle"><input type="checkbox" name="enabled" disabled={!!pending}/><span>Authorized</span></label><div className="home-actions"><button disabled={!!pending}>Save / revoke tag</button></div></form></details>
   <div className="edge-node-footer"><button className="danger-quiet" disabled={!!pending} onClick={()=>run('nodes/'+n.node_id,{},'DELETE','Pi token revoked')}>Revoke this Pi token</button></div>
  </article>)}
  <details className="edge-detail"><summary>Sensor and automation events</summary><div className="edge-detail-body edge-events">{!(edge?.events||[]).length&&<p>No events received yet.</p>}{(edge?.events||[]).slice(0,30).map((event:any)=><article key={event.id}><small>{event.timestamp} · {event.type}</small><p>{event.message}</p>{event.tag_hash&&<code>{event.tag_hash}</code>}</article>)}</div></details>
 </section>;
}
