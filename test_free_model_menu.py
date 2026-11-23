import os,sys,unittest,hashlib
os.environ['DATABASE_URL']='sqlite:///:memory:'
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace as NS
sys.path.insert(0,str(Path(__file__).parent/'apps/api'))
from app.providers import visible_models,PROVIDERS,selection
from app.routers import telegram as t
class MenuTests(unittest.TestCase):
 def test_phone_nous_exact(self):
  self.assertEqual(visible_models('nous'),('upstage/solar-mini4:free','tencent/hy4-flash:free','stepfun/step-3.7-flash:free','meituan/longcat-2.5:free'))
 def test_unverified_hidden(self):
  for pid in ['groq','gemini','ninerouter','deepai','selora']:self.assertEqual(visible_models(pid),())
 def test_or_verified_only(self):
  with patch('app.free_fallback.openrouter_free_models',return_value=('inclusionai/ling-3.2-flash:free',)):
   self.assertEqual(visible_models('openrouter'),('inclusionai/ling-3.2-flash:free',))
 def test_keyboard_stable_no_qwen(self):
  rows=t._model_keyboard('nous');self.assertNotIn('qwen',str(rows));self.assertTrue(all(len(r[0]['callback_data'].encode())<64 for r in rows));self.assertIn(':h',rows[0][0]['callback_data'])
 def test_saved_selection_untouched(self):
  u=NS(model_provider='nous',model_name='qwen/qwen4-max:free');s=NS(openai_model='default',openai_base_url='default',openai_api_key='fake')
  self.assertEqual(selection(u,s)[3],'qwen/qwen4-max:free');self.assertNotIn('qwen',t._menu_text(u,s))
if __name__=='__main__':unittest.main()
