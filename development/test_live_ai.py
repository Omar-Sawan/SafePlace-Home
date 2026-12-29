import httpx,json,re,time,subprocess,threading
from pathlib import Path
root=Path.cwd();code=re.search(r'pairing.*?: ([A-F0-9]+)',(root/'data/server-output.log').read_text(),re.I)[1]
c=httpx.Client(base_url='http://127.0.0.1:8010',timeout=120,trust_env=False)
token=c.post('/api/pair',json={'code':code}).json()['token'];c.headers['Authorization']='Bearer '+token
peak=[];stop=threading.Event()
def measure():
 while not stop.is_set():
  try:
   text=subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True,creationflags=0x08000000)
   peak.append(int(text.strip().splitlines()[0]))
  except Exception:pass
  stop.wait(.5)
t=threading.Thread(target=measure,daemon=True);t.start()
rows=[]
try:
 for i,text in enumerate(['Close the living-room door','Turn off the AC after 15 minutes','اقفل باب الصالة','طفي التكييف بعد ربع ساعة','Close the door','Show me active alarms']):
  start=time.monotonic();r=c.post('/api/home/chat',json={'request_id':'ai-integration-'+str(i)+'-'+str(time.time_ns()),'message':text})
  data=r.json();rows.append({'request':text,'http':r.status_code,'engine':data.get('engine'),'tool':data.get('tool'),'status':data.get('status'),'seconds':round(time.monotonic()-start,2),'reply':data.get('reply')});print(json.dumps(rows[-1],ensure_ascii=True),flush=True)
finally:
 stop.set();t.join(2)
 report={'profile':'qwen3:4b / num_gpu=20 / num_ctx=2048','peak_total_gpu_mib':max(peak) if peak else None,'samples':len(peak),'tests':rows}
 report['ollama_processes']=httpx.get('http://127.0.0.1:11436/api/ps',trust_env=False).json()
 (root/'development/ai-integration.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 print('GPU peak total MiB:',report['peak_total_gpu_mib'],flush=True)
