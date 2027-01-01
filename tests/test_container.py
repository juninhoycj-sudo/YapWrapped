import os
import unittest
from unittest.mock import patch, call
from yapwrapped import container_start


class ContainerStartup(unittest.TestCase):
    def test_missing_token(self):
        with patch.dict(os.environ, TELEGRAM_BOT_TOKEN=''):
            with self.assertRaisesRegex(SystemExit, 'TELEGRAM_BOT_TOKEN'):
                container_start.start()

    def test_no_hosted_pairing_code(self):
        with patch.dict(os.environ, TELEGRAM_BOT_TOKEN='fake', OWNER_ID=''):
            with self.assertRaisesRegex(SystemExit, 'OWNER_ID'):
                container_start.start()

    def test_volume_before_privilege_drop(self):
        with patch.object(container_start, 'os') as platform, \
                patch.object(container_start.Path, 'exists', return_value=True):
            platform.environ = {'TELEGRAM_BOT_TOKEN':'fake', 'OWNER_ID':'1'}
            platform.getuid.return_value = 0
            container_start.start()
            self.assertEqual([c[0] for c in platform.method_calls],
                             ['getuid'] + ['chown']*5 + ['setgroups','setgid','setuid','execv'])
            self.assertEqual(platform.chown.call_args_list[0],
                             call(container_start.Path('/data'),10001,10001,follow_symlinks=False))
            platform.setuid.assert_called_once_with(10001)
            self.assertEqual(platform.execv.call_args.args[1][-1],'/app/bot.py')
