"""Synthetic Telegram Desktop exports. No uploads or files on disk."""
import io
import json
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZIP_DEFLATED

from bot import Bot
from tests.test_bot import DATA, Fake, msg
from yapwrapped.activity import InputError
from yapwrapped.stats import analyse
from yapwrapped.telegram_api import APIError, Telegram
from yapwrapped.uploads import LIMIT, analyse_upload


def zipped(content, name='result.json', extra=None):
    buf = io.BytesIO()
    with ZipFile(buf, 'w', ZIP_DEFLATED) as archive:
        archive.writestr(name, content)
        if extra:
            archive.writestr(extra, b'other file')
    return buf.getvalue()


class Uploads(unittest.TestCase):
    def setUp(self):
        self.api = Fake()
        self.doc = {'file_name': 'result.json', 'file_id': 'fake'}

    def read(self, raw, name='result.json', caption=''):
        self.api.raw = raw
        return analyse_upload(self.api, dict(self.doc, file_name=name), caption)

    @patch('yapwrapped.cards.prepare_images', return_value={})
    def test_full_download_and_more_than_fifty_thousand_messages(self, _):
        message = msg('2026-01-01T00:00:00', 'Lee')
        group = b','.join(json.dumps(dict(message, media_type=kind)).encode()
                          for kind in ('sticker', 'voice_message', 'video_file', 'video_message', 'video_note'))
        raw = b'{"messages":[' + b','.join([group]*10_001) + b']}'
        self.assertLess(len(raw), LIMIT)
        self.api.raw = raw.ljust(LIMIT)
        bot = Bot(self.api, owner=1, public=True)
        stats, sample, _ = bot.prepare(dict(self.doc, file_size=LIMIT), '')
        self.assertFalse(sample)
        self.assertEqual(stats['total'], 50_005)
        self.assertEqual((stats['stickers'], stats['voice'], stats['videos']), (10_001, 10_001, 30_003))

    def test_zip_over_transport_limit_unpacked(self):
        raw = json.dumps(DATA).encode().ljust(LIMIT + 1)
        with self.assertRaisesRegex(InputError, 'ZIP'):
            self.read(raw)
        self.assertEqual(self.read(zipped(raw), 'chat.ZIP', '2026'), analyse(DATA, '2026'))

    def test_stream_matches_in_memory_with_late_bot_flag_and_unicode(self):
        human = dict(msg('2026-02-01T12:00:00', 'Kit', 'hi'), from_id='user99')
        flagged = dict(human, date='2025-01-01T09:00:00', is_bot=True)
        data = {'name': 'Example', 'messages': [human, *DATA['messages'], None, flagged],
                'metadata': {'messages': [human]}}
        raw = b'\xef\xbb\xbf' + json.dumps(data, ensure_ascii=False).encode()
        expected = analyse(data, '2026')
        self.assertEqual(self.read(raw, caption='2026'), expected)
        self.assertEqual(self.read(zipped(raw, 'chat/result.JSON'), 'archive.zip', '2026'), expected)

    def test_selected_period_controls_analysis_limits(self):
        raw = json.dumps(DATA).encode()
        with patch('yapwrapped.uploads.MESSAGE_LIMIT', 5):
            self.assertEqual(self.read(raw, caption='2026')['total'], 5)
            with self.assertRaisesRegex(InputError, 'shorter date range'):
                self.read(raw)
        with patch('yapwrapped.uploads.SENDER_LIMIT', 1):
            with self.assertRaisesRegex(InputError, 'senders'):
                self.read(raw)

    def test_reject_oversized_zip_before_opening_entry(self):
        raw = zipped(json.dumps(DATA))
        with patch('yapwrapped.uploads.JSON_LIMIT', 10), patch.object(ZipFile, 'open', side_effect=AssertionError):
            with self.assertRaisesRegex(InputError, 'inside the ZIP'):
                self.read(raw, 'result.zip')

    def test_malformed_or_multi_file_archives(self):
        for raw in (b'broken', zipped(b'{}', 'unrelated.txt'), zipped(b'{}', extra='video.mp4'),
                    zipped(b'{}', extra='more.json'), zipped(b'{}')[:-12]):
            with self.subTest(length=len(raw)), self.assertRaisesRegex(InputError, 'ZIP'):
                self.read(raw, 'export.zip')

    def test_bad_shape_or_trailing_data_does_not_create_partial_recap(self):
        for raw in (b'{"chats":[]}', b'{"messages":{}}', b'{"messages":[],"messages":[]}',
                    json.dumps(DATA).encode() + b'broken', b'{"messages":[' + b'[' * 80 + b']'*80 + b']}'):
            with self.subTest(length=len(raw)), self.assertRaises(InputError):
                self.read(raw)

    def test_one_oversized_message_does_not_reach_text_analysis(self):
        with self.assertRaisesRegex(InputError, 'single message'):
            self.read(json.dumps({'messages': [msg('2026-01-01T00:00:00', 'Jay', 'x' * 1_000_001)]}).encode())

    @patch('yapwrapped.cards.prepare_images', return_value={i: b'image' for i in range(10)})
    def test_real_command_path_in_both_modes(self, _):
        self.api.raw = zipped(json.dumps(DATA))
        for public in (True, False):
            bot = Bot(self.api, owner=1, public=public)
            sender = {'chat': {'id': 1, 'type': 'private'}, 'from': {'id': 1}}
            bot.handle({'message': dict(sender, text='/export')})
            help_text = self.api.calls[-1][1]['text']
            for label in ('ZIP', '20 MB', '100 MB', '300,000'):
                self.assertIn(label, help_text)
            bot.handle({'message': dict(sender, document=dict(self.doc, file_name='result.zip'), caption='2026')})
            self.assertEqual(bot.sessions[1].stats['total'], 5)
            self.assertEqual(self.api.calls[-1][0], 'sendMediaGroup')

    def test_metadata_and_actual_download_sizes_checked(self):
        api = Telegram('1:fake')
        with patch.object(Telegram, '__call__', return_value={'file_size': LIMIT + 1}), \
                patch('urllib.request.urlopen', side_effect=AssertionError):
            with self.assertRaisesRegex(InputError, 'ZIP'):
                analyse_upload(api, self.doc, '')
        with patch.object(Telegram, '__call__', return_value={'file_path': 'file'}), \
                patch('urllib.request.urlopen', return_value=io.BytesIO(b'x' * (LIMIT + 1))):
            with self.assertRaisesRegex(InputError, 'ZIP'):
                analyse_upload(api, self.doc, '')
        with patch.object(self.api, 'download', side_effect=APIError(400, description='Bad Request: file is too big')):
            with self.assertRaisesRegex(InputError, 'ZIP'):
                analyse_upload(self.api, self.doc, '')

    def test_wrong_type_or_invalid_period_never_downloads(self):
        with patch.object(self.api, 'download', side_effect=AssertionError):
            with self.assertRaisesRegex(InputError, 'JSON or ZIP'):
                analyse_upload(self.api, dict(self.doc, file_name='chat.rar'), '')
            with self.assertRaisesRegex(InputError, 'Use a year'):
                analyse_upload(self.api, self.doc, 'invalid')
