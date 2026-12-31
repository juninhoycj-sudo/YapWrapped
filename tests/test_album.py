import unittest
from unittest.mock import Mock

from yapwrapped import cards
from yapwrapped.stats import analyse
from yapwrapped.telegram_api import APIError
from tests.test_bot import DATA


class AwardAlbums(unittest.TestCase):
    def setUp(self):
        self.stats = analyse(DATA)

    def roster(self, count):
        self.stats['awards'] = [('Cameo',f'<Friend {n}>',1) for n in range(count)]
        return {i: bytes([i]) for i in cards.photo_order(self.stats)}

    def test_both_chat_types_get_every_photo_in_order(self):
        for live in (True, False):
            self.stats['live'] = live
            for count in (1,4,5,9,36,37,40,45):
                images = self.roster(count)
                api = Mock()
                cards.send_album(api, -12, self.stats, images=images)
                batches = [c.kwargs for c in api.call_args_list if c.args[0]=='sendMediaGroup']
                self.assertEqual(len(batches), 1 if count<=4 else 2)
                delivered = []
                for batch in batches:
                    self.assertIn(len(batch['media']),range(2,11))
                    for item in batch['media']:
                        self.assertNotIn('/awards',item.get('caption',''))
                        key = item['media'].removeprefix('attach://')
                        delivered.append(batch['files'][key][2][0])
                self.assertEqual(delivered,[*range(9),*range(10,10+(min(40,count)-1)//4),9])
                if count>40:
                    self.assertEqual(api.call_args.args[0],'sendDocument')
                    html = api.call_args.kwargs['files']['document'][2]
                    self.assertEqual(html.count(b'<article>'),count)
                    self.assertIn(b'&lt;Friend 44&gt;',html)
                    self.assertIn(b'1 message sent',html)

    def test_second_batch_retry_never_repeats_first(self):
        images = self.roster(5)
        api = Mock(side_effect=[list(range(8)), APIError(400,description='wrong file identifier'),
                                ['a','b','summary']])
        result = cards.send_album(api, 1, self.stats, images=images, ids={i:str(i) for i in images})
        self.assertEqual([len(c.kwargs['media']) for c in api.call_args_list],[8,3,3])
        self.assertEqual(result[9],'summary')
        self.assertEqual(result[10],'b')
        self.assertEqual(set(api.call_args.kwargs['files']),{'card8','card10','card9'})
