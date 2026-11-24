"""Free-only failover controller. No Telegram or private context in routing logs."""
import json,os,sys,time,subprocess,signal
from pathlib import Path
from decimal import Decimal
ROOT=Path('/data/home/src/basic-instinct')
HERMES='/data/home/.local/bin/hermes'
os.environ['HERMES_JOBS_DIR']=str(ROOT/'jobs')
def candidates(primary):
 sys.path.insert(0,str(ROOT/'apps/api/app/agent'))
 import model_control as mc
 out=[]
 for p,m in [primary]+[(p,x['id']) for p in ('nous','openrouter','milionseek') for x in mc.catalog(p) if x['free']]:
  if (p!='openrouter' or m.endswith(':free')) and (p,m) not in out and p in ('nous','openrouter','milionseek') and any(x['id']==m and x['free'] for x in mc.catalog(p)):out.append((p,m))
 return out

def run(q, test_fail_primary=False, attempt=None):
 primary=(q['provider'],q['model']);chain=candidates(primary);events=[]
 deadline=time.monotonic()+q.get('chain_budget',560)
 for i,(p,m) in enumerate(chain):
  if time.monotonic()>=deadline:break
  started=time.monotonic()
  try:
   if test_fail_primary and i==0:raise RuntimeError('injected_primary_failure')
   one=dict(q,provider=p,model=m)
   if primary[0]=='milionseek':one['restricted']=True
   if attempt:ans=attempt(one)
   else:
    proc=subprocess.Popen([HERMES,'--run-module','instinct2_selected_chat_runtime'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True,env=os.environ|{'HOME':'/data/home','NO_COLOR':'1'})
    try:out,err=proc.communicate(json.dumps(one),timeout=min(28,max(1,deadline-time.monotonic())))
    except subprocess.TimeoutExpired:
     os.killpg(proc.pid,signal.SIGKILL);proc.communicate();raise TimeoutError('attempt_timeout')
    if proc.returncode:raise RuntimeError('runtime_exit')
    ans=json.loads(out.strip().splitlines()[-1])
   if ans.get('failed') or ans.get('error') or not ans.get('reply','').strip():raise RuntimeError(ans.get('failure_kind') or 'provider_failed')
   events.append({'provider':p,'model':m,'result':'success','seconds':round(time.monotonic()-started,2)})
   ans['fallback_attempts']=events;ans['fallback_used']=(p,m)!=primary
   print(json.dumps({'fallback':events[-1]}),file=sys.stderr,flush=True)
   return ans
  except Exception as exc:
   event={'provider':p,'model':m,'result':type(exc).__name__,'seconds':round(time.monotonic()-started,2)}
   events.append(event);print(json.dumps({'fallback':event}),file=sys.stderr,flush=True)
 return {'error':'AllFreeModelsFailed','fallback_attempts':events,'failed':True}
if __name__=='__main__':
 q=json.load(sys.stdin);print(json.dumps(run(q),ensure_ascii=False))
