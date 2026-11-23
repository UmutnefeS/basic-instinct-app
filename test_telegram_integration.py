"""Webhook integration checks with real app imports, no network traffic."""
import os
os.environ['DATABASE_URL']='sqlite:///:memory:'
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).parent/'apps/api'))
from app.routers import telegram as t
from app import providers

class WebhookTests(unittest.TestCase):
    def test_send_reply_to_api(self):
        with patch.object(t,'_api',return_value={'ok':True}) as api:
            t._send('fake',-1,'hello',reply_to=123)
            self.assertEqual(api.call_args.args[2]['reply_to_message_id'],123)
            self.assertNotIn('reply_markup',api.call_args.args[2])
    def test_mention_second_suppresses_before_database(self):
        s=NS(telegram_allowlist=['5080185444'],telegram_bot_username='Instinctbasic_bot')
        m={'chat':{'id':-1002498879871,'type':'supergroup'},'from':{'id':5080185444},'text':'@Hermes_render_bot @Instinctbasic_bot hello'}
        with patch.object(t,'SessionLocal') as db:
            self.assertEqual(t._handle_message(s,m),{'ok':True});db.assert_not_called()
    def test_owner_relay_before_root_private_context(self):
        s=NS(telegram_allowlist=['5080185444'],telegram_bot_username='Instinctbasic_bot',telegram_bot_token='fake')
        m={'chat':{'id':-1002498879871,'type':'supergroup'},'from':{'id':5080185444},'text':'@Instinctbasic_bot @Hermes_render_bot hello de'}
        with patch.object(t.bot_policy,'handle_owner_relay',return_value=True),patch.object(t,'SessionLocal') as db,patch.object(t.root,'run') as root:
            t._handle_message(s,m);db.assert_not_called();root.assert_not_called()
    def test_bot_send_reply_separate_message(self):
        s=NS(telegram_bot_token='fake')
        def fake(message,send):return send(-1,'answer',100)
        with patch.object(t.bot_group,'handle_bot_message',side_effect=fake),patch.object(t,'_api',return_value={'ok':True}) as api:
            t._handle_bot_message(s,{})
            self.assertEqual(api.call_args.args[1],'sendMessage');self.assertEqual(api.call_args.args[2]['reply_to_message_id'],100)
    def test_closed_providers_not_selected(self):
        for pid in ['selora','deepai']:
            user=NS(model_provider=pid,model_name=providers.PROVIDERS[pid]['models'][0])
            s=NS(openai_base_url='default',openai_api_key='fake',openai_model='default')
            self.assertNotEqual(providers.selection(user,s)[0],pid)
    def test_dedup_rollover_no_ordereddict_error(self):
        with patch.object(t,'_SEEN_UPDATE_IDS',dict.fromkeys(range(2000))):
            self.assertFalse(t._update_seen({'update_id':2001}));self.assertTrue(t._update_seen({'update_id':2001}))

if __name__=='__main__':unittest.main()
