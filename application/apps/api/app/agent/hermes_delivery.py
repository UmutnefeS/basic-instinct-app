import json, os, shlex, shutil, zipfile
from pathlib import Path

ALLOWED={'.py','.html','.htm','.css','.js','.ts','.tsx','.jsx','.json','.md','.txt','.csv','.pdf','.png','.jpg','.svg','.xlsx','.docx','.pptx'}
def build_manifest(work, jobs, jid, exit_code=0):
    work=Path(work).resolve();jobs=Path(jobs);files=[];total=0
    for p in sorted(work.rglob('*')):
        rel=p.relative_to(work)
        if any(x.startswith('.') or x in {'node_modules','__pycache__','venv'} for x in rel.parts):continue
        if p.is_symlink() or not p.is_file() or p.suffix.lower() not in ALLOWED:continue
        if p.resolve().is_relative_to(work) and p.stat().st_size<=10_000_000 and len(files)<40 and total+p.stat().st_size<=20_000_000:
            files.append(p);total+=p.stat().st_size
    names=[str(p.relative_to(work)) for p in files]
    if exit_code:
        summary='Görev başarıyla tamamlanamadı. Ham işlem günlüğü sohbete gönderilmedi. Yeniden deneyebiliriz.';status='error'
    elif not files:
        summary='İşlem sona erdi, ancak gönderilebilecek bir çıktı dosyası bulunamadı. Sonucun hazır olduğu doğrulanamadı.';status='no_artifact'
    else:
        status='done'; html=next((n for n in names if n.endswith(('.html','.htm'))),None)
        py=next((n for n in names if n.endswith('.py') and not Path(n).name.startswith('test')),None)
        if html: usage='Nasıl açılır: '+html+' dosyasını indirip tarayıcınızda açın.'
        elif py: usage='Nasıl çalıştırılır: Python 3 ile '+shlex.quote(py)+' dosyasını açın. Terminal: python3 '+shlex.quote(py)+'. Grafik arayüz varsa masaüstü gerekir.'
        else:usage='Kullanım: Ekteki dosyayı indirin. Birden fazla dosya varsa ZIP arşivini önce çıkarın; varsa README dosyasını okuyun.'
        summary='Dosyalar hazırlandı.\nDosya'+('lar' if len(names)>1 else '')+': '+', '.join(names[:8])[:650]+'\n'+usage[:700]+'\nÇalışma/test sonucu bu bildirimde doğrulanmış sayılmaz.'
    artifact=None
    if files and exit_code==0:
        dest=jobs/(jid+'.delivery');dest.mkdir(exist_ok=True)
        if len(files)==1:
            target=dest/files[0].name;shutil.copyfile(files[0],target)
        else:
            target=dest/(jid+'.zip')
            with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
                for p in files:z.write(p,str(p.relative_to(work)))
        artifact=str(target.relative_to(jobs))
    data={'status':status,'summary':summary[:1800],'files':names,'artifact':artifact,'exit_code':exit_code}
    tmp=jobs/(jid+'.summary.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False));tmp.replace(jobs/(jid+'.summary.json'));return data

def format_result(res):
    if res.get('status')=='done' and res.get('summary'):
        return str(res['summary'])[:1800]
    if res.get('status')=='timeout':return 'Görev henüz bitmedi. Hazır olduğu doğrulanmadan tamamlandı demeyeceğim.'
    return 'Görev tamamlanamadı veya kullanılabilir dosya üretilemedi. Ham kod ve işlem günlüğü sohbete gönderilmedi.'

def telegram_chunks(text, limit=4000):
    chunk='';units=0
    for char in str(text):
        n=2 if ord(char)>65535 else 1
        if units+n>limit:
            yield chunk;chunk='';units=0
        chunk+=char;units+=n
    if chunk:yield chunk
