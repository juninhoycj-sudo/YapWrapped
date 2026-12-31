import io
import unittest
import zipfile
from unittest.mock import patch

from PIL import Image, ImageDraw

from yapwrapped import cards
from yapwrapped.awards import AWARDS, CARD_SIZE, FALLBACKS, award_copy, award_text, award_request
from yapwrapped.signals_v2 import SIGNALS, tags
from yapwrapped.stats import analyse
from tests.test_bot import DATA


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
        stats = analyse({'messages':rows},live=True)
        out = award_text(stats)
        self.assertEqual({person for _,person,_ in stats['awards']}, {'Jo','Kai'})
        self.assertNotIn('Singlish MVP',dict(stats['spotlight']))
        self.assertNotIn('Can lah',out)
        self.assertIn('Wait, hear me out',out)
        self.assertNotIn('Singlish MVP',out)
        self.assertNotIn('Plot twist',out)

    def test_retired_award_in_uploads(self):
        self.assertNotIn('Singlish MVP', tags('lah lor sia alamak'))
        data = {'messages':[{'date':'2026-01-01T10:00:00','type':'message',
                             'from':'Jo','text':'can lah'}]}
        self.assertEqual(analyse(data)['awards'], [('Cameo','Jo',1)])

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
        keys=list(AWARDS)+list(FALLBACKS)
        orig=ImageDraw.ImageDraw.text
        with patch.object(ImageDraw.ImageDraw,'text',autospec=True,side_effect=orig) as draw:
            for start in range(0,len(keys),CARD_SIZE):
                stats['awards']=[(key,'A'*64,1234567) for key in keys[start:start+CARD_SIZE]]
                draw.reset_mock()
                cards.render(stats,8)
                values=[c.args[2] for c in draw.call_args_list]
                for entry in stats['awards']:
                    title, reason = award_copy(entry[0], entry[2])
                    self.assertIn(title, values)
                    self.assertIn(reason, values)
                    self.assertIn(reason, award_text(stats))

    def test_no_minimum_and_namesakes(self):
        rows = [{'type':'message','from':'Lee','from_id':f'user{i}',
                 'date':'2026-01-01T12:00:00','text':''} for i in range(7)]
        rows += [dict(rows[0], text='HAHA')] * 900
        rows += [dict(rows[0], from_id='user9', is_bot=True), dict(rows[0], from_id='user9'),
                 dict(rows[0], from_id='channel7'), dict(rows[0], **{'from':{'id':42,'is_bot':True}}, from_id=None)]
        s = analyse({'messages':rows})
        self.assertEqual((s['ignored'],s['people'],len(s['awards'])), (4,7,7))
        self.assertEqual({p for _,p,_ in s['awards']}, {f'Lee · {i}' for i in range(1,8)})
        self.assertTrue(all(n>0 for _,_,n in s['awards']))

    def test_quiet_chat(self):
        s=analyse({'messages':[{'type':'message','from':'Bee','date':'2026-01-01T13:00:00'}]})
        self.assertEqual(s['awards'], [('Cameo','Bee',1)])

    def test_export_covers_more_than_ten_award_sheets(self):
        stats=analyse(DATA)
        stats['awards']=[('Cameo',f'Person {i}',1) for i in range(45)]
        with patch('yapwrapped.cards.render',return_value=b'image'):
            with zipfile.ZipFile(io.BytesIO(cards.album(stats))) as archive:
                self.assertIn('Awards/awards-02.jpg', archive.namelist())
                self.assertIn('Person 44',archive.read('Awards/all-awards.txt').decode())

    def test_large_chat_pages(self):
        stats={'awards':[('Quick draw', '😊'*64+f' · {i}',9999999) for i in range(42)]}
        pages = [award_text(stats,i,'2026') for i in (1,2,3)]
        self.assertEqual(sum(p.count('Already typing') for p in pages),42)
        self.assertTrue(all(len(p.encode('utf-16-le'))//2 < 4096 for p in pages))
        self.assertIn('/awards 2026 page 2',pages[0])
        self.assertNotIn('Next page',pages[-1])
        self.assertEqual(award_request('2026 page 2'), ('2026',2))
        self.assertEqual(award_request('page 3'), ('',3))
        self.assertIn('Choose', award_text(stats,0))
