/** Brief acknowledgments come from backend receipts, never from generated conversation. */
export function shortVoiceAcknowledgment(response:any,language:string):string {
 const ar=language==='ar'||(language==='auto'&&/[\u0600-\u06ff]/.test(response?.user||''));
 const say=(en:string,arabic:string)=>ar?arabic:en;
 if(!response)return say('Not sent. Check the connection.','لم يتم الإرسال. تحقق من الاتصال.');
 const status=response.status,nested=response.result?.status;
 if(['failed','expired','not_executed','uncertain'].includes(status)||['failed','expired','uncertain'].includes(nested))return say('No. The request was not completed.','لا، لم يكتمل تنفيذ الطلب.');
 if(status==='awaiting_confirmation'||nested==='awaiting_confirmation')return say('Please confirm unlocking.','أكد فتح القفل أولاً.');
 if(status==='clarification')return say('Please specify the device or time.','حدد الجهاز أو الوقت من فضلك.');
 if(status==='out_of_scope')return say('Home requests only.','طلبات المنزل فقط.');
 if(status==='scheduled')return say('Timer saved.','تم حفظ المؤقت.');
 if(status==='cancelled')return say('Timer cancelled.','تم إلغاء المؤقت.');
 if(status==='cancel_requested')return say('Cancellation requested.','تم إرسال طلب الإلغاء.');
 if(status==='saved')return say('Setting saved.','تم حفظ الإعداد.');
 if(status==='state_verified'&&response.result?.mode==='simulation')return say('Done in simulation.','تم في المحاكاة.');
 if(status==='acknowledged')return response.result?.mode==='edge_simulation'?say('Demo Pi acknowledged.','تم تأكيد الطلب في التجربة.'):say('Pi acknowledged the request.','أكد الراسبيري باي استلام الطلب.');
 if(['queued','sent','pending','accepted'].includes(status))return say('Request sent.','تم إرسال الطلب.');
 if(status==='answered')return say('The result is on screen.','النتيجة على الشاشة.');
 return say('Check the command result.','راجع نتيجة الطلب.');
}
