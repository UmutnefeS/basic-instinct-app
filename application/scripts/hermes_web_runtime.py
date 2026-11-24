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
async def main():
    req = json.load(sys.stdin)
    if req['tool'] == 'web_search':
        raw = await asyncio.to_thread(web.web_search_tool, str(req['args']['query'])[:1000], min(5, max(1, int(req['args'].get('limit',4)))))
    elif req['tool'] == 'web_extract':
        raw = await web.web_extract_tool(req['args']['urls'][:2], char_limit=10000)
    else:
        raise ValueError('Unsupported web tool')
    data = json.loads(raw) if isinstance(raw,str) else raw
    if data.get('success') is False or data.get('error'):
        raise RuntimeError(str(data.get('error') or 'Hermes web failed')[:300])
    rows = data.get('results') if req['tool']=='web_extract' else (data.get('data') or {}).get('web')
    rows = rows or []
    if not rows or all(x.get('error') for x in rows):
        raise RuntimeError('Hermes returned no usable web evidence')
    results = [{'title':str(x.get('title',''))[:250], 'url':x.get('url',''), 'text':str(x.get('description') or x.get('markdown') or x.get('content') or x.get('text') or '')[:10000], **({'error':str(x['error'])[:300]} if x.get('error') else {})} for x in rows[:5]]
    print(json.dumps({'provider':'Hermes installed process / anonymous Firecrawl', 'runtime_pid':os.getpid(), 'runtime_executable':sys.executable, 'tool_module':web.__file__, 'checked_at':datetime.now(timezone.utc).isoformat(), 'note':'Search snippets are not proof of live weather or exchange rates.', 'results':results},ensure_ascii=False))
try:
    asyncio.run(main())
except Exception as exc:
    print(json.dumps({'error':type(exc).__name__+': '+str(exc)[:350]}))
    sys.exit(1)
