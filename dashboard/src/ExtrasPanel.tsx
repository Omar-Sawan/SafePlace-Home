import React,{useEffect,useRef,useState} from 'react';
import {Activity,Maximize,Minimize,RefreshCw,Radio,ShieldCheck} from 'lucide-react';
import {extrasView,type ExtraSnapshot,type ExtraNode} from './extrasModel';
import './extras.css';
type Api=(path:string,body?:any,method?:string,signal?:AbortSignal)=>Promise<any>;
export function ExtrasPanel({api}:{api:Api}){
 const [data,setData]=useState<ExtraSnapshot>({nodes:[],events:[]}),[selected,setSelected]=useState('');
 const [error,setError]=useState(''),[received,setReceived]=useState(0),[now,setNow]=useState(Date.now());
 const [reload,setReload]=useState(0),[wide,setWide]=useState(false),[screenError,setScreenError]=useState('');
 const root=useRef<HTMLElement>(null);
 useEffect(()=>{let stopped=false,timer:ReturnType<typeof setTimeout>|undefined,controller:AbortController|undefined;
  async function load(){controller=new AbortController();const deadline=setTimeout(()=>controller?.abort(),8000);
   try{const next=await api('edge/state',undefined,undefined,controller.signal);if(stopped)return;
    if(!Array.isArray(next?.nodes)||!Array.isArray(next?.events))throw Error('Invalid Pi snapshot.');
    setData({nodes:next.nodes,events:next.events});setReceived(Date.now());setError('');
   }catch(e){if(!stopped)setError(e instanceof Error?e.message:String(e));}
   finally{clearTimeout(deadline);if(!stopped)timer=setTimeout(load,2000);}}
  void load();return()=>{stopped=true;clearTimeout(timer);controller?.abort();};
 },[api,reload]);
 useEffect(()=>{const timer=setInterval(()=>setNow(Date.now()),1000);const full=()=>setWide(document.fullscreenElement===root.current);document.addEventListener('fullscreenchange',full);return()=>{clearInterval(timer);document.removeEventListener('fullscreenchange',full);};},[]);
 const node:ExtraNode|undefined=data.nodes.find(n=>n.node_id===selected)||data.nodes.find(n=>n.online&&n.mode==='hardware')||data.nodes.find(n=>n.online)||data.nodes[0];
 const healthy=!!received&&!error&&now-received<10000;
 const view=extrasView(node,data.events,data.nodes.length,now,healthy);
 const activity=data.nodes.length>1?data.events:view.localEvents;
 const latest=activity[0],last=latest?.message||'Waiting for a reported sensor event';
 const age=node?.last_received?Math.max(0,Math.floor((now-node.last_received*1000)/1000)):null;
 async function fullscreen(){try{setScreenError('');if(document.fullscreenElement===root.current)await document.exitFullscreen();else await root.current?.requestFullscreen();}catch{setScreenError('Full screen is unavailable in this browser. Use the normal view.');}}
 const clock=(value?:string)=>{const v=Date.parse(value||'');return Number.isFinite(v)?new Date(v).toLocaleString():'Time not reported';};
 return <section className="extras-test" ref={root} aria-label="Extras sensor test dashboard">
  <div className="extras-toolbar"><div><p className="extras-eyebrow">SENSOR DEMONSTRATION</p><h2>Extras test</h2><p>Live sensor tiles and recent activity, adapted from your uploaded Pi demo.</p></div><div className="extras-actions">
   <label>Raspberry Pi <select aria-label="Extras Raspberry Pi" value={node?.node_id||''} onChange={e=>setSelected(e.target.value)} disabled={!data.nodes.length}>{!data.nodes.length&&<option value="">No Pi registered</option>}{data.nodes.map(n=><option key={n.node_id} value={n.node_id}>{n.node_id}</option>)}</select></label>
   <button type="button" onClick={()=>setReload(v=>v+1)}><RefreshCw size={17}/>Refresh</button><button type="button" onClick={()=>void fullscreen()} disabled={!document.fullscreenEnabled}>{wide?<Minimize size={17}/>:<Maximize size={17}/>} {wide?'Exit full screen':'Full screen'}</button>
  </div></div>
  <div className={'extras-status '+(view.fresh?'is-live':'is-stale')} role="status"><Radio size={18}/><strong>{view.fresh?(node?.mode==='simulation'?'SIMULATION DATA':'Live hardware data'):'Disconnected / unavailable'}</strong><span>{node?node.node_id:'Waiting for a registered Pi'}{age!==null?' · last received '+age+' s ago':''}</span></div>
  {error&&<p className="extras-error" role="alert">Could not refresh the Pi data: {error}. Previous values are unavailable until fresh data returns.</p>}
  {screenError&&<p role="status">{screenError}</p>}
  {!node&&<div className="card"><h3>Connect a Pi to see the extras</h3><p>Open Home Assistant to register a node and connect your existing Pi agent. This page reads the same authenticated connection and does not start hardware programs.</p></div>}
  <section className="extras-hero" aria-label="Latest Pi activity"><div><small>{data.nodes.length>1?'LATEST REPORTED ACTION · SHARED LOG':'LATEST REPORTED ACTION'}</small><h3>{last}</h3><p>{latest?clock(latest.timestamp):'Events appear here when the connected Pi reports them.'}</p></div><Activity className="extras-hero-art" size={130} aria-hidden="true"/></section>
  <div className="extras-layout"><div className="extras-tiles">{view.cards.map(card=><article className={'extras-sensor '+(card.active?'extras-active':'')} key={card.label}><h3>{card.label}</h3><strong>{card.value}</strong><p>{card.detail}</p></article>)}</div>
   <section className="extras-log" aria-label="Extras activity log"><h3>{data.nodes.length>1?'Activity log · all Pi nodes':'Activity log'}</h3>{data.nodes.length>1&&<p className="extras-scope">Shared event history. Older agents omit node identity, so events cannot always be assigned to the selected Pi.</p>}{!activity.length&&<p>No events received yet.</p>}<ol>{activity.slice(0,10).map((e,i)=><li key={(e.id||'event')+'-'+i}><span>{e.message||e.type||'Sensor event'}</span><time>{clock(e.timestamp)}</time>{e.tag_hash&&<code>Tag {e.tag_hash.slice(0,8)}</code>}</li>)}</ol></section>
  </div>
  <div className="extras-footnote"><ShieldCheck size={21}/><div><strong>Read-only test view</strong><p>This page never starts a fan, moves a door, resets tilt calibration or changes sensor rules. Gas monitoring and all existing controls remain in their original pages.</p></div></div>
  <section className="card extras-power"><h3>Pi power diagnostics</h3><strong>{view.power.value}</strong><p>{view.power.detail}</p>{node?.diagnostics&&<details><summary>Reported device diagnostics</summary><p>{node.diagnostics}</p></details>}</section>

 </section>;
}
