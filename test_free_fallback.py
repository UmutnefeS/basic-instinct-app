import os
os.environ['DATABASE_URL']='sqlite:///:memory:'
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace as NS
sys.path.insert(0,str(Path(__file__).parent/'apps/api'))
from app import free_fallback as f
from app.agent import root

class FallbackTests(unittest.TestCase):
    def test_order_and_exclusions(self):
        with patch.object(f,'provider_key',return_value='fake'),patch.object(f,'openrouter_free_models',return_value=('x:free',)):
            out=list(f.candidates(('milionseek','x','fake','deepseek-v4.1-flash-free')))
        self.assertEqual([x[0] for x in out],['milionseek']+['nous']*5+['openrouter','milionseek'])
        self.assertTrue(all(x[3].endswith(':free') or x[3].endswith('-free') for x in out))
        self.assertFalse(any(x[0] in ['groq','gemini','ninerouter','deepai','selora'] for x in out))
    def test_catalog_failure_fails_closed(self):
        with patch.object(f,'_CACHE',(0,())),patch.object(f.httpx,'Client',side_effect=RuntimeError()):
            self.assertEqual(f.openrouter_free_models(),())
    def test_http_empty_truncated_invalid_are_failures(self):
        for data,status in [({'choices':[]},200),({'choices':[{'message':{'content':''}}]},200),({'choices':[{'message':{'content':'cut'},'finish_reason':'length'}]},200),({},503)]:
            with patch.object(root.httpx,'Client') as client:
                response=client.return_value.__enter__.return_value.post.return_value;response.json.return_value=data;response.status_code=status
                with self.assertRaises(root._ProviderDown):root._chat_loop(None,None,[], 'milionseek','https://invalid','fake','deepseek-v4.1-flash-free')
    def test_no_restart_after_tool_effect(self):
        with patch.object(root.httpx,'Client') as client,patch.dict(root.DISPATCH,{'fake':lambda *a,**k:{'ok':True}}):
            response=NS(status_code=200,json=lambda:{'choices':[{'message':{'tool_calls':[{'id':'1','function':{'name':'fake','arguments':'{}'}}]}}]})
            client.return_value.__enter__.return_value.post.side_effect=[response,TimeoutError()]
            result=root._chat_loop(None,NS(id='fake'),[], 'milionseek','https://invalid','fake','deepseek-v4.1-flash-free')
            self.assertIn('tekrarlamamak',result)
    def test_catalog_only_zero_pricing(self):
        data={'data':[{'id':'good:free','pricing':{'prompt':'0','completion':'0'}},{'id':'bad:free','pricing':{'prompt':'1','completion':'0'}},{'id':'unknown:free','pricing':None}]}
        with patch.object(f,'_CACHE',(0,())),patch.object(f.httpx,'Client') as client:
            client.return_value.__enter__.return_value.get.return_value.json.return_value=data
            self.assertEqual(f.openrouter_free_models(),('good:free',))

if __name__=='__main__':unittest.main()
