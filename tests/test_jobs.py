"""Exercise the production queue without a Telegram token or real chat data."""
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
from unittest.mock import patch

from bot import Bot
from tests.test_bot import Fake
from yapwrapped.groups import Groups
from yapwrapped.jobs import RecapQueue


class Pilot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.api = Fake()
        info = {'id': 12, 'username': 'pilotbot', 'can_read_all_group_messages': True}
        self.groups = Groups(Path(tmp.name)/'groups.db', info, self.api, member_key=b'test')
        self.addCleanup(self.groups.db.close)
        pool = ThreadPoolExecutor(max_workers=2)
        self.addCleanup(pool.shutdown)
        self.jobs = RecapQueue(pool, capacity=2)
        self.bot = Bot(self.api, owner=1, groups=self.groups, jobs=self.jobs)
        self.mid = 0

    def send(self, chat, text, sender=None, **extra):
        self.mid += 1
        uid = sender or chat
        self.bot.handle({'message':{
            'date':int(time.time()), 'message_id':self.mid, 'text':text,
            'from':{'id':uid,'first_name':f'Person {uid}'},
            'chat':{'id':chat, 'type':'private' if chat>0 else 'group'}, **extra}})

    def finish(self):
        _, pending = wait([job.future for job in self.jobs.pending.values()], timeout=10)
        self.assertFalse(pending)
        self.jobs.drain()
        self.assertFalse(self.jobs.pending)

    @patch.object(Groups, 'admin', return_value=True)
    def test_insights_snapshot_and_cancellation(self, _):
        for chat in (-5, -6):
            self.send(chat, '/track', sender=1)
            self.send(chat, '/join', sender=2)
            self.send(chat, '/join', sender=3)
            self.send(chat, 'hello', sender=2)
            self.send(chat, '/insights', sender=1)
            self.send(chat, 'later', sender=3)
        self.send(-5, '/stop', sender=1)
        self.finish()
        reports = [p for _, p in self.api.calls if 'Chat rhythm' in p.get('text', '')]
        self.assertEqual([p['chat_id'] for p in reports], [-6])
        self.assertIn('1 message · 1 active day', reports[0]['text'])

    @patch.object(Groups, 'admin', return_value=True)
    def test_forgetme_discards_pending_report(self, _):
        self.send(-9, '/track', sender=1)
        self.send(-9, '/join', sender=2)
        self.send(-9, 'first', sender=2)
        self.send(-9, '/insights', sender=1)
        self.send(-9, '/forgetme', sender=2)
        self.finish()
        self.assertFalse(self.groups.dataset(-9)['messages'])
        self.assertFalse(any('Chat rhythm' in p.get('text', '') for _, p in self.api.calls))

    @patch.object(Groups, 'admin', return_value=True)
    def test_groups_and_stop(self, _):
        for chat in (-5,-6):
            self.send(chat, '/track', sender=1)
            self.send(chat, '/join', sender=-chat)
            self.send(chat, '/join', sender=7)
            self.send(chat, 'hey', sender=-chat)
            self.send(chat, '/awards', sender=1)
            self.send(chat, 'later', sender=7)
        self.finish()
        for chat in (-5,-6):
            reply = next(p['text'] for _,p in reversed(self.api.calls) if p['chat_id']==chat)
            start = self.groups.db.execute('SELECT start FROM groups WHERE chat=?', (chat,)).fetchone()[0]
            self.assertIn(self.groups.code(chat, start, -chat)[1:7].upper(), reply)
            self.assertNotIn(self.groups.code(chat, start, 7)[1:7].upper(), reply)
            self.assertEqual(reply.count('Member '), 1)
        self.send(-5,'/awards',sender=1)
        self.assertIn('wait', self.api.calls[-1][1]['text'])
        self.send(-5,'/wrapped',sender=1)
        self.send(-6,'/wrapped',sender=1)
        self.send(-5,'/stop',sender=1)
        self.finish()
        self.assertEqual([p['chat_id'] for m,p in self.api.calls if m=='sendMediaGroup'],[-6])
        self.assertFalse(self.groups.dataset(-5)['messages'])

    def test_burst_clear_and_revoke(self):
        for uid in (2,3):
            self.send(1,'/invite')
            self.send(uid,'/start '+self.api.calls[-1][1]['text'].split('?start=')[1])
        doc = {'file_name':'result.json','file_id':'fake'}
        for uid in (1,2,3):
            self.send(uid,'',document=doc)
        self.assertIn('queue is full', self.api.calls[-1][1]['text'])
        self.assertNotIn(3,self.bot.last_use)
        self.send(1,'/clear')
        self.send(1,'/revoke 2')
        self.finish()
        self.assertFalse(self.bot.sessions)
        self.assertFalse(any(m=='sendMediaGroup' for m,_ in self.api.calls))
        self.send(3,'',document=doc)
        self.finish()
        self.assertEqual(set(self.bot.sessions),{3})

    def test_failed_job_releases_slot_and_hides_data(self):
        errors = []
        def fail():
            raise ValueError('private message')
        self.jobs.submit(10, fail, self.fail, errors.append)
        self.assertFalse(self.jobs.submit(10, fail, self.fail, errors.append))
        self.assertIn('Already', errors[-1])
        self.finish()
        self.assertIn('try again', errors[-1].lower())
        self.assertNotIn('private', errors[-1])
