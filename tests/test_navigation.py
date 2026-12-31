import io
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError

import bot
from yapwrapped.telegram_api import Telegram, APIError
from tests.test_bot import DATA


class API:
    def __init__(self):
        self.calls=[]
        self.fail={}
        self.block=None
        self.blocked_edit=False

    def __call__(self,method,**args):
        self.calls.append((method,args))
        if method=='answerCallbackQuery' and self.block:
            self.block.wait(3)
        if method=='editMessageMedia' and self.block and not self.block.is_set():
            self.blocked_edit=True
        if self.fail.get(method):
            raise APIError(400,method=method,description=self.fail[method].pop(0))
        if method=='sendMediaGroup':
            return [{'message_id':i+100,'photo':[{'file_id':f'small{i}'},{'file_id':f'full{i}'}]}
                    for i in range(10)]
        return {'message_id':args.get('message_id',900)}

    def download(self,*_):
        return json.dumps(DATA).encode()

    def edits(self):
        return [args for name,args in self.calls if name=='editMessageMedia']


class Navigation(unittest.TestCase):
    def setUp(self):
        self.api=API()
        self.b=bot.Bot(self.api,owner=1)
        self.m={'from':{'id':1},'chat':{'type':'private','id':1}}
        render=patch('yapwrapped.cards.render',side_effect=lambda s,i,sample: b'jpeg'+bytes([i]))
        self.render=render.start()
        self.addCleanup(render.stop)

    def start(self):
        self.b.handle({'message':dict(self.m,document={'file_name':'result.json','file_id':'fake'})})
        self.s=self.b.sessions[1]
        self.b.handle({'message':dict(self.m,text='/cards')})

    def tap(self,target,rev=None):
        if rev is None:
            rev=self.s.revision
        self.b.handle({'callback_query':{'message':dict(self.m,message_id=self.s.message),
            'from':self.m['from'],'data':f'{self.s.key}:{rev}:{target}','id':'callback'}})

    def test_more_awards_does_not_overwrite_album(self):
        self.start()
        self.s.stats['awards'] = [('Cameo',str(i),1) for i in range(6)]
        self.render.side_effect = lambda *args,**kwargs: b'page'
        self.tap(8)
        more = self.api.edits()[-1]['reply_markup']['inline_keyboard'][0][1]
        self.tap(more['callback_data'].split(':')[-1])
        self.assertEqual(self.s.award_page,1)
        self.assertEqual(self.s.ids[8],'full8')
        self.assertEqual(self.api.edits()[-1]['files']['photo'][2],b'page')
        self.tap('a2')
        self.assertEqual(self.s.award_page,1)
        self.tap('a0')
        self.assertEqual(self.api.edits()[-1]['media']['media'],'full8')

    def test_no_upload_after_album(self):
        self.start()
        method,album=self.api.calls[0]
        self.assertEqual(method,'sendMediaGroup')
        self.assertEqual(len(album['files']),10)
        self.assertEqual(self.api.calls[1][1]['photo'],'full0')
        for i in range(1,10):
            self.tap(i)
        self.assertEqual(self.render.call_count,10)
        self.assertEqual([e['media']['media'] for e in self.api.edits()],[f'full{i}' for i in range(1,10)])
        self.assertTrue(all(e['files'] is None for e in self.api.edits()))

    def test_slow_expired_ack_does_not_block(self):
        self.start()
        self.api.fail['answerCallbackQuery']=['Bad Request: query is too old and response timeout expired']
        self.api.block=Event()
        with ThreadPoolExecutor(max_workers=1) as pool:
            self.b.ack_pool=pool
            try:
                self.tap(1)
                self.assertEqual(self.s.page,1)
                self.assertEqual(len(self.api.edits()),1)
                self.assertTrue(self.api.blocked_edit)
            finally:
                self.api.block.set()

    def test_duplicate_and_stale_callbacks(self):
        self.start()
        self.tap(1)
        self.tap(1,rev=1)
        self.tap(2)
        self.tap(1,rev=1)
        self.assertEqual(self.s.page,2)
        self.assertEqual(len(self.api.edits()),2)

    def test_unchanged_is_success(self):
        self.start()
        self.api.fail['editMessageMedia']=['Bad Request: message is not modified']
        self.tap(1)
        self.assertEqual(self.s.page,1)
        self.assertEqual(len(self.api.edits()),1)

    def test_invalid_reference_retries_only_once(self):
        self.start()
        self.api.fail['editMessageMedia']=['Bad Request: wrong file identifier/HTTP URL specified']
        self.tap(1)
        self.assertEqual(self.s.page,1)
        self.assertEqual(len(self.api.edits()),2)
        self.assertEqual(self.api.edits()[1]['files']['photo'][2],b'jpeg\x01')

    def test_missing_message_reopens(self):
        self.start()
        self.api.fail['editMessageMedia']=['Bad Request: message to edit not found']
        self.tap(1)
        self.assertEqual(self.api.calls[-1][0],'sendPhoto')
        self.assertEqual(self.api.calls[-1][1]['photo'],'full1')

    def test_unrecognised_400_does_not_retry(self):
        self.start()
        self.api.fail['editMessageMedia']=['unfamiliar error']
        with self.assertRaises(APIError):
            self.tap(1)
        self.assertEqual(len(self.api.edits()),1)
        self.assertEqual(self.s.page,0)

    def test_album_fallback(self):
        self.api.fail['sendMediaGroup']=['Bad Request: invalid media']
        self.b.handle({'message':dict(self.m,document={'file_name':'test.json','file_id':'a'})})
        self.assertEqual(self.api.calls[-1][0],'sendPhoto')
        self.assertIn('reply_markup',self.api.calls[-1][1])

    @patch('urllib.request.urlopen')
    def test_safe_diagnostics(self,open_url):
        body=io.BytesIO(b'{"ok":false,"error_code":400,"description":"query is too old private text"}')
        open_url.side_effect=HTTPError('url',400,'bad',{},body)
        with self.assertRaises(APIError) as error:
            Telegram('1:secret')('answerCallbackQuery')
        self.assertEqual(str(error.exception),'Telegram answerCallbackQuery error 400 (expired callback)')

    @patch('yapwrapped.telegram_api.urllib.request.getproxies',return_value={})
    @patch('yapwrapped.telegram_api.HTTPSConnection')
    def test_reuse_and_reopen(self,connection,_):
        first,second=MagicMock(),MagicMock()
        connection.side_effect=[first,second]
        first.getresponse.side_effect=[io.BytesIO(b'{"ok":true,"result":[]}'),ConnectionResetError()]
        second.getresponse.return_value=io.BytesIO(b'{"ok":true,"result":true}')
        api=Telegram('1:fake',reuse=True)
        api('getUpdates')
        self.assertTrue(api('editMessageMedia'))
        self.assertEqual(first.request.call_count,2)
        self.assertEqual(second.request.call_count,1)
