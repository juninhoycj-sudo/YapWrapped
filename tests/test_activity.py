"""Synthetic chats only. Exercise both input paths and Telegram command routing."""
import os
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from bot import Bot
from tests.test_bot import Fake, msg
from yapwrapped.activity import activity_stats, insight_text
from yapwrapped.groups import Groups, SGT
from yapwrapped.stats import analyse


class Activity(unittest.TestCase):
    def test_rolling_window_crosses_midnight_and_excludes_endpoint(self):
        start = datetime(2026, 1, 1, 23, 58)
        messages = [msg((start + timedelta(seconds=i)).isoformat(), 'Private', 'secret')
                    for i in (600, 599, 150, 0)]
        stats = analyse({'messages': messages})
        self.assertEqual(stats['burst_start'], '2026-01-01 23:58:00')
        self.assertEqual(stats['burst_n'], 3)
        self.assertEqual(stats['median_day'], 2)
        self.assertEqual(stats['streak'], 2)
        text = insight_text(stats)
        self.assertNotIn('Private', text)
        self.assertNotIn('secret', text)
        self.assertIn('3 messages from 2026-01-01 23:58:00', text)

    def test_weekly_counts_distinct_dates_and_filters_exports(self):
        start = datetime(2026, 1, 3, 22)
        messages = [msg((start + timedelta(weeks=i)).isoformat(), 'Lee')
                    for i in (0, 0, 0, 1, 2)]
        messages.append(dict(msg('2026-01-24T22:30:00', 'Bot'), is_bot=True))
        stats = analyse({'messages': messages})
        self.assertEqual(stats['weekly'], ('Saturday', 22, 3))
        self.assertEqual(stats['median_day'], 1)
        self.assertIn('3 Saturdays', insight_text(stats))
        short = analyse({'messages': messages}, '2026-01-01 2026-01-16')
        self.assertIsNone(short['weekly'])
        self.assertEqual(short['total'], 4)

    def test_comparison_includes_zero_days_and_skips_both_boundary_dates(self):
        start = datetime(2024, 2, 15)
        times = [start + timedelta(days=i) for i in (0, 1, 14, 15, 15, 28, 29, 29)]
        stats = activity_stats(times)
        self.assertEqual(stats['comparison'], (
            ('2024-02-16', '2024-02-29', 2, 2),
            ('2024-03-01', '2024-03-14', 3, 2),
        ))
        self.assertIn('1 more message', insight_text(stats))
        self.assertIsNone(activity_stats(times[:-2])['comparison'])
        sparse = activity_stats([times[0], times[3], times[-1]])
        self.assertIn('0 messages · 0/14 active days', insight_text(sparse))
        self.assertNotIn('%', insight_text(sparse))

    def test_single_message(self):
        text = insight_text(activity_stats([datetime(2026, 1, 1)]), sample=True)
        self.assertIn('Fictional chat', text)
        self.assertIn('1 message · 1 active day', text)
        self.assertNotIn('Busiest', text)
        self.assertNotIn('Weekly rhythm', text)
        self.assertIn('30 days', text)

    @patch('yapwrapped.cards.prepare_images', return_value={i: b'image' for i in range(10)})
    def test_private_report_uses_only_current_session(self, _):
        api = Fake()
        bot = Bot(api, owner=1)

        def send(**kwargs):
            bot.handle({'message': {'from': {'id': 1}, 'chat': {'id': 1, 'type': 'private'}, **kwargs}})
            return api.calls[-1][1].get('text', '')

        self.assertIn('Start a recap', send(text='/insights'))
        send(document={'file_name': 'result.json', 'file_id': 'test'}, caption='2026')
        self.assertIn('5 messages', send(text='/insights'))
        self.assertIn('new caption', send(text='/insights 2025'))
        send(text='/clear')
        self.assertIn('Start a recap', send(text='/insights'))
        self.assertEqual(sum(method == 'download' for method, _ in api.calls), 1)


class GroupInsights(unittest.TestCase):
    @patch.dict(os.environ, EXCLUDE_IDS='user3')
    def setUp(self):
        self.api = Fake()
        start = int(datetime(2026, 1, 1, tzinfo=SGT).timestamp())
        clock = patch('yapwrapped.groups.time.time', return_value=start + 86400)
        clock.start()
        self.addCleanup(clock.stop)
        self.groups = Groups(':memory:', {'id': 1, 'username': 'TestBot'}, self.api, member_key=b'test')
        self.addCleanup(self.groups.db.close)
        self.groups.db.execute('INSERT INTO groups(chat, start, scope) VALUES(-1, ?, ?)',
                               (start-2, self.groups.code(-1, start-2, 'scope')))
        for mid, offset in enumerate((-1, 0, 30, 86399, 86400), 1):
            message = {'from': {'id': mid, 'first_name': 'Private'}, 'message_id': mid,
                       'chat': {'type': 'group', 'id': -1}, 'date': start + offset}
            self.groups.handle({'message': dict(message, text='/join')})
            self.groups.handle({'message': dict(message, text='content')})

    def send(self, cmd):
        self.groups.handle({'message': {'from': {'id': 7}, 'text': cmd,
                                        'chat': {'type': 'group', 'id': -1}}})
        return self.api.calls[-1][1]['text']

    def test_inclusive_sgt_range_exclusions_and_per_command_cooldown(self):
        period = '2026-01-01 2026-01-01'
        with patch.object(self.groups, 'dataset', side_effect=AssertionError):
            text = self.send('/insights@TestBot ' + period)
        self.assertIn('2 messages · 1 active day', text)
        self.assertIn('SGT', text)
        self.assertNotIn('Private', text)
        self.assertIn('wait', self.send('/insights'))
        self.assertIn('Chat awards · 2 people', self.send('/awards ' + period))

    def test_invalid_and_empty_periods(self):
        self.assertIn('Use a year', self.send('/insights lastweek'))
        self.assertIn('No dated messages', self.send('/insights 2024'))
        self.assertIn('Chat rhythm', self.send('/insights'))
