"""Executed by the installed Hermes launcher, never by the bot's Python."""
import asyncio, json, os, sys
from datetime import datetime, timezone
from tools import web_tools as web
from plugins.web.firecrawl import provider as firecrawl
import httpx
_post = httpx.post
def anonymous_post(url, **kwargs):
    if url not in ('https://api.firecrawl.dev/v2/search','https://api.firecrawl.dev/v2/scrape'):
        raise RuntimeError('Non-anonymous web destination refused')
    if any(k.lower() == 'authorization' for k in (kwargs.get('headers') or {})) or kwargs.get('auth'):
        raise RuntimeError('Credential-bearing web call refused')
    kwargs['trust_env'] = False
    kwargs['follow_redirects'] = False
    return _post(url, **kwargs)
httpx.post = anonymous_post
web._managed_search_fallback = lambda *a, **kw: None
web._rescue_eligible = lambda *a, **kw: False
# Pin actual Hermes tools to its anonymous-only client. No configured credentials
# or managed gateway can be selected in this isolated process.
web._get_search_backend = lambda: 'firecrawl'
web._get_extract_backend = lambda: 'firecrawl'
client = firecrawl._KeylessFirecrawlClient(api_url='https://api.firecrawl.dev')
firecrawl._get_firecrawl_client = lambda capability=None: client
firecrawl._use_keyless_ring = lambda capability=None: False
firecrawl.check_firecrawl_api_key = lambda: True


"""Pinned installed Hermes turn, no gateway or provider fallback."""
import os,sys,json,hashlib,contextlib,io
from pathlib import Path
from decimal import Decimal
# Anonymous web setup is prepended at install time.

def credentials(provider,model):
 private=json.loads(Path('/data/home/.config/instinct2/provider-secrets.json').read_text())
 if provider=='nous':
  from hermes_cli.runtime_provider import resolve_runtime_provider
  r=resolve_runtime_provider(requested='nous',target_model=model)
  if r['provider']!='nous' or r['base_url'].rstrip('/')!='https://inference-api.nousresearch.com/v1':raise ValueError('Unexpected Nous route')
  return r['base_url'].rstrip('/'),r['api_key'],'nous'
 if provider in ('openrouter','groq','ninerouter','selora','milionseek'):
  c=private[provider];return c['base_url'].rstrip('/'),c['api_key'],'openrouter' if provider=='openrouter' else 'custom'
 if provider=='google':
  from dotenv import dotenv_values
  d=dotenv_values('/data/home/src/basic-instinct/.env')
  if d['OPENAI_BASE_URL'].rstrip('/')!='https://generativelanguage.googleapis.com/v1beta/openai':raise ValueError('Unexpected Google route')
  return d['OPENAI_BASE_URL'].rstrip('/'),d['OPENAI_API_KEY'],'custom'
 if provider=='deepai':
  from dotenv import dotenv_values
  from hermes_cli.config import load_config
  d=dotenv_values('/data/home/.hermes/.env');url=load_config()['providers']['deepai']['base_url'].rstrip('/')
  return url,d['DEEPAI_API_KEY'],'custom'
 raise ValueError('Provider unavailable')

class NousCooldownStop(BaseException):
 pass

def main():
 q=json.load(sys.stdin);provider=q['provider'];model=q['model'];isolated=q.get('lane') in ('peer','rewrite')
 sys.path.insert(0,'/data/home/src/basic-instinct/apps/api/app/agent');os.environ['HERMES_JOBS_DIR']='/data/home/src/basic-instinct/jobs'
 import model_control as mc
 item=next((m for m in mc.catalog(provider) if m['id']==model),None)
 if item is None or not item['free']:raise ValueError('Model not verified free')
 import nous_recovery as nr
 if provider=='nous' and nr.blocked(model):
  return {'reply':nr.notice(model)+' Otomatik yedeğe geçilmedi.','provider':provider,'model':model,'http_status':429,'failed':True}
 expected,key,engine_provider=credentials(provider,model)
 # Only the explicitly selected endpoint gets its own credential.
 import httpx
 if provider in ('nous','openrouter') and item['free']:
  cat=httpx.get(expected+'/models',headers={'Authorization':'Bearer '+key},timeout=15)
  if provider=='nous' and cat.status_code==429:
   nr.record(model,cat.headers,cat.text)
   return {'reply':nr.notice(model)+' Otomatik yedeğe geçilmedi.','provider':provider,'model':model,'http_status':429,'failed':True}
  cat.raise_for_status()
  live=next((m for m in cat.json().get('data',[]) if m.get('id')==model),None);prices=(live or {}).get('pricing') or {}
  if not live or not {'prompt','completion'}<=prices.keys() or any(Decimal(str(v))!=0 for v in prices.values()):raise ValueError('Free model price changed')
 from run_agent import AIAgent
 sid=hashlib.sha256((str(q['user_id'])+'|'+provider+'|'+model).encode()).hexdigest()
 folder=Path('/data/home/.config/instinct2/chat-sessions');folder.mkdir(parents=True,exist_ok=True,mode=0o700);history_file=folder/(sid+'.json')
 try:history=[] if isolated else json.loads(history_file.read_text())
 except (OSError,ValueError):history=[]
 overrides={'extra_body':{'provider':{'max_price':{'prompt':0,'completion':0},'allow_fallbacks':False}}} if provider=='openrouter' else None
 external=provider in ('selora','milionseek') or q.get('restricted',False)
 isolated=q.get('lane') in ('peer','rewrite')
 a=AIAgent(provider=engine_provider,api_mode='chat_completions',base_url=expected,api_key=key,model=model,enabled_toolsets=[] if q.get('lane')=='rewrite' else ['web'] if external else ['terminal','file','skills','memory','web'],skip_context_files=external,skip_memory=external,skip_background_review=external,quiet_mode=True,max_iterations=1 if q.get('lane')=='rewrite' else 4,run_budget_seconds=22,max_tokens=900,session_db=None,fallback_model=None,credential_pool=None,request_overrides=overrides,save_trajectories=False,cwd='/tmp' if external else '/data/home',ephemeral_system_prompt=q['policy'])
 statuses=[]
 truncated=[]
 def record(response):
  statuses.append(response.status_code)
  if 200<=response.status_code<300:
   try:
    data=response.json()
    if any(c.get('finish_reason')=='length' for c in data.get('choices',[])):truncated.append(True)
   except Exception:pass
  if provider=='nous' and response.status_code==429:
   try:body=response.read().decode('utf-8','replace')
   except Exception:body=''
   nr.record(model,response.headers,body)
   raise NousCooldownStop()
  elif provider=='nous' and 200<=response.status_code<300:nr.clear(model)
 original_send=httpx.Client.send
 def tracked_send(client,request,*args,**kwargs):
  response=original_send(client,request,*args,**kwargs)
  if str(request.url).startswith(expected+'/') and request.method=='POST':record(response)
  return response
 httpx.Client.send=tracked_send
 original_async_send=httpx.AsyncClient.send
 async def tracked_async_send(client,request,*args,**kwargs):
  response=await original_async_send(client,request,*args,**kwargs)
  if str(request.url).startswith(expected+'/') and request.method=='POST':record(response)
  return response
 httpx.AsyncClient.send=tracked_async_send
 if getattr(a,'client',None) is not None and hasattr(a.client,'with_options'):
  a.client=a.client.with_options(http_client=httpx.Client(timeout=25,event_hooks={'response':[record]}),max_retries=0)
 try:result=a.run_conversation(q['text'],conversation_history=history)
 except NousCooldownStop:
  return {'reply':nr.notice(model)+' Otomatik yedeğe geçilmedi.','provider':provider,'model':model,'http_status':429,'failed':True}
 reply=result.get('final_response') or ''
 if any(code>=400 for code in statuses):
  code=next(code for code in reversed(statuses) if code>=400)
  if provider=='nous' and code==429:
   return {'reply':nr.notice(model)+' Otomatik yedeğe geçilmedi.','provider':provider,'model':model,'http_status':429,'failed':True}
  if provider=='nous' and code==401:
   return {'reply':'Nous oturum doğrulaması reddedildi. Bu bir kota sıfırlama değildir; oturumun yeniden doğrulanması gerekebilir. Otomatik yedeğe geçilmedi.','provider':provider,'model':model,'http_status':401,'failed':True}
  return {'reply':provider+' / '+model+': '+('kredi/ücret gerekiyor veya mevcut limit doldu' if code in (401,402,403,429) else 'sağlayıcı isteği tamamlayamadı')+' (HTTP '+str(code)+'). /model ile başka model seç. Otomatik yedeğe geçilmedi.','provider':provider,'model':model,'http_status':code,'failed':True}
 if result.get('error') or result.get('interrupted') or result.get('status') in ('error','failed','interrupted'):
  reason=str(result.get('error') or '')+' '+reply
  limited=any(word in reason.lower() for word in ('credit','quota','limit','402','403','401','429','payment','balance','price','afford'))
  return {'reply':provider+' / '+model+': '+('kredi/ücret gerekiyor veya limit doldu' if limited else 'sağlayıcı yanıtı tamamlanamadı veya zaman aşımı oldu')+'. /model ile başka model seç. Otomatik yedeğe geçilmedi.','provider':provider,'model':model,'failed':True,'failure_kind':'credit_or_limit' if limited else 'timeout_or_provider'}
 if truncated:raise RuntimeError('Truncated model output')
 if not reply:raise RuntimeError('Empty model output')
 messages=result.get('messages') or []
 if not isolated and len(messages)<120:
  tmp=history_file.with_suffix('.tmp');tmp.write_text(json.dumps(messages));tmp.chmod(0o600);tmp.replace(history_file)
 return {'reply':reply,'provider':provider,'model':model,'tools':[m.get('name') for m in messages if m.get('role')=='tool'],'http_status':statuses[-1] if statuses else None}
if __name__=='__main__':
 try:
  with contextlib.redirect_stdout(io.StringIO()):answer=main()
 except Exception as exc:answer={'error':type(exc).__name__}
 print(json.dumps(answer,ensure_ascii=False))
