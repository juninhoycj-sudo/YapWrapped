"""Exercise the public entry point and privacy boundaries without Telegram credentials."""
import io
import json
import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import bot
from tests.test_bot import Fake, msg
from yapwrapped import cards
from yapwrapped.groups import Groups
from yapwrapped.stats import InputError, analyse
from yapwrapped.telegram_api import APIError


ME = {'id': 12, 'username': 'ChatRecapBot', 'can_read_all_group_messages': True}


class PublicBot(unittest.TestCase):
    def setUp(self):
        self.api = Fake()
        self.groups = Groups(':memory:', ME, self.api, member_key=b'synthetic')
        self.addCleanup(self.groups.db.close)
        self.bot = bot.Bot(self.api, owner=1, groups=self.groups, public=True)

    def send(self, text='', uid=77, **extra):
        self.bot.handle({'message': {'chat': {'type': 'private', 'id': uid}, 'from': {'id': uid},
                                     'text': text, **extra}})
        return self.api.calls[-1][1]

    def test_public_start_and_owner_isolation(self):
        result = self.send('/start')
        self.assertIn('Open to everyone', result['text'])
        self.assertIn('https://t.me/ChatRecapBot?startgroup=setup', str(result['reply_markup']))
        self.assertNotIn('/invite', self.send('/help', uid=1)['text'])
        self.assertIn('disabled', self.send('/friends')['text'])
        self.assertIn('disabled', self.send('/invite')['text'])
        self.assertIn('no signup', self.send('/privacy')['text'])
        self.assertFalse(self.bot.invites)
        self.assertIsNone(self.groups.db.execute('SELECT 1 FROM private_testers').fetchone())

    @patch('yapwrapped.cards.prepare_images', return_value={i: b'image' for i in range(10)})
    def test_public_document_isolation_and_clear_under_load(self, _):
        self.send(document={'file_id': 'xx', 'file_name': 'chat.json'})
        self.assertIn(77, self.bot.sessions)
        self.assertIn('Start a recap', self.send('/language', uid=78)['text'])
        self.assertIn('supper tonight', self.send('/language')['text'])
        for _ in range(30):
            self.send('/stats')
        self.assertEqual(sum(k == 'sendMessage' for k, _ in self.api.calls), 20)
        self.send('/clear')
        self.assertNotIn(77, self.bot.sessions)
        with patch('bot.time.monotonic', return_value=time.monotonic()+12):
            self.assertIn('Start a recap', self.send('/network')['text'])

    def test_limits_reject_before_processing(self):
        with patch.object(self.api, 'download', side_effect=AssertionError):
            result = self.send(document={'file_id': 'xx', 'file_name': 'file.json', 'file_size': 6_000_001})
            self.assertIn('6 MB', result['text'])
        self.api.raw = json.dumps({'messages': [None]*50_001}).encode()
        self.assertIn('50,000', self.send(uid=78, document={'file_id': 'x', 'file_name': 'f.json'})['text'])
        with patch('bot.SESSION_LIMIT', 0):
            self.assertIn('slots are full', self.send('/demo', uid=79)['text'])

    def test_real_entry_point_and_invalid_access(self):
        with patch.dict(os.environ, TELEGRAM_BOT_TOKEN='fake', OWNER_ID='5', YAP_DB=':memory:', YAP_ACCESS='public'), \
                patch('bot.Telegram') as telegram, patch('bot.poll') as poll:
            telegram.return_value.return_value = ME
            bot.run()
            self.assertTrue(poll.call_args.args[1].public)
            os.environ['YAP_ACCESS'] = 'invite'
            bot.run()
            self.assertFalse(poll.call_args.args[1].public)
            os.environ['YAP_ACCESS'] = 'typo'
            with self.assertRaisesRegex(SystemExit, 'YAP_ACCESS'):
                bot.run()


class Consent(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'test.db'
        self.calls = []
        self.refuse_dm = False
        self.mid = 0
        self.open()

    def open(self, key=b'synthetic'):
        self.g = Groups(self.path, ME, self.api, member_key=key)
        self.addCleanup(self.g.db.close)

    def api(self, method, **params):
        if method == 'getChatAdministrators':
            return [{'user': {'id': 1}}]
        if self.refuse_dm and params['chat_id'] > 0:
            raise APIError(403)
        self.calls.append(params)

    def send(self, text, uid=1, chat=-7, **kw):
        self.mid += 1
        self.g.handle({'message': {'chat': {'type': 'supergroup', 'id': chat}, 'message_id': self.mid,
                                   'from': {'id': uid, 'first_name': 'SecretSurname'},
                                   'date': int(time.time()), 'text': text, **kw}})

    def test_minimized_storage_group_scoping_restart_and_erasure(self):
        for chat in (-7, -8):
            self.send('/track', chat=chat)
            self.send('not enrolled', chat=chat)
            self.assertFalse(self.g.dataset(chat)['messages'])
            self.send('/join', 987654321, chat)
            self.send('secret supper tonight?', 987654321, chat)
        rows = self.g.db.execute('SELECT sender,name,length,flags FROM events').fetchall()
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[0][0], rows[1][0])
        for code, name, size, tags in rows:
            self.assertTrue(code.startswith('p'))
            self.assertEqual((name, size, tags), ('', 0, '[]'))
        self.g.db.close()
        for value in (b'SecretSurname', b'supper tonight', b'987654321', b'synthetic'):
            self.assertNotIn(value, self.path.read_bytes())
        self.open()
        self.send('after restart', 987654321)
        self.assertEqual(len(self.g.dataset(-7)['messages']), 2)
        self.send('/forgetme', 987654321)
        self.send('after opting out', 987654321)
        self.assertFalse(self.g.dataset(-7)['messages'])
        self.assertEqual(len(self.g.dataset(-8)['messages']), 1)
        self.assertEqual(self.g.db.execute('SELECT count(*) FROM participants').fetchone()[0], 1)
        self.send('/stop', chat=-8)
        self.assertIsNone(self.g.db.execute('SELECT 1 FROM participants').fetchone())

    def test_personal_never_falls_back_to_posting_details(self):
        self.send('/track')
        self.send('/join', 2)
        self.send('hi', 2, reply_to_message={})
        self.send('/me 1', 2)
        self.assertEqual(self.calls[-1]['chat_id'], 2)
        self.assertIn('Explicit replies · 1', self.calls[-1]['text'])
        self.g.report_cooldowns.clear()
        self.refuse_dm = True
        self.send('/me', 2)
        self.assertEqual(self.calls[-1]['chat_id'], -7)
        self.assertIn('press Start', self.calls[-1]['text'])
        self.assertNotIn('Member ', self.calls[-1]['text'])

    def test_pause_keeps_erasure_available(self):
        self.send('/track')
        self.send('/join')
        self.send('first')
        self.g.paused = True
        self.send('second')
        self.send('/insights')
        self.assertIn('paused', self.calls[-1]['text'])
        self.assertEqual(len(self.g.dataset(-7)['messages']), 1)
        self.send('/forgetme')
        self.assertFalse(self.g.dataset(-7)['messages'])
        self.send('/stop')
        self.assertIsNone(self.g.db.execute('SELECT 1 FROM groups').fetchone())

    def test_pilot_upgrade_pauses_and_blocks_old_reports(self):
        self.g.db.close()
        self.path = self.path.with_name('pilot.db')
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE groups(chat INTEGER PRIMARY KEY,start INTEGER,last INTEGER DEFAULT 0)')
            db.execute('INSERT INTO groups(chat,start) VALUES(-7, ?)', (int(time.time()),))
        db.close()
        self.open()
        self.send('ordinary message')
        self.send('/join')
        self.assertIn('paused', self.calls[-1]['text'])
        self.send('/wrapped')
        self.assertIn('paused', self.calls[-1]['text'])
        self.assertFalse(self.g.dataset(-7)['messages'])
        self.send('/stop')
        self.send('/track')
        self.send('/join')
        self.send('after joining')
        self.assertEqual(len(self.g.dataset(-7)['messages']), 1)
        self.g.db.close()
        self.open(b'rotated')
        self.send('/insights')
        self.assertIn('paused', self.calls[-1]['text'])

    def test_group_network_and_language_boundary(self):
        self.send('/start@ChatRecapBot setup')
        self.assertIn('/join', self.calls[-1]['text'])
        self.assertIsNone(self.g.db.execute('SELECT 1 FROM groups').fetchone())
        self.send('/track')
        for uid in (1, 2):
            self.send('/join', uid)
        for uid in (1, 2, 1, 2):
            self.send('secret words', uid)
        with patch('yapwrapped.cards.network_image', wraps=cards.network_image) as render:
            with patch('yapwrapped.groups.network_image', render):
                self.send('/network')
            stats = render.call_args.args[0]
        self.assertNotIn('SecretSurname', str(stats))
        self.assertNotIn('secret words', str(stats))
        self.assertIn('Member ', str(stats['links']))
        self.assertFalse(stats['shared'])
        self.assertEqual(self.calls[-1]['chat_id'], -7)
        self.assertIn('photo', self.calls[-1]['files'])


class Patterns(unittest.TestCase):
    def test_shared_language_and_network(self):
        messages = [msg(f'2026-01-01T14:0{i}:00', user, 'supper tonight supper tonight')
                    for i, user in enumerate(['A', 'B', 'A', 'B'])]
        messages.append(msg('2026-01-01T14:09:01', 'A', 'supper tonight'))
        stats = analyse({'messages': messages})
        self.assertEqual(stats['links'], [('A', 'B', 3)])
        self.assertIn(('supper tonight', 5), stats['shared'])
        with Image.open(io.BytesIO(cards.network_image(stats))) as image:
            self.assertEqual(image.size, (1080, 1350))
        solo = analyse({'messages': messages[::2]})
        self.assertFalse(solo['shared'])
        with self.assertRaises(InputError):
            cards.network_image(solo)
