import tempfile
from urllib.parse import urlsplit, parse_qs
import unittest
from pathlib import Path
from unittest.mock import patch
from bot import Bot
from yapwrapped.groups import Groups


class TestInvites(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.calls=[]
        self.open()

    def open(self,owner=1):
        info={'username':'TestBot','id':48}
        self.g=Groups(Path(self.tmp.name)/'db.sqlite3',info,self.api,member_key=b'test')
        self.addCleanup(self.g.db.close)
        self.bot=Bot(self.api,owner=owner,groups=self.g)

    def api(self,method,**kwargs):
        self.calls.append((method,kwargs))
        if method != 'sendMediaGroup':
            return True
        return [{'message_id':n,'photo':[{'file_id':f"{kwargs['chat_id']}-{n}"}]} for n in range(10)]

    def send(self,uid,text):
        self.calls.clear()
        self.bot.handle({'message':{'chat':{'type':'private','id':uid},
                            'from':{'id':uid},'text':text}})
        return self.calls[-1][1].get('text','') if self.calls else ''

    def invite(self):
        text=self.send(1,'/invite')
        self.assertIn('https://t.me/TestBot?start=join_',text)
        payload=text.split('?start=')[1]
        self.assertLessEqual(len(payload),64)
        return '/start '+payload

    def test_share_and_capacity(self):
        link = self.invite()
        args = self.calls[-1][1]
        url = urlsplit(args['reply_markup']['inline_keyboard'][0][0]['url'])
        self.assertEqual((url.scheme,url.netloc,url.path),('https','t.me','/share/url'))
        params = parse_qs(url.query)
        self.assertEqual(params['url'], ['https://t.me/TestBot?start='+link.split()[1]])
        self.assertIn('/demo',params['text'][0])
        for _ in range(29):
            self.invite()
        self.assertIn('limit',self.send(1,'/invite'))
        self.send(2,link)
        self.assertIn('29 pending · 0 spots',self.send(1,'/friends'))
        self.send(1,'/cancelinvites')
        self.assertIn('0 pending · 29 spots',self.send(1,'/friends'))

    def open_help_topic(self, uid, topic):
        self.calls.clear()
        self.bot.handle({'callback_query':{'id':'test','from':{'id':uid},
            'message':{'message_id':77,'chat':{'type':'private','id':uid}},
            'data':'help:'+topic}})
        self.assertEqual([name for name,_ in self.calls],['answerCallbackQuery','editMessageText'])
        self.assertEqual(self.calls[-1][1]['message_id'],77)
        return self.calls[-1][1]['text']

    def test_help_menu_and_owner_controls(self):
        home = self.send(1,'/help')
        self.assertIn('/invite',home)
        self.assertIn('/demo',home)
        self.assertNotIn('/revoke',home)
        self.assertIn('/revoke',self.open_help_topic(1,'owner'))
        self.assertEqual(home,self.open_help_topic(1,'home'))
        self.send(2,self.invite())
        friend = self.send(2,'/help@TestBot')
        self.assertIn('/leave',friend)
        self.assertNotIn('/invite',friend)
        self.assertNotIn('help:owner',str(self.calls[-1]))
        self.assertEqual(friend,self.open_help_topic(2,'owner'))
        self.assertIn('/save',self.open_help_topic(2,'recap'))
        self.assertIn('/insights',self.open_help_topic(2,'recap'))
        self.assertIn('/wrapped',self.open_help_topic(2,'group'))
        self.assertIn('Telegram',self.open_help_topic(2,'privacy'))
        self.assertEqual(friend,self.open_help_topic(2,'home'))
        self.assertFalse(self.bot.sessions)

    def test_help_does_not_grant_access(self):
        link = self.invite()
        self.assertIn('fresh invite', self.send(2,link.replace('/start','/help')))
        self.assertFalse(self.send(2,'/demo'))
        self.assertIn('Welcome',self.send(2,link))

    def test_group_help(self):
        self.bot.handle({'message':{'chat':{'type':'supergroup','id':-23},'from':{'id':1},
                                    'text':'/help@TestBot'}})
        text = self.calls[-1][1]['text']
        self.assertIn('/track',text)
        self.assertIn('/wrapped',text)
        self.assertIn('/insights',text)
        self.assertNotIn('/invite',text)
        self.assertIsNone(self.g.db.execute('SELECT 1 FROM groups').fetchone())

    def test_claim_once(self):
        link=self.invite()
        self.assertIn('Welcome',self.send(2,link))
        self.assertIn('fresh invite',self.send(3,link))
        self.assertIn('owner',self.send(2,'/invite'))
        self.assertIn('owner',self.send(2,'/revoke 1'))
        self.assertIn('owner',self.send(2,'/friends'))
        self.assertEqual(self.send(1,'/friends').splitlines()[-1],'2')
        self.assertIn('ID is 1',self.send(1,'/whoami'))

    def test_restart_and_leave(self):
        self.send(2,self.invite())
        self.g.db.close()
        self.open()
        self.assertIn('/demo',self.send(2,'/start'))
        self.assertIn('removed',self.send(2,'/leave'))
        self.assertIn('fresh invite',self.send(2,'/start'))

    def test_change_owner(self):
        self.send(2,self.invite())
        self.g.db.close()
        self.open(owner=3)
        self.assertIn('fresh invite',self.send(2,'/start'))

    def test_expire_cancel(self):
        link=self.invite()
        self.bot.invites[link.split('join_')[1]]=0
        self.assertIn('fresh invite',self.send(2,link))
        link=self.invite()
        self.send(1,'/cancelinvites')
        self.assertIn('fresh invite',self.send(2,link))

    @patch('yapwrapped.cards.render',return_value=b'test')
    def test_private_demo_and_revoke(self,_):
        for uid in (2,3):
            self.send(uid,self.invite())
            self.send(uid,'/demo')
            self.assertEqual(self.calls[0][0],'sendMediaGroup')
            self.assertEqual(self.calls[0][1]['chat_id'],uid)
            self.assertEqual(self.bot.sessions[uid].ids[0],f'{uid}-0')
        self.assertNotEqual(self.bot.sessions[2].key,self.bot.sessions[3].key)
        self.send(1,'/revoke 2')
        self.assertNotIn(2,self.bot.sessions)
        self.assertIn(3,self.bot.sessions)
        self.send(2,'/demo')
        self.assertFalse(self.calls)

    def test_outsider_ignored(self):
        self.send(9,'/invite')
        self.assertFalse(self.calls)
        self.send(9,'/demo')
        self.assertFalse(self.calls)
        self.assertIn('fresh invite',self.send(9,'/start'))

    def test_group_cannot_issue_invite(self):
        self.bot.handle({'message':{'chat':{'type':'supergroup','id':-23},'from':{'id':1},'text':'/invite'}})
        self.assertFalse(self.bot.invites)
        self.assertFalse(self.calls)
