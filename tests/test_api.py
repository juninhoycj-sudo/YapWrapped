import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from yapwrapped.telegram_api import APIError, Telegram


class TestTelegram(unittest.TestCase):
    @patch("urllib.request.urlopen")
    def test_post(self, open_url):
        open_url.return_value = io.BytesIO(b'{"ok":true,"result":[]}')
        self.assertEqual(Telegram("1:test")("getUpdates", timeout=25), [])
        request = open_url.call_args.args[0]
        self.assertEqual(json.loads(request.data), {"timeout": 25})
        self.assertEqual(request.full_url, "https://api.telegram.org/bot1:test/getUpdates")

    @patch("urllib.request.urlopen")
    def test_limit(self, open_url):
        body = io.BytesIO(b'{"ok":false,"error_code":429,"parameters":{"retry_after":8}}')
        open_url.side_effect = HTTPError("url", 429, "limit", {}, body)
        with self.assertRaises(APIError) as err:
            Telegram("1:test")("sendMessage")
        self.assertEqual(err.exception.delay, 8)
