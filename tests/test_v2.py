import io
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from yapwrapped.groups import Groups
from bot import Bot
from yapwrapped.stats import analyse
from tests.test_bot import Fake, msg


class Features(unittest.TestCase):
    def test_filter(self):
        def event(sender,**kw):
            return dict(msg('2026-03-14T10:00:00',sender),**kw)
        with patch.dict(os.environ,EXCLUDE_IDS='444'):
            s=analyse({'messages':[event('Mia'),event('Robot'),event('Helper',is_bot=True),
                event('HelperBot'),event('Bot',from_id='user444'),event('Weather Bot'),
                event('Weather',from_username='weatherbot'),event('Alice',from_id='user444')]})
        self.assertEqual(s['ignored'],6)
        self.assertEqual(s['people'],2)

    def test_phrase(self):
        data={'messages':[msg('2026-01-01T10:00:00','Jay',x) for x in
                          ['in the','in the','in the','in the','on the','supper tonight','supper tonight!']]}
        s=analyse(data)
        self.assertEqual((s['phrase'],s['phrase_n']),('supper tonight',2))
        self.assertEqual(analyse({'messages':data['messages'][:5]})['phrase'],'')

    def test_personal(self):
        data={'messages':[msg(f'2026-01-01T12:00:{i:02d}',person,text) for i,(person,text) in
            enumerate([('Kit','supper? sorry lah')]*4+[('Jon','lol')]*3+[('Kit','whats up')]+[('Ana','jiayou!')]*3)]}
        s=analyse(data)
        self.assertEqual((s['chain'],s['solo']),(4,'Kit'))
        self.assertEqual(s['duo'],('Jon','Kit',2))
        self.assertEqual(len(s['awards']),3)
        self.assertEqual(len({p for _,p,_ in s['awards']}),3)

    def test_swipe_and_cached_navigation(self):
        class Mock(Fake):
            def __call__(self,method,**kw):
                super().__call__(method,**kw)
                return {'message_id':83,'photo':[{'file_id':'cached'}]}
        api=Mock()
        b=Bot(api,owner=1,albums=False)
        msg={'from':{'id':1},'chat':{'id':1,'type':'private'},'message_id':83}
        b.handle({'message':dict(msg,text='/demo')})
        grid=api.calls[-1][1]['reply_markup']['inline_keyboard']
        self.assertEqual([len(row) for row in grid],[2])
        with patch('yapwrapped.cards.render',side_effect=AssertionError):
            for i in [1,0]:
                b.handle({'callback_query':{'message':msg,'from':msg['from'],'id':'q',
                    'data':f'{b.sessions[1].key}:{b.sessions[1].revision}:{i}'}})
            self.assertEqual(api.calls[-1][1]['media']['media'],'cached')
            self.assertIsNone(api.calls[-1][1]['files'])
            b.handle({'message':dict(msg,text='/album')})
            self.assertEqual(len(api.calls[-1][1]['media']),10)
            self.assertEqual(len(api.calls[-1][1]['files']),8)


class Tracking(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'demo.sqlite'
        self.me={'id':999,'username':'ReplayBot','can_read_all_group_messages':True}
        self.calls=[]
        self.g=Groups(self.path,self.me,self.call,member_key=b'test')
        self.seq=0

    def tearDown(self):
        self.g.db.close()
        self.tmp.cleanup()

    def call(self,method,**kw):
        self.calls.append((method,kw))
        if method=='getChatAdministrators':
            return [{'user':{'id':1}}]
        if method=='getChatMember':
            return {'status':'member'}

    def send(self,text,uid=1,chat=-100,bot=False):
        self.seq+=1
        m={'text':text,'date':int(time.time()),'message_id':self.seq,
           'from':{'first_name':'Person'+str(uid),'id':uid,'is_bot':bot},
           'chat':{'id':chat,'type':'supergroup'}}
        self.g.handle({'message':m})
        return m

    def test_permissions(self):
        self.send('/track',uid=20)
        self.send('hi')
        self.assertFalse(self.g.dataset(-100)['messages'])
        self.me['can_read_all_group_messages']=False
        self.send('/track')
        self.assertIn('ordinary messages',self.calls[-1][1]['text'])
        self.send('hi')
        self.assertFalse(self.g.dataset(-100)['messages'])

    def test_storage(self):
        self.send('pre-consent')
        self.send('/track@ReplayBot')
        self.send('before joining')
        self.send('/join')
        m=self.send('supper tonight? confidential-text')
        self.g.handle({'message':m})
        self.send('bot spam',uid=222,bot=True)
        self.send('private',chat=-101)
        self.send('/random')
        self.send('/stop',uid=4)
        self.g.db.close()
        self.assertNotIn(b'confidential-text',self.path.read_bytes())
        self.g=Groups(self.path,self.me,self.call,member_key=b'test')
        rows=self.g.dataset(-100)['messages']
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['_flags'], [])
        self.assertNotIn('Person1', str(rows))
        self.assertFalse(self.g.dataset(-101)['messages'])
        self.send('/stop')
        self.assertFalse(self.g.dataset(-100)['messages'])

    def test_album(self):
        self.send('/track')
        self.send('/join')
        self.send('/join', uid=2)
        self.send('supper?')
        self.send('on my way',uid=2)
        self.send('/wrapped',uid=2)
        method,p=self.calls[-1]
        self.assertEqual(method,'sendMediaGroup')
        self.assertEqual(len(p['media']),10)
        for _,_,image in p['files'].values():
            self.assertEqual(Image.open(io.BytesIO(image)).size,(1080,1350))
        self.send('/wrapped')
        self.assertIn('90 seconds',self.calls[-1][1]['text'])
        self.g.handle({'my_chat_member':{'chat':{'id':-100},'new_chat_member':{'status':'left'}}})
        self.assertFalse(self.g.dataset(-100)['messages'])

    def test_retention(self):
        self.send('/track')
        self.send('/join')
        self.send('today')
        self.assertEqual(len(self.g.dataset(-100)['messages']), 1)
        with patch('yapwrapped.groups.time.time',return_value=time.time()+31*86400):
            self.g.sweep()
        self.assertFalse(self.g.dataset(-100)['messages'])
