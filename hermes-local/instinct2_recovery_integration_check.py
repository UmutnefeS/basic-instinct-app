import json,tempfile,sys,io,types
from pathlib import Path
import instinct2_selected_chat_runtime as runtime
import httpx
sys.path.insert(0,'/data/home/src/basic-instinct/apps/api/app/agent')
import nous_recovery as nr
with tempfile.TemporaryDirectory() as temp:
 nr.state_path=lambda model:Path(temp)/'limit.json'
 runtime.credentials=lambda provider,model:('https://example.invalid/v1','synthetic','nous')
 model='upstage/solar-mini4:free'
 req={'provider':'nous','model':model,'user_id':'synthetic','text':'test','policy':'no tools'}
 original_get=httpx.get
 def get429(*a,**kw):return httpx.Response(429,headers={'retry-after':'90'},json={'error':'synthetic rate limit'},request=httpx.Request('GET','https://example.invalid/v1/models'))
 httpx.get=get429;sys.stdin=io.StringIO(json.dumps(req));r=runtime.main();assert r['http_status']==429;assert 'Türkiye' in r['reply'];assert nr.blocked(model)
 sys.stdin=io.StringIO(json.dumps(req));r=runtime.main();assert r['http_status']==429
 nr.clear(model)
 def get200(*a,**kw):return httpx.Response(200,json={'data':[{'id':model,'pricing':{'prompt':'0','completion':'0'}}]},request=httpx.Request('GET','https://example.invalid/v1/models'))
 httpx.get=get200
 class Agent:
  def __init__(self,**kw):pass
  def run_conversation(self,*a,**kw):
   httpx.Client().post('https://example.invalid/v1/chat/completions',json={})
   return {'error':'synthetic limit'}
 fake=types.ModuleType('run_agent');fake.AIAgent=Agent;sys.modules['run_agent']=fake
 httpx.Client.send=lambda self,request,*a,**kw:httpx.Response(429,headers={'retry-after':'60'},json={'error':'limit'},request=request)
 sys.stdin=io.StringIO(json.dumps(req));r=runtime.main();assert r['http_status']==429;assert nr.blocked(model)
 print('PASS synthetic_runtime GET429 POST429 cooldown_blocks_no_network_no_Telegram')
