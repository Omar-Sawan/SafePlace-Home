import React,{useCallback,useEffect,useRef,useState} from 'react';
import {CircleCheck,TriangleAlert,Info,LoaderCircle,X} from 'lucide-react';
import type {ActionNotice} from './actionFeedback';
export function useActionFeedback(){
 const [notice,setNotice]=useState<(ActionNotice&{sequence:number})|null>(null),sequence=useRef(0);
 const notify=useCallback((value:ActionNotice)=>setNotice({...value,sequence:++sequence.current}),[]);
 const dismiss=useCallback(()=>setNotice(null),[]);
 useEffect(()=>{if(!notice||notice.tone==='pending'||notice.tone==='error')return;const timer=setTimeout(()=>setNotice(old=>old?.sequence===notice.sequence?null:old),9000);return()=>clearTimeout(timer);},[notice]);
 return {notice,notify,dismiss};
}
export function ActionFeedback({notice,onDismiss}:{notice:(ActionNotice&{sequence:number})|null;onDismiss:()=>void}){
 if(!notice)return null;
 const Icon=notice.tone==='pending'?LoaderCircle:notice.tone==='success'?CircleCheck:notice.tone==='info'?Info:TriangleAlert;
 return <div key={notice.sequence} className={'action-feedback tone-'+notice.tone} role={notice.tone==='error'?'alert':'status'} aria-live={notice.tone==='error'?'assertive':'polite'} aria-atomic="true"><Icon size={22} className={notice.tone==='pending'?'ui-spin':''} aria-hidden="true"/><div><strong>{notice.title}</strong><p>{notice.message}</p></div><button type="button" aria-label="Dismiss notification" onClick={onDismiss}><X size={18}/></button></div>;
}
