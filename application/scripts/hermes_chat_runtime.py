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

# Verify free catalog and block fallback before any conversation inference.
from decimal import Decimal
from hermes_cli.runtime_provider import resolve_runtime_provider
selected_provider=os.environ.get('INSTINCT2_SELECTED_PROVIDER','nous')
selected_model=os.environ.get('INSTINCT2_SELECTED_MODEL','qwen/qwen4-max:free')
if selected_provider not in ('nous','openrouter') or not (selected_model.endswith(':free') or (selected_provider=='openrouter' and selected_model=='openrouter/free')):
    raise RuntimeError('Selected route refused')
r=resolve_runtime_provider(requested=selected_provider,target_model=selected_model)
expected_url={'nous':'https://inference-api.nousresearch.com/v1','openrouter':'https://openrouter.ai/api/v1'}[selected_provider]
if r['provider']!=selected_provider or r['base_url'].rstrip('/')!=expected_url:
    raise RuntimeError('Unexpected route refused')
catalog=httpx.get(r['base_url'].rstrip('/')+'/models',headers={'Authorization':'Bearer '+r['api_key']},timeout=20)
catalog.raise_for_status()
entry=next((m for m in catalog.json().get('data',[]) if m.get('id')==selected_model),None)
pricing=(entry or {}).get('pricing') or {}
if not entry or not {'prompt','completion'}<=pricing.keys() or any(Decimal(str(v))!=0 for v in pricing.values()):
    raise RuntimeError('Free pricing not verified')
from run_agent import AIAgent
original_init=AIAgent.__init__
def guarded_init(self,*args,**kw):
    if args or kw.get('provider')!=selected_provider or kw.get('model')!=selected_model or kw.get('base_url','').rstrip('/')!=r['base_url'].rstrip('/'):
        raise RuntimeError('Agent route refused')
    if selected_provider=='openrouter':
        kw['request_overrides']={'extra_body':{'provider':{'max_price':{'prompt':0,'completion':0},'allow_fallbacks':False}}}
    kw['api_key']=r['api_key']
    kw['fallback_model']=None
    kw['credential_pool']=None
    return original_init(self,**kw)
AIAgent.__init__=guarded_init

from hermes_cli.main import main as cli_main
cli_main()
