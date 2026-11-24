"""Bounded web side-worker owned by hermes-runner, no network listener."""
import fcntl, json, os, signal, subprocess, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
JOBS=ROOT/'jobs'/'hermes-web'
JOBS.mkdir(exist_ok=True)
lock=(JOBS/'worker.lock').open('w')
try:
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
except BlockingIOError:
    raise SystemExit(0)
active=None
def stop(*_):
    if active is not None:
        try: os.killpg(active.pid,signal.SIGKILL)
        except ProcessLookupError: pass
    raise SystemExit(0)
signal.signal(signal.SIGTERM,stop)
while True:
    for path in sorted(JOBS.glob('*.request.json')):
        result=path.with_name(path.name.replace('.request.json','.result.json'))
        if result.exists(): continue
        try: age=time.time()-path.stat().st_mtime
        except FileNotFoundError: continue
        if age>50:
            data={'error':'Expired Hermes web request'}
        else:
            try:
                req=json.loads(path.read_text())
                env={'HOME':os.environ['HOME'],'PATH':'/data/home/.local/bin:/usr/local/bin:/usr/bin:/bin','PYTHONPATH':str(ROOT/'scripts'),'LANG':'C.UTF-8'}
                started=time.monotonic()
                active=subprocess.Popen([str(Path.home()/'.local/bin/hermes'),'--run-module','hermes_web_runtime'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env,start_new_session=True)
                try:
                    out,err=active.communicate(json.dumps(req),timeout=42)
                except subprocess.TimeoutExpired:
                    os.killpg(active.pid,signal.SIGKILL)
                    active.communicate()
                    raise TimeoutError('Hermes web exceeded 42 seconds')
                lines=[x for x in out.splitlines() if x.startswith('{')]
                data=json.loads(lines[-1]) if lines else {'error':'Hermes process returned no JSON'}
                data['bridge_seconds']=round(time.monotonic()-started,2)
                data['runner']='hermes-runner/web'
            except Exception as exc:
                data={'error':type(exc).__name__+': '+str(exc)[:200]}
            finally:
                active=None
        tmp=result.with_suffix('.tmp')
        tmp.write_text(json.dumps(data,ensure_ascii=False)); tmp.replace(result)
    # Bound retained request and evidence files to one hour.
    for path in JOBS.glob('*.json'):
        try: age=time.time()-path.stat().st_mtime
        except FileNotFoundError: continue
        if age>3600:
            try: path.unlink()
            except OSError: pass
    time.sleep(0.5)
