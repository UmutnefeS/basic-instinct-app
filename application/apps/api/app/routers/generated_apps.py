import os,re,json,hashlib
from pathlib import Path
from fastapi import APIRouter,HTTPException
from fastapi.responses import HTMLResponse
router=APIRouter()
CSP="sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval'; style-src 'unsafe-inline'; img-src data: blob:; connect-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors 'self'"
@router.get('/apps/{capability}',response_class=HTMLResponse)
def open_generated_app(capability:str):
    if not re.fullmatch(r'[A-Za-z0-9_-]{43}',capability):raise HTTPException(404)
    jobs=Path(os.environ.get('HERMES_JOBS_DIR','/app/jobs')).resolve()
    try:
        key=hashlib.sha256(capability.encode()).hexdigest()
        job_id=json.loads((jobs/'app-capabilities'/(key+'.json')).read_text())['job']
        if not re.fullmatch(r'job-[0-9a-f]{8}',job_id):raise HTTPException(404)
        data=json.loads((jobs/(job_id+'.summary.json')).read_text())
        path=(jobs/data['artifact']).resolve()
        if not path.is_relative_to(jobs) or path.suffix.lower() not in ('.html','.htm') or not path.is_file() or path.stat().st_size>10000000:raise HTTPException(404)
        return HTMLResponse(path.read_text(),headers={'Content-Security-Policy':CSP,'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Robots-Tag':'noindex, nofollow, noarchive, nosnippet','Permissions-Policy':'camera=(), microphone=(), geolocation=()'})
    except (OSError,ValueError,KeyError):raise HTTPException(404)
