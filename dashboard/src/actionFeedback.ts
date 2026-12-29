/** A successful HTTP response can still contain a rejected or pending device request. */
export type NoticeTone='success'|'error'|'warning'|'info'|'pending';
export type ActionNotice={tone:NoticeTone;title:string;message:string};
export function noticeForResponse(value:any,fallback='Request completed'):ActionNotice{
 if(!value)return {tone:'error',title:'Request not confirmed',message:'Check the connection and command history before retrying.'};
 const status=value?.status,inner=value?.result?.status;
 const detail=typeof value?.reply==='string'?value.reply:typeof value?.message==='string'?value.message:'';
 if(['failed','expired','not_executed','uncertain'].includes(status)||['failed','expired','uncertain'].includes(inner))return {tone:'error',title:'Request not completed',message:detail||'No successful execution was confirmed. Check the command details before retrying.'};
 if(status==='clarification')return {tone:'warning',title:'More information needed',message:detail||'Specify one device and the requested action.'};
 if(status==='out_of_scope')return {tone:'warning',title:'Request not supported',message:detail||'Choose a supported home request.'};
 if(status==='awaiting_confirmation'||inner==='awaiting_confirmation')return {tone:'warning',title:'Confirmation required',message:'Unlock has not run. Use the confirmation button after checking the device mode.'};
 if(status==='scheduled')return {tone:inner==='sent'?'info':'success',title:'Timer saved',message:inner==='sent'?'Timer sent to the Pi. Waiting for its acceptance.':'Check Schedules for the due time and execution mode.'};
 if(['queued','sent','pending','accepted','cancel_requested'].includes(status))return {tone:'info',title:status==='cancel_requested'?'Cancellation requested':'Request sent',message:detail||'Waiting for the Pi or scheduler. This is not confirmation of physical movement.'};
 if(status==='state_verified')return {tone:value?.result?.mode==='simulation'||value?.mode==='simulation'?'success':'info',title:value?.result?.mode==='simulation'||value?.mode==='simulation'?'Simulation completed':'Reported state updated',message:detail||'Check the execution mode and command receipt.'};
 if(status==='acknowledged')return {tone:'success',title:'Pi acknowledged the request',message:detail||'The output command was acknowledged. Physical position or fan rotation is not measured.'};
 if(status==='completed')return {tone:'success',title:'Request completed',message:detail||'See the receipt for the execution mode and reported outcome.'};
 if(status==='cancelled')return {tone:'success',title:'Timer cancelled',message:detail||'The saved timer is cancelled.'};
 if(status==='answered')return {tone:'info',title:'Answer ready',message:'The assistant response is available in the conversation.'};
 return {tone:'success',title:fallback,message:detail||'The server accepted the change.'};
}
export function errorNotice(error:unknown):ActionNotice{return {tone:'error',title:'Request failed',message:error instanceof Error?error.message:String(error)};}
