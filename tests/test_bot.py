import io
import json
import unittest
import zipfile
from unittest.mock import patch
from PIL import Image
from bot import Bot
from yapwrapped.cards import render, caption, MODES
from yapwrapped.stats import analyse, InputError
from yapwrapped.uploads import LIMIT
from yapwrapped.telegram_api import Telegram


def msg(d, name, text=''):
    return {'type':'message','date':d,'from':name,'text':text}


DATA={'messages':[
    msg('2026-01-03T10:00:00','Kit','supper tonight?'),
    msg('2025-12-31T19:00:00','Mia','supper tonight?'),
    {'type':'service'},
    msg('2026-01-01T01:00:00','Jay',['hey ',{'type':'bold','text':'hey 👩‍🚀'}]),
    msg('2026-01-01T01:01:00','Jay','👩‍🚀'),
    msg('2026-01-01T01:01:23','Kit','hey'),
    msg('2026-01-01T01:01:50','Jay','https://test.com')
]}


class Stats(unittest.TestCase):
    def test_stats(self):
        s=analyse(DATA)
        self.assertEqual([s[k] for k in ('total','streak','doubles','opens','delay','hour')],[6,2,1,2,25,1])
        self.assertEqual(s['words'][0],('hey',3))
        self.assertEqual(s['phrase'],'supper tonight')
        self.assertEqual(s['emoji'],[('👩‍🚀',2)])
        self.assertEqual(s['silence'],205090)
        self.assertEqual(analyse(DATA,'2026')['total'],5)
        self.assertEqual(analyse(DATA,'2026-01-01 2026-01-01')['total'],4)

    def test_bad_data(self):
        for x in [None,{}, {'messages':[]},{'chats':{'list':[]}}]:
            with self.assertRaises(InputError):
                analyse(x)
        for p in ('2024','today','2025-03-01 2025-02-01','2025-02-29 2025-03-01'):
            with self.assertRaises(InputError):
                analyse(DATA,p)

    def test_minimal_chat(self):
        s=analyse({'messages':[msg('2025-12-31T00:00:00','王'*60)]})
        self.assertIsNone(s['delay'])
        for i in range(10):
            self.assertEqual(Image.open(io.BytesIO(render(s,i))).size,(1080,1350))
            for mode in range(len(MODES)):
                self.assertLess(len(caption(s,i,mode)),1024)

    def test_anonymous_summary(self):
        s=analyse(DATA)
        self.assertEqual(render(s,9),render(dict(s,leaders=[],words=[],phrase='',awards=[],speed=[]),9))


class Fake:
    def __init__(self):
        self.calls=[]
        self.raw=json.dumps(DATA).encode()

    def __call__(self,method,**kw):
        self.calls.append((method,kw))
        return {'message_id':83}

    def download(self, fid, limit):
        self.calls.append(('download',{}))
        return self.raw


class TestBot(unittest.TestCase):
    def setUp(self):
        self.api=Fake()
        self.bot=Bot(self.api,owner=1,albums=False)
        self.doc={'file_name':'result.json','file_id':'file'}
        self.chat={'type':'private','id':1}

    def send(self,**kwargs):
        self.bot.handle({'message':{'chat':self.chat,'from':{'id':1},**kwargs}})

    def tap(self,data,uid=1):
        self.bot.handle({'callback_query':{'data':data,'id':'foo','from':{'id':uid},
            'message':{'message_id':83,'chat':self.chat}}})

    def test_pair(self):
        self.bot=Bot(self.api,pin='pair')
        self.send(text='wrong')
        self.assertFalse(self.api.calls)
        self.send(text='pair')
        self.assertEqual(self.bot.owner,1)
        self.assertIsNone(self.bot.pin)

    def test_ignored(self):
        self.send(chat={'type':'group','id':1},document=self.doc)
        self.send(chat={'type':'private','id':2},document=self.doc,**{'from':{'id':2}})
        self.assertFalse(self.api.calls)

    def test_demo_navigation(self):
        self.send(text='/demo')
        method,p=self.api.calls[-1]
        self.assertEqual(method,'sendPhoto')
        self.assertIn('DEMO',p['caption'])
        token=p['reply_markup']['inline_keyboard'][0][-1]['callback_data']
        self.tap(token,uid=2)
        self.assertEqual(len(self.api.calls),1)
        self.tap(token)
        method,p=self.api.calls[-1]
        self.assertEqual(method,'editMessageMedia')
        self.assertEqual(p['media']['media'],'attach://photo')
        self.assertEqual(p['message_id'],83)
        self.assertEqual(self.bot.sessions[1].page,1)
        self.tap('mode:1')
        self.assertEqual(self.bot.sessions[1].mode,1)
        self.send(text='/clear')
        self.tap(token)
        self.assertIn('expired',self.api.calls[-1][1]['text'])

    def test_upload_and_download(self):
        self.send(document=self.doc,caption='2026')
        s=self.bot.sessions[1]
        self.assertEqual(s.stats['total'],5)
        self.assertFalse(s.sample)
        self.send(text='/share')
        self.assertEqual(self.api.calls[-1][1]['files']['photo'][2],render(s.stats,9))
        s.last_download=-100
        self.send(text='/save')
        with zipfile.ZipFile(io.BytesIO(self.api.calls[-1][1]['files']['document'][2])) as z:
            self.assertEqual(z.namelist(), ['Insights.txt'] + [f'YapWrapped-{i:02}.jpg' for i in range(1, 11)])
            self.assertIn('Chat rhythm', z.read('Insights.txt').decode())
            self.assertIsNone(z.testzip())
        s.expires=-1
        self.tap(s.key+':3')
        self.assertFalse(self.bot.sessions)

    def test_oversize(self):
        self.send(document=dict(self.doc,file_size=LIMIT+1))
        self.assertEqual([a for a,b in self.api.calls],['sendMessage'])

    def test_bad_json(self):
        self.api.raw=b'not json'
        self.send(document=self.doc)
        self.assertIn('parse',self.api.calls[-1][1]['text'])

    @patch('urllib.request.urlopen')
    def test_multipart(self, urlopen):
        urlopen.return_value=io.BytesIO(b'{"ok":true,"result":true}')
        Telegram('123:test')('editMessageMedia',chat_id=123,media={'type':'photo','media':'attach://photo'},
                files={'photo':('card.jpg','image/jpeg',b'photo-bytes')})
        body=urlopen.call_args.args[0].data
        for piece in (b'attach://photo',b'photo-bytes',b'name="photo"',b'name="chat_id"'):
            self.assertIn(piece,body)
