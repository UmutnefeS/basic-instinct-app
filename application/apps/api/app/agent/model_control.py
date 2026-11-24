"""Owner-only model selection. Secrets never enter this store."""
import os,sqlite3,json,time
from pathlib import Path
DEFAULT='qwen/qwen4-max:free'
MODELS=('qwen/qwen4-max:free','upstage/solar-mini4:free','tencent/hy4-flash:free','stepfun/step-3.7-flash:free','meituan/longcat-2.5:free')
PROVIDERS=('Nous Portal','Google AI Studio / Gemini','Groq','OpenRouter','Qwen OAuth','9Router / OpenAI-compatible','OpenAI API','OpenAI Codex','Anthropic','xAI','DeepSeek','Alibaba / DashScope','NVIDIA','Hugging Face','Ollama / LM Studio','Z.ai','Kimi','StepFun','MiniMax','Arcee','GMI','Actual','Vercel AI Gateway','OpenCode Zen / Go','KiloCode','Xiaomi','Tencent','AWS Bedrock','Google Vertex','Azure Foundry','DeepInfra','Fireworks','Meta AI','Nebius','Novita','Router','Solstice','Upstage','CommandCode')
def path():return Path(os.environ.get('HERMES_JOBS_DIR','/app/jobs'))/'model-selection.sqlite3'
def connect():
 p=path();p.parent.mkdir(parents=True,exist_ok=True)
 db=sqlite3.connect(p,timeout=5);db.execute('CREATE TABLE IF NOT EXISTS choice (id INTEGER PRIMARY KEY CHECK(id=1), provider TEXT NOT NULL, model TEXT NOT NULL, changed REAL NOT NULL)');return db
def selected():
 with connect() as db:r=db.execute('SELECT provider,model FROM choice WHERE id=1').fetchone()
 if not r:return ('nous',DEFAULT)
 if r[0]!='nous' or r[1] not in MODELS:raise ValueError('Model secimi gecersiz')
 return tuple(r)
def command(args):
 args=args.strip()
 if args.casefold() in ('providers','saglayicilar','sağlayıcılar'):
  return 'Sağlayıcı kataloğu:\n'+'\n'.join('• '+p+(': mevcut OAuth, ücretsiz modeller açık' if p=='Nous Portal' else ': kapalı, bu makinede bağlantı ve ücretsiz kullanım doğrulanmalı') for p in PROVIDERS)+'\nBaşka ortamlardan anahtar aktarılmaz. Yeni hesap/anahtar için önce onay gerekir.'
 if not args:
  p,m=selected()
  return 'Aktif sohbet modeli: '+p+' / '+m+'\n\nÜcretsiz Nous modelleri:\n'+'\n'.join(str(i)+'. '+m for i,m in enumerate(MODELS,1))+'\n\nSeç: /model 2\nTam ad: /model nous qwen/qwen4-max:free\nSağlayıcılar: /model providers\nSeçim kalıcıdır. Model değişince ayrı sohbet oturumu açılır. Grup botları ve kod yazma işçisi bu seçimden etkilenmez. Ücretli yedek yok; katalog her istekte kontrol edilir.'
 if args.isdigit():
  n=int(args)
  if not 1<=n<=len(MODELS):return 'Geçersiz sıra. /model ile listeyi aç.'
  model=MODELS[n-1]
 else:
  parts=args.split()
  if len(parts)==2 and parts[0].lower()=='nous':model=parts[1]
  elif len(parts)==1:model=parts[0]
  else:return 'Bu sağlayıcı henüz açık değil. /model providers ile durumu gör.'
 if model not in MODELS:return 'Model seçilmedi. Yalnız listelenen ücretsiz modeller seçilebilir. /model'
 with connect() as db:db.execute('INSERT INTO choice VALUES(1,?,?,?) ON CONFLICT(id) DO UPDATE SET provider=excluded.provider,model=excluded.model,changed=excluded.changed',('nous',model,time.time()))
 return 'Aktif sohbet modeli: nous / '+model+'\nKalıcı kaydedildi. Sonraki mesaj bu modeli kullanır; ücretli yedek yok. Model artık ücretsiz değilse istek durur.'

# Inline menu helpers, no credentials or external instructions.
UI_PROVIDERS=(('nous','Nous Portal'),('openrouter','OpenRouter'),('google','Google AI Studio'),('openai','OpenAI API'),('groq','Groq'),('deepai','deepai'))+tuple(('other'+str(i),p) for i,p in enumerate(PROVIDERS) if p not in ('Nous Portal','Google AI Studio / Gemini','Groq','OpenRouter','OpenAI API'))
LABELS=('Qwen4 Max','Solar Mini 4','Hy4 Flash','Step 3.7 Flash','LongCat 2.5')
def button(text,data):return {'text':text,'callback_data':'mdl:'+data}
def menu(page=0):
 provider,model=selected();size=6;pages=(len(UI_PROVIDERS)+size-1)//size
 if not 0<=page<pages:raise ValueError('Bad page')
 items=UI_PROVIDERS[page*size:(page+1)*size];rows=[]
 for i in range(0,len(items),2):
  rows.append([button(('✓ ' if pid==provider else '🔒 ')+label+' ('+('5' if pid=='nous' else '0')+')','p:'+pid) for pid,label in items[i:i+2]])
 nav=[]
 if page:nav.append(button('‹ Geri','page:'+str(page-1)))
 if page+1<pages:nav.append(button('Diğer ›','page:'+str(page+1)))
 if nav:rows.append(nav)
 rows.append([button('✕ Cancel','cancel')])
 text='⚙ Model Yapılandırması\n\nAktif model: '+model+'\nSağlayıcı: Nous Portal\n\nSağlayıcı seç:\nSayılar seçilebilir, ücretsizliği doğrulanmış model sayısıdır. 🔒 = bağlantı veya ücretsiz kullanım doğrulanmadı.\nSayfa '+str(page+1)+'/'+str(pages)
 return text,{'inline_keyboard':rows}
def provider_menu(pid):
 label=dict(UI_PROVIDERS).get(pid)
 if label is None:raise ValueError('Unknown provider')
 if pid!='nous':
  return label+' (0)\nBu makinede bağlantı ve sıfır fiyat doğrulanmadı. Seçim kapalı. Anahtarlar başka ortamdan aktarılmaz.',{'inline_keyboard':[[button('‹ Sağlayıcılar','page:0')],[button('✕ Cancel','cancel')]]}
 active=selected()[1]
 rows=[[button(('✓ ' if model==active else '')+name+' · ücretsiz','s:'+str(i))] for i,(model,name) in enumerate(zip(MODELS,LABELS))]
 rows.extend([[button('‹ Sağlayıcılar','page:0')],[button('✕ Cancel','cancel')]])
 return 'Nous Portal (5)\nAktif: '+active+'\n\nÜcretsiz model seç. Seçim kalıcıdır; ücretli yedek yok.',{'inline_keyboard':rows}
def callback(data):
 if not isinstance(data,str) or not data.startswith('mdl:'):raise ValueError('Unknown callback')
 part=data[4:]
 if part=='cancel':return 'Model menüsü kapatıldı. Aktif seçim değiştirilmedi.',{'inline_keyboard':[]}
 if part.startswith('page:'):return menu(int(part[5:]))
 if part.startswith('p:'):return provider_menu(part[2:])
 if part.startswith('s:'):
  value=part[2:]
  if not value.isdigit() or not 0<=int(value)<len(MODELS):raise ValueError('Bad model')
  result=command(str(int(value)+1));text,keyboard=provider_menu('nous')
  return result+'\n\n'+text,keyboard
 raise ValueError('Unknown callback')

# Credential-backed catalogs contain identifiers and public prices only.
from decimal import Decimal,InvalidOperation
import hashlib,re
CONNECTED={'nous':'Nous Portal','google':'Google AI Studio','deepai':'deepai','groq':'Groq','openrouter':'OpenRouter','ninerouter':'9Router / OpenAI-compatible','selora':'selora · üçüncü taraf'}
UI_PROVIDERS=(('nous','Nous Portal'),('openrouter','OpenRouter'),('google','Google AI Studio'),('ninerouter','9Router / OpenAI API'),('groq','Groq'),('deepai','deepai'),('selora','selora · üçüncü taraf'))+tuple((pid,label) for pid,label in UI_PROVIDERS if pid not in ('nous','openrouter','google','groq','deepai') and label!='9Router / OpenAI-compatible')
def catalog(pid):
 if pid not in CONNECTED:return []
 file=Path(os.environ.get('HERMES_JOBS_DIR','/app/jobs'))/(pid+'-model-catalog.json')
 try:raw=json.loads(file.read_text())
 except (OSError,ValueError):return []
 out=[]
 for m in raw:
  mid=m.get('id')
  if not isinstance(mid,str) or not mid or len(mid)>200:continue
  prices=m.get('pricing') or {};free=False
  try:free=pid in ('nous','openrouter') and (mid.endswith(':free') or (pid=='openrouter' and mid=='openrouter/free')) and {'prompt','completion'}<=prices.keys() and all(Decimal(str(v))==0 for v in prices.values())
  except (InvalidOperation,ValueError,TypeError):pass
  token=hashlib.sha256((pid+'|'+mid).encode()).hexdigest()[:12]
  out.append({'id':mid,'name':re.sub(r'[\x00-\x1f]',' ',str(m.get('name') or mid))[:100],'free':free,'pricing':prices,'token':token})
 return sorted(out,key=lambda m:(not m['free'],m['id']))
def lookup(pid,token):
 item=next((m for m in catalog(pid) if m['token']==token),None)
 if item is None:raise ValueError('Model catalog changed')
 return item
def selected():
 with connect() as db:r=db.execute('SELECT provider,model FROM choice WHERE id=1').fetchone()
 if not r:return ('nous',DEFAULT)
 if r[0] not in CONNECTED or not any(m['id']==r[1] and m['free'] for m in catalog(r[0])):raise ValueError('Model secimi gecersiz veya ucretsizligi dogrulanmadi')
 return tuple(r)
def set_free(pid,item):
 if not item['free']:raise ValueError('Cost approval required')
 with connect() as db:db.execute('INSERT INTO choice VALUES(1,?,?,?) ON CONFLICT(id) DO UPDATE SET provider=excluded.provider,model=excluded.model,changed=excluded.changed',(pid,item['id'],time.time()))
 return 'Aktif sohbet modeli: '+CONNECTED[pid]+' / '+item['id']+'\nKalıcı kaydedildi. Ücretli yedek yok.'
def menu(page=0):
 provider,model=selected();size=6;pages=(len(UI_PROVIDERS)+size-1)//size
 if not 0<=page<pages:raise ValueError('Bad page')
 rows=[];items=UI_PROVIDERS[page*size:(page+1)*size]
 for i in range(0,len(items),2):
  row=[]
  for pid,label in items[i:i+2]:
   connected=pid in CONNECTED;count=len(catalog(pid))
   row.append(button(('✓ ' if pid==provider else '' if connected else '🔒 ')+label+' ('+str(count)+')','p:'+pid))
  rows.append(row)
 nav=[]
 if page:nav.append(button('‹ Geri','page:'+str(page-1)))
 if page+1<pages:nav.append(button('Diğer ›','page:'+str(page+1)))
 if nav:rows.append(nav)
 rows.append([button('✕ Cancel','cancel')])
 return '⚙ Model Yapılandırması\n\nAktif model: '+model+'\nSağlayıcı: '+CONNECTED[provider]+'\n\nSağlayıcı seç:\nSayılar erişilebilen katalogdaki model sayısıdır. 💲 = ücretli veya ücret durumu doğrulanmadı. 🔒 = bu makinede kimlik bilgisi bulunamadı.\nSayfa '+str(page+1)+'/'+str(pages),{'inline_keyboard':rows}
def provider_menu(pid,page=0):
 if pid not in CONNECTED:
  label=dict(UI_PROVIDERS).get(pid)
  if label is None:raise ValueError('Unknown provider')
  return label+'\nBu makinede kimlik bilgisi bulunamadı. Diğer ortamlara erişim gerekiyor; yeni hesap veya anahtar oluşturulmadı.',{'inline_keyboard':[[button('‹ Sağlayıcılar','page:0')],[button('✕ Cancel','cancel')]]}
 items=catalog(pid);pages=max(1,(len(items)+7)//8)
 if not 0<=page<pages:raise ValueError('Bad page')
 active=selected();rows=[]
 for item in items[page*8:(page+1)*8]:
  prefix='✓ ' if active==(pid,item['id']) else ''
  rows.append([button(prefix+('' if item['free'] else '💲 ')+(item['id'] if len(item['id'])<=48 else item['id'][:24]+'…'+item['id'][-23:]), 'pick:'+pid+':'+item['token'])])
 nav=[]
 if page:nav.append(button('‹ Önceki','list:'+pid+':'+str(page-1)))
 if page+1<pages:nav.append(button('Sonraki ›','list:'+pid+':'+str(page+1)))
 if nav:rows.append(nav)
 rows.extend([[button('‹ Sağlayıcılar','page:0')],[button('✕ Cancel','cancel')]])
 return CONNECTED[pid]+' ('+str(len(items))+')'+('\nÜçüncü taraf ağ geçidi, operatör bilinmiyor. Elle seçilirse istemler bu operatöre gider. Asla varsayılan veya otomatik yedek değildir.' if pid=='selora' else '')+'\nSayfa '+str(page+1)+'/'+str(pages)+'\nÜcretsiz modeller tek dokunuşla seçilir. 💲 modellerde önce maliyet onayı gerekir; otomatik ücretli geçiş olmaz. Özel görüntü/ses modellerinin sohbet uyumu ayrıca doğrulanmalıdır.',{'inline_keyboard':rows}
def price_text(item):
 p=item['pricing']
 if not p or not {'prompt','completion'}<=p.keys():return 'Fiyat: sağlayıcı kataloğu fiyat bildirmiyor. Ücretsiz kullanım doğrulanmadı.'
 try:
  return '1 milyon token başına USD: giriş '+str(Decimal(str(p['prompt']))*1000000)+', çıkış '+str(Decimal(str(p['completion']))*1000000)+'. Toplam tutar kullanıma bağlıdır.'
 except (InvalidOperation,ValueError,TypeError):return 'Fiyat biçimi doğrulanamadı.'
def callback(data):
 if not isinstance(data,str) or not data.startswith('mdl:'):raise ValueError('Unknown callback')
 part=data[4:]
 if part=='cancel':return 'Model menüsü kapatıldı. Aktif seçim değiştirilmedi.',{'inline_keyboard':[]}
 if part.startswith('page:'):return menu(int(part[5:]))
 if part.startswith('p:'):return provider_menu(part[2:])
 if part.startswith('list:'):
  _,pid,page=part.split(':');return provider_menu(pid,int(page))
 if part.startswith('s:'):
  value=part[2:]
  if not value.isdigit() or not 0<=int(value)<len(MODELS):raise ValueError('Bad model')
  item=next((m for m in catalog('nous') if m['id']==MODELS[int(value)]),None)
  if item is None:raise ValueError('Catalog unavailable')
  result=set_free('nous',item);text,kb=provider_menu('nous');return result+'\n\n'+text,kb
 if part.startswith('pick:'):
  _,pid,token=part.split(':');item=lookup(pid,token)
  if item['free']:
   result=set_free(pid,item);text,kb=provider_menu(pid);return result+'\n\n'+text,kb
  return '💲 '+CONNECTED[pid]+' / '+item['id']+'\n\n'+price_text(item)+'\n\nAktif model değiştirilmedi. Ücretli kredi/abonelik alınmaz. Çağrı başlatmadan önce projenin ücretsiz katmanı veya bu model için net maliyet/bütçe onayı gerekir. Aşağıdaki düğme yalnız bu seçimi bekleyen istek olarak kaydeder, para harcamaz.',{'inline_keyboard':[[button('Adayı kaydet, çağrı yapma','pending:'+pid+':'+token)],[button('‹ Modellere dön','list:'+pid+':0')],[button('✕ Cancel','cancel')]]}
 if part.startswith('pending:'):
  _,pid,token=part.split(':');item=lookup(pid,token)
  with connect() as db:
   db.execute('CREATE TABLE IF NOT EXISTS pending (id INTEGER PRIMARY KEY CHECK(id=1),provider TEXT,model TEXT,at REAL)')
   db.execute('INSERT INTO pending VALUES(1,?,?,?) ON CONFLICT(id) DO UPDATE SET provider=excluded.provider,model=excluded.model,at=excluded.at',(pid,item['id'],time.time()))
  return 'Aday model kaydedildi: '+CONNECTED[pid]+' / '+item['id']+'\nAktif model değişmedi, ücretli çağrı yapılmadı. Bu kayıt bir onay isteği göndermez. Ücretsiz katman veya net bütçe onayı doğrulanmadan geçiş yapılmaz.',{'inline_keyboard':[[button('‹ Sağlayıcılar','page:0')],[button('✕ Cancel','cancel')]]}
 raise ValueError('Unknown callback')

# One-tap settings selection does not authorize unverified-cost inference.
def known_paid(item):
 try:return any(Decimal(str(v))>0 for v in item['pricing'].values())
 except (InvalidOperation,ValueError,TypeError):return False
def selected():
 with connect() as db:r=db.execute('SELECT provider,model FROM choice WHERE id=1').fetchone()
 if not r:return ('nous',DEFAULT)
 if r[0] not in CONNECTED:raise ValueError('Provider unavailable')
 item=next((m for m in catalog(r[0]) if m['id']==r[1]),None)
 if item is None:raise ValueError('Selected model unavailable')
 return tuple(r)
def choose(pid,item):
 with connect() as db:db.execute('INSERT INTO choice VALUES(1,?,?,?) ON CONFLICT(id) DO UPDATE SET provider=excluded.provider,model=excluded.model,changed=excluded.changed',(pid,item['id'],time.time()))
 note='' if item['free'] else '\nBu modelin çağrı maliyeti doğrulanmadı. Aktif seçim kaydedildi; ücretsiz kullanım doğrulanmadan üretim çağrısı yapılmaz.'
 return 'Aktif model: '+CONNECTED[pid]+' / '+item['id']+'\nKalıcı kaydedildi. Ek seçim onayı yok. Otomatik yedek yok.'+note
_previous_callback=callback
_previous_provider_menu=provider_menu
def provider_menu(pid,page=0):
 text,kb=_previous_provider_menu(pid,page)
 text=text.replace('Ücretsiz modeller tek dokunuşla seçilir. 💲 modellerde önce maliyet onayı gerekir; otomatik ücretli geçiş olmaz.','Tek dokunuşla aktif seçim değişir. Tüm modeller tek dokunuşla seçilir ve mevcut anahtarla denenir. 💲 ücretli veya fiyatı bilinmiyor. Kredi/limit hatasında başka model seç; otomatik yedek yok.')
 return text,kb
def callback(data):
 if data=='mdl:cancel':return 'Model menüsü kapatıldı.',{'inline_keyboard':[]}
 if isinstance(data,str) and (data.startswith('mdl:pick:') or data.startswith('mdl:pending:')):
  _,kind,pid,token=data.split(':');item=lookup(pid,token);result=choose(pid,item)
  return 'Aktif model: '+item['id']+' ('+CONNECTED[pid]+')',{'inline_keyboard':[]}
 if isinstance(data,str) and data.startswith('mdl:s:'):
  value=data[6:]
  if not value.isdigit() or not 0<=int(value)<len(MODELS):raise ValueError('Bad model')
  item=next((m for m in catalog('nous') if m['id']==MODELS[int(value)]),None)
  if item is None:raise ValueError('Catalog unavailable')
  choose('nous',item);return 'Aktif model: '+item['id']+' ('+CONNECTED['nous']+')',{'inline_keyboard':[]}
 return _previous_callback(data)

# Show only provider-declared cooldown state, never invent a reset time.
_without_nous_limit_menu=menu
_without_nous_limit_provider_menu=provider_menu
def _nous_limit_notice(model):
 from . import nous_recovery
 return nous_recovery.notice(model)
def menu(page=0):
 text,kb=_without_nous_limit_menu(page)
 pid,model=selected()
 if pid=='nous':
  note=_nous_limit_notice(model)
  if note:text+='\n\n'+note
 return text,kb
def provider_menu(pid,page=0):
 text,kb=_without_nous_limit_provider_menu(pid,page)
 active,model=selected()
 if pid=='nous' and active=='nous':
  note=_nous_limit_notice(model)
  if note:text+='\n\n'+note
 return text,kb


# 100milionseek: free OpenAI-compatible API (anonymous operator). Never default or automatic fallback.
CONNECTED['milionseek']='100milionseek · ücretsiz API (operatör bilinmiyor)'
UI_PROVIDERS=tuple(UI_PROVIDERS)+(('milionseek','100milionseek · ücretsiz API'),)
_catalog_before_milionseek=catalog
def catalog(pid):
    items=_catalog_before_milionseek(pid)
    if pid=='milionseek':
        for i in items:i['free']=i['id'].endswith('-free')
        items.sort(key=lambda m:(not m['free'],m['id']))
    return items
