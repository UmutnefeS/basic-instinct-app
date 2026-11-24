"""File bridge to actual installed Hermes; existing adapter is fallback only."""
import asyncio, json, os, time, uuid
from pathlib import Path
from . import web_free
async def request(tool,args,timeout=47):
    jobs=Path(os.environ.get('HERMES_JOBS_DIR','/app/jobs'))/'hermes-web'
    jid=uuid.uuid4().hex
    req=jobs/(jid+'.request.json'); result=jobs/(jid+'.result.json')
    try:
        if tool=='web_extract':
            urls=args.get('urls') or []
            if isinstance(urls,str): urls=[urls]
            if not urls: raise ValueError('Okunacak genel web adresi gerekli.')
            for url in urls[:2]: await web_free._public_url(url)
            args={'urls':urls[:2]}
        elif tool!='web_search': raise ValueError('Unsupported tool')
        jobs.mkdir(exist_ok=True)
        tmp=req.with_suffix('.tmp')
        tmp.write_text(json.dumps({'tool':tool,'args':args},ensure_ascii=False));tmp.replace(req)
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            if result.exists():
                data=json.loads(result.read_text())
                if data.get('error'): raise RuntimeError(data['error'])
                return data
            await asyncio.sleep(0.25)
        raise TimeoutError('Hermes web zaman asimi')
    except ValueError as exc:
        return {'error':str(exc)}
    except Exception as exc:
        fallback=await (web_free.web_search(args.get('query',''),args.get('limit',4)) if tool=='web_search' else web_free.web_extract(args.get('urls',[])))
        fallback['fallback_notice']='Hermes web sureci yanit veremedi; yedek ucretsiz web baglantisi kullanildi.'
        fallback['hermes_error']=type(exc).__name__
        return fallback
    finally:
        for path in (req,result):
            try: path.unlink(missing_ok=True)
            except OSError: pass
