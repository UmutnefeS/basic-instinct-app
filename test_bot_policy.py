import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent/'apps/api'))
from app.routers import bot_policy as p, bot_group as b


def msg(text='@Instinctbasic_bot test',bot=False,uid=None):
    return {'chat':{'id':p.CHAT_ID,'type':'supergroup'},'from':{'id':uid or ('9115171687' if bot else p.OWNER_ID),'is_bot':bot},'text':text,'date':int(time.time()),'message_id':100}


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.old=p.DB_PATH;p.DB_PATH=self.tmp.name+'/state.sqlite'
    def tearDown(self):p.DB_PATH=self.old;self.tmp.cleanup()
    def test_first_only(self):
        self.assertFalse(p.first_is_self(msg('@Instinctbig_bot @Instinctbasic_bot hello')))
        self.assertTrue(p.first_is_self(msg('@Instinctbasic_bot_bot @Hermes_render_bot hello')))
    def test_owner_only_relay(self):
        text='@Instinctbasic_bot @Hermes_render_bot a dünyanın en uzun nehri hangisidir diye sorarmisin'
        self.assertEqual(p.relay_plan(msg(text)),(['hermes_render_bot'],'dünyanın en uzun nehri hangisidir diye'))
        for m in [msg(text,bot=True),msg(text,uid='123')]:self.assertIsNone(p.relay_plan(m))
        m=msg(text);m['chat']['id']=0;self.assertIsNone(p.relay_plan(m))
    def test_split_reply_and_once(self):
        m=msg('@Instinctbasic_bot @Hermes_render_bot ve @Instinctbig_bot a saati sorarmisin')
        sends=[]
        def send(cid,text,reply):
            sends.append((cid,text,reply));return {'ok':True,'result':{'message_id':len(sends)+200}}
        with patch('app.relay_model_rewrite.rewrite_request',return_value='Saat kaç?'):
            self.assertTrue(p.handle_owner_relay(m,send));p.handle_owner_relay(m,send)
        self.assertEqual(len(sends),2)
        self.assertTrue(all(t.count('@')==1 and r==100 for _,t,r in sends))
    def test_bot_answer_not_relay(self):
        sends=[];m=msg('@Instinctbasic_bot soru?',bot=True)
        with patch.object(b,'_model_reply',return_value='@Instinctbig_bot Nil Nehri.'):
            b.handle_bot_message(m,lambda c,t,r:sends.append((c,t,r)))
            b.handle_bot_message(m,lambda *x:sends.append(x))
        self.assertEqual(len(sends),1);self.assertNotIn('@',sends[0][1]);self.assertNotIn('[hop:',sends[0][1]);self.assertEqual(sends[0][2],100)
    def test_wrong_bot_and_no_mention_silent(self):
        with patch.object(b,'_model_reply') as call:
            for m in [msg('hello',bot=True),msg('@Instinctbig_bot @Instinctbasic_bot hello',bot=True),msg(bot=True,uid='123')]:b.handle_bot_message(m,lambda *x:None)
            call.assert_not_called()
    def test_hop_limit(self):
        m=msg(bot=True)
        b.record_send({'ok':True,'result':{'message_id':42}},m,hop=4)
        m['reply_to_message']={'message_id':42}
        self.assertFalse(b.reserve(m,'hello'))
    def test_content_duplicate(self):
        m=msg(bot=True);self.assertTrue(b.reserve(m,'same'))
        m['message_id']=101
        self.assertFalse(b.reserve(m,'same'))
    def test_clock_from_zoneinfo(self):
        self.assertIn('İstanbul saati',p.clock_answer('@Instinctbasic_bot Saat kaç?'))
        self.assertEqual(p.istanbul_now().utcoffset().total_seconds(),10800)
    def test_webhook_send_has_reply_anchor(self):
        text=Path('apps/api/app/routers/telegram.py').read_text()
        self.assertIn('payload["reply_to_message_id"] = reply_to',text)
        self.assertIn('message = update.get("message")',text)
    def test_shared_validator_identical(self):
        from app.relay_rewrite_validation import valid_rewrite
        self.assertTrue(valid_rewrite('bana hangi saatte olduğumuzu sor','Saat kaç?'))
        self.assertFalse(valid_rewrite('2 elma al','3 elma al'))
    def test_rate_and_gap(self):
        self.assertTrue(b.reserve(msg(bot=True),'one'))
        m=msg(bot=True);m['message_id']=102
        self.assertFalse(b.reserve(m,'two'))
    def test_past_and_edited_relay_rejected(self):
        m=msg('@Instinctbasic_bot @Hermes_render_bot selam de');m['date']=int(time.time())-121
        self.assertIsNone(p.relay_plan(m));m['date']=int(time.time());m['edit_date']=m['date'];self.assertIsNone(p.relay_plan(m))

if __name__=='__main__':unittest.main()
