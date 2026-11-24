"""Bounded local Hermes chat bridge. Never sends Telegram messages."""
import asyncio,json,os,time,uuid
from pathlib import Path
async def request(user_id,text,timeout=580):
    jobs=Path(os.environ.get('HERMES_JOBS_DIR','/app/jobs'))/'hermes-group'
    jobs.mkdir(exist_ok=True)
    jid=uuid.uuid4().hex; req=jobs/(jid+'.request.json'); result=jobs/(jid+'.result.json')
    try:
        tmp=req.with_suffix('.tmp')
        tmp.write_text(json.dumps({'user_id':str(user_id),'text':__import__('app.agent.group_guard',fromlist=['x']).clock_line()+text},ensure_ascii=False));tmp.replace(req)
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            if result.exists():
                data=json.loads(result.read_text())
                if data.get('error'):raise RuntimeError(data['error'])
                if not data.get('reply'):raise RuntimeError('Empty Hermes reply')
                return data
            await asyncio.sleep(.25)
        raise TimeoutError('Hermes chat timeout')
    finally:
        for p in (req,result):p.unlink(missing_ok=True)


async def rewrite(text,timeout=100):
    jobs=Path(os.environ.get('HERMES_JOBS_DIR','/app/jobs'))/'hermes-group'
    jobs.mkdir(exist_ok=True)
    jid=uuid.uuid4().hex; req=jobs/(jid+'.request.json'); result=jobs/(jid+'.result.json')
    try:
        tmp=req.with_suffix('.tmp')
        tmp.write_text(json.dumps({'mode':'rewrite','text':str(text)},ensure_ascii=False));tmp.replace(req)
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            if result.exists():
                data=json.loads(result.read_text())
                if data.get('error') or not data.get('reply'):raise RuntimeError('rewrite failed')
                return data['reply']
            await asyncio.sleep(.25)
        raise TimeoutError('rewrite timeout')
    finally:
        for p in (req,result):p.unlink(missing_ok=True)
