import os
os.environ['DATABASE_URL']='sqlite:///:memory:'
import sys,unittest,hashlib
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent/'apps/api'))
from app.routers import telegram as t
from app.db import init_db,SessionLocal
from app.models import User

class CallbackTests(unittest.TestCase):
 def setUp(self):
  init_db()
  with SessionLocal() as db:
   db.query(User).delete();db.add(User(id='testowner',telegram_user_id='5080185444',display_name='Test',model_provider='nous',model_name='meituan/longcat-2.5:free'));db.commit()
  self.settings=NS(telegram_bot_token='fake',telegram_allowlist=['5080185444'],public_base_url='https://example.invalid',openai_model='default',openai_base_url='default',openai_api_key='fake')
 def call(self,data,uid=5080185444):
  cb={'id':'fake','data':data,'from':{'id':uid},'message':{'chat':{'id':-1002498879871},'message_id':100}}
  with patch.object(t,'_edit',return_value={'ok':True}) as edit,patch.object(t,'_answer',return_value={'ok':True}) as answer,patch.object(t,'provider_key',return_value='fake'):
   result=t._handle_callback(self.settings,cb)
   return result,edit,answer
 def test_provider_opens_models(self):
  r,e,a=self.call('m:p:milionseek');self.assertEqual(r,{'ok':True});e.assert_called_once();self.assertIn('deepseek-v4.1-flash-free',str(e.call_args));a.assert_called_once()
 def test_select_persists_database(self):
  r,e,a=self.call('m:s:milionseek:h'+hashlib.sha256(b'deepseek-v4.1-flash-free').hexdigest()[:12])
  with SessionLocal() as db:
   u=db.get(User,'testowner');self.assertEqual((u.model_provider,u.model_name),('milionseek','deepseek-v4.1-flash-free'))
  e.assert_called_once();self.assertIn('Kaydedildi',str(a.call_args))
 def test_back(self):
  r,e,a=self.call('m:back');e.assert_called_once();a.assert_called_once()
 def test_unverified_provider_cannot_select(self):
  for data in ['m:p:selora','m:s:deepai:0']:
   r,e,a=self.call(data);e.assert_not_called();self.assertTrue(any(x in str(a.call_args) for x in ['doğrulanmadığı','Bilinmeyen model']))
 def test_unauthorized_no_database_write(self):
  r,e,a=self.call('m:s:milionseek:0',123);e.assert_not_called()
  with SessionLocal() as db:self.assertEqual(db.get(User,'testowner').model_provider,'nous')
 def test_unknown_model(self):
  r,e,a=self.call('m:s:milionseek:999');e.assert_not_called();self.assertIn('Bilinmeyen model',str(a.call_args))
 def test_unbound_user(self):
  self.settings.telegram_allowlist=[]
  r,e,a=self.call('m:p:milionseek',123);e.assert_not_called();self.assertIn('bağla',str(a.call_args))

if __name__=='__main__':unittest.main()
