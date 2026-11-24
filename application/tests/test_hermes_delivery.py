import asyncio, tempfile, json, os, uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from app.agent.hermes_delivery import build_manifest,format_result,telegram_chunks
from app.agent import tools as T,root as R

async def main():
  with tempfile.TemporaryDirectory() as temp:
    base=Path(temp); work=base/'work';jobs=base/'jobs';work.mkdir();jobs.mkdir()
    (work/'calculator.html').write_text('<!doctype html><title>Hesap makinesi</title><input><button>Hesapla</button>')
    (work/'.env').write_text('NOT_TO_SEND');(work/'escape.py').symlink_to('/etc/passwd')
    data=build_manifest(work,jobs,'job-fixture')
    assert data['files']==['calculator.html'];assert (jobs/data['artifact']).read_bytes()==(work/'calculator.html').read_bytes()
    assert 'tarayıcınızda' in data['summary']
    (work/'README.md').write_text('HTML dosyasını tarayıcıda açın.')
    multi=build_manifest(work,jobs,'job-multi');assert multi['artifact'].endswith('.zip')
    import zipfile
    with zipfile.ZipFile(jobs/multi['artifact']) as z:assert sorted(z.namelist())==['README.md','calculator.html']
    assert build_manifest(work,jobs,'job-fail',1)['status']=='error'
    assert 'diff' not in format_result({'status':'done','output':'+ raw code\n'*3000})
    print('HTML_BYTES_ZIP_SAFE_PATHS_ERROR_FALLBACK:PASS')
    jid='job-12345678';build_manifest(work,jobs,jid)
    calls=[];fail=[False]
    class FakeClient:
      def __init__(self,*a,**k):pass
      async def __aenter__(self):return self
      async def __aexit__(self,*a):pass
      async def post(self,url,**kw):
        if 'files' in kw:
          f=kw['files']['document'];assert f[1].read();assert kw['data']['chat_id']=='5080185444'
        calls.append((url,kw))
        return SimpleNamespace(status_code=500 if fail[0] else 200,json=lambda:{'ok':not fail[0]})
    db=SimpleNamespace(get=lambda *a:SimpleNamespace(phone='+905432034702',telegram_chat_id='5080185444'))
    with patch.dict(os.environ,HERMES_JOBS_DIR=str(jobs)),patch.object(uuid,'uuid4',return_value=SimpleNamespace(hex='12345678aaaa')),patch.object(T.httpx,'AsyncClient',FakeClient):
      res=await T.hermes_task(db,'owner','Hesap makinesi yap')
      assert res['document_sent'] and 'gönderildi' in format_result(res)
      assert any('sendDocument' in url for url,k in calls)
      fail[0]=True;res=await T.hermes_task(db,'owner','Hesap makinesi yap');assert not res['document_sent'] and 'gönderilemedi' in format_result(res)
      fail[0]=False;calls.clear();text='😀'*5000+'a'*5000
      await R.tg_send_message('5080185444',text)
      chunks=[k['json']['text'] for u,k in calls]
      assert ''.join(chunks)==text and all(len(x.encode('utf-16-le'))//2<=4000 for x in chunks)
      print('REAL_HANDLER_MULTIPART_DOCUMENT_SUCCESS_FAILURE:PASS')
      print('TELEGRAM_4000_UTF16_CHUNKS_EMOJI_NO_DATA_LOSS:PASS')
      print('SAMPLE_SUMMARY:',format_result({'status':'done','summary':data['summary']}))
asyncio.run(main());print('DELIVERY_TEST_EXIT:0')
