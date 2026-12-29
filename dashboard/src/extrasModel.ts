/** Read-only view model for the uploaded sensor-demo layout. No control actions. */
export type ExtraNode={node_id:string;online?:boolean;mode?:string;measured_at?:string;last_received?:number;sensors?:Record<string,unknown>;diagnostics?:string;rule?:{on_c?:number}};
export type ExtraEvent={id?:string;node_id?:string;timestamp?:string;type?:string;message?:string;tag_hash?:string;authorized?:boolean};
export type ExtraSnapshot={nodes:ExtraNode[];events:ExtraEvent[]};
export type SensorCard={label:string;value:string;detail:string;active:boolean};
export function finite(value:unknown):value is number{return typeof value==='number'&&Number.isFinite(value);}
export function sensorFresh(node:ExtraNode|undefined,now:number,healthy:boolean){
 if(!node||!healthy||node.online!==true||!finite(node.last_received))return false;
 const measured=Date.parse(node.measured_at||'');
 return Number.isFinite(measured)&&now-measured>=-5000&&now-measured<=30000&&now-node.last_received*1000>=-5000&&now-node.last_received*1000<=20000;
}
export function powerStatus(diagnostics:string,fresh:boolean){
 if(!fresh)return {value:'Unavailable / stale',detail:'No current power status.'};
 const match=/throttled=0x([0-9a-f]+)/i.exec(diagnostics);
 if(!match)return {value:'Not reported',detail:'The Pi must report its power/throttle diagnostics.'};
 const flags=Number.parseInt(match[1],16);
 if(!Number.isSafeInteger(flags)||flags<0||flags>0xffffffff)return {value:'Not reported',detail:'Invalid power diagnostic flags.'};
 if(flags===0)return {value:'No throttle flags reported',detail:'throttled=0x0, as reported by the Pi.'};
 return {value:(flags&15)?'Current power / throttle warning':'Historical throttle flags',detail:match[0]+' · inspect the Pi power and temperature.'};
}
export function nodeActivity(events:ExtraEvent[],node:ExtraNode|undefined,nodeCount:number){
 if(!node)return [];
 // Older agents omit node identity from events. Never attribute an ambiguous scan to one Pi.
 return events.filter(e=>e.node_id===node.node_id||(!e.node_id&&nodeCount===1));
}
export function extrasView(node:ExtraNode|undefined,events:ExtraEvent[],nodeCount:number,now:number,healthy:boolean){
 const fresh=sensorFresh(node,now,healthy),s=node?.sensors||{},diag=node?.diagnostics||'';
 const local=nodeActivity(events,node,nodeCount),scan=local.find(e=>e.type==='access'||typeof e.tag_hash==='string');
 const threshold=finite(node?.rule?.on_c)?node.rule!.on_c!:28;
 const number=(key:string,digits:number,unit:string)=>fresh&&finite(s[key])?(s[key] as number).toFixed(digits)+unit:'Unavailable';
 const flag=(key:string,on:string,off:string)=>fresh&&typeof s[key]==='boolean'?(s[key]?on:off):'Unavailable';
 const active=(key:string)=>fresh&&s[key]===true;
 const high=(key:string,n:number)=>fresh&&finite(s[key])&&(s[key] as number)>=n;
 const cards:SensorCard[]=[
  {label:'PIR motion',value:flag('motion_detected','Detected','No motion reported'),detail:'Reported motion input. No-motion does not prove an empty room.',active:active('motion_detected')},
  {label:'Rain / water plate',value:flag('water_detected','Wet','Dry'),detail:'Plate condition, not an outdoor weather forecast.',active:active('water_detected')},
  {label:'Temperature',value:number('temperature_c',1,' °C'),detail:'Cooling rule ON above '+threshold+' °C. Rules are configured in Home Assistant.',active:fresh&&finite(s.temperature_c)&&s.temperature_c>threshold},
  {label:'Humidity',value:number('humidity_pct',0,' %'),detail:'Demo highlight at 80% RH. This does not change alarm thresholds.',active:high('humidity_pct',80)},
  {label:'Infrared / possible flame',value:flag('possible_flame','Triggered','Idle'),detail:'Module indication only. Check the actual sensor and its surroundings.',active:active('possible_flame')},
  {label:'RFID scan',value:!fresh?'Unavailable / stale':scan?.tag_hash?'Tag '+scan.tag_hash.slice(0,8):'No recent attributable scan',detail:scan?'Latest logged scan only. No door action from this page.':'Reader readiness is not reported by this API.',active:false},
  {label:'Vibration RMS',value:number('vibration_rms_g',3,' g'),detail:'Demo highlight at 0.060 g. This is not a confirmed earthquake.',active:high('vibration_rms_g',.06)},
  {label:'Structural tilt',value:number('tilt_change_deg',1,'°'),detail:'Use the source reference/calibration. Demo highlight at 5°.',active:high('tilt_change_deg',5)},
 ];
 return {fresh,cards,power:powerStatus(diag,fresh),localEvents:local};
}
