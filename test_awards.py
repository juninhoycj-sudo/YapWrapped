import io
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

import cards
from awards import AWARDS, award_copy, award_text
from signals_v2 import SIGNALS
from stats import analyse
from test_bot import DATA


class Awards(unittest.TestCase):
    def test_all_categories(self):
        self.assertEqual(set(AWARDS), set(SIGNALS) | {'Essayist','Caps lock','Chat reviver',
            'Night owl','Double texter','Sticker dealer','Voice note DJ','Quick draw'})
        for key in AWARDS:
            title,reason=award_copy(key,1234)
            self.assertTrue(title and '1,234' in reason)
            self.assertNotIn('1 messages',award_copy(key,1)[1])

    def test_old_group_rows(self):
        rows=[]
        for i,key in enumerate(('Singlish MVP','Plot twist')):
            rows.append({'date':f'2026-01-01T10:00:0{i}', 'type':'message','from':('Jo','Kai')[i],
                         '_flags':[key], '_length':13})
        out=award_text(analyse({'messages':rows},live=True))
        self.assertIn('Can lah',out)
        self.assertIn('Wait, hear me out',out)
        self.assertNotIn('Singlish MVP',out)
        self.assertNotIn('Plot twist',out)

    def test_awards_message_size(self):
        text=award_text({'awards':[(key,'李'*64,1000000) for key in AWARDS]})
        self.assertLess(len(text.encode('utf-16-le'))//2,4096)
        self.assertEqual(award_text({'awards':[]}), 'No qualifying habits yet.')

    def test_numbered_cards(self):
        stats=analyse(DATA)
        orig=ImageDraw.ImageDraw.text
        with patch.object(ImageDraw.ImageDraw,'text',autospec=True,side_effect=orig) as draw:
            for i in range(10):
                draw.reset_mock()
                img=Image.open(io.BytesIO(cards.render(stats,i)))
                self.assertEqual(img.size,(1080,1350))
                self.assertIn(f'{i+1}/10',[c.args[2] for c in draw.call_args_list])

    def test_award_rows_fit(self):
        stats=analyse(DATA)
        keys=list(AWARDS)
        orig=ImageDraw.ImageDraw.text
        with patch.object(ImageDraw.ImageDraw,'text',autospec=True,side_effect=orig) as draw:
            for start in range(0,len(keys),5):
                stats['awards']=[(key,'A'*64,1234567) for key in keys[start:start+5]]
                draw.reset_mock()
                cards.render(stats,8)
                values=[c.args[2] for c in draw.call_args_list]
                for entry in stats['awards']:
                    for expected in award_copy(entry[0],entry[2]):
                        self.assertIn(expected,values)
