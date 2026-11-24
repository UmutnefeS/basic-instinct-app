"""Provider-declared Nous cooldowns only. Contains no credentials or prompts."""
import json,os,time,hashlib,re
from pathlib import Path
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

def state_path(model):
 return Path(os.environ.get('HERMES_JOBS_DIR','/app/jobs'))/('nous-limit-'+hashlib.sha256(model.encode()).hexdigest()[:20]+'.json')
def parse_delay(headers,body='',now=None):
 now=time.time() if now is None else now
 h={str(k).lower():str(v) for k,v in headers.items()}
 raw=h.get('retry-after')
 if raw:
  try:return max(0,float(raw))
  except ValueError:
   try:return max(0,parsedate_to_datetime(raw).timestamp()-now)
   except (ValueError,TypeError,OverflowError):pass
 for name in ['x-ratelimit-reset-requests-1h','x-ratelimit-reset-requests','x-ratelimit-reset-tokens','x-ratelimit-reset','ratelimit-reset']:
  remaining=h.get(name.replace('-reset','-remaining'))
  try:
   if remaining is not None and float(remaining)>0:continue
  except ValueError:pass
  raw=h.get(name)
  if not raw:continue
  try:
   n=float(raw)
   if n>1e12:n/=1000
   return max(0,n-now) if n>1e9 else max(0,n)
  except ValueError:
   try:return max(0,datetime.fromisoformat(raw.replace('Z','+00:00')).timestamp()-now)
   except (ValueError,TypeError,OverflowError):pass
   if re.fullmatch(r'(?:\d+(?:\.\d+)?(?:ms|h|m|s))+',raw):return sum(float(v)*{'h':3600,'m':60,'s':1,'ms':.001}[u] for v,u in re.findall(r'(\d+(?:\.\d+)?)(ms|h|m|s)',raw))
 for pattern in [r'"(?:retry_after|retry_after_seconds|resets_in_seconds)"\s*:\s*(\d+(?:\.\d+)?)',r'retry\s+(?:after\s+)?(\d+(?:\.\d+)?)\s*(?:seconds|secs|s\b)']:
  m=re.search(pattern,body,re.I)
  if m:return float(m[1])
 return None

def record(model,headers,body='',now=None):
 now=time.time() if now is None else now;delay=parse_delay(headers,body,now)
 state={'status':429,'observed_at':now,'reset_at':now+delay if delay is not None else None,'source':'provider' if delay is not None else 'not_supplied'}
 p=state_path(model);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(state));tmp.chmod(0o600);tmp.replace(p);return state

def current(model):
 try:return json.loads(state_path(model).read_text())
 except (OSError,ValueError):return None

def clear(model):
 try:state_path(model).unlink()
 except FileNotFoundError:pass

def notice(model,now=None):
 s=current(model)
 if not s:return ''
 now=time.time() if now is None else now;t=s.get('reset_at')
 if t is None:return 'Nous limit yanıtı verdi. Sağlayıcı sıfırlanma zamanı bildirmedi; kesin saat bilinmiyor. OAuth yenilemek kotayı sıfırlamaz.'
 clock=datetime.fromtimestamp(t,ZoneInfo('Europe/Istanbul')).strftime('%d.%m %H:%M:%S')
 if t>now:return 'Nous limitte. Sağlayıcının bildirdiği yeniden deneme zamanı: '+clock+' (Türkiye). OAuth yenilemek kotayı sıfırlamaz.'
 return 'Nous için bildirilen bekleme süresi doldu. Sonraki mesajında aynı model yeniden denenir; kotanın açıldığı garanti değildir.'

def blocked(model):
 s=current(model);return bool(s and s.get('reset_at') is not None and s['reset_at']>time.time())
