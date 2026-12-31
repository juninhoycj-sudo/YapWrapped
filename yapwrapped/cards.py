"""Original 4:5 cards. No online fonts, browser or remote rendering."""
import io
import math
import zipfile
from threading import local
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from yapwrapped.stats import EMOJI
from yapwrapped.awards import CARD_SIZE, award_copy, award_text

ROOT = Path(__file__).resolve().parent
INK, PAPER, LIME, MELON, LILAC, SKY, GOLD = '#191424','#fff9e9','#ccfc49','#ff724f','#b79bff','#7de2fa','#ffcd4a'
COLORS = [LIME,LILAC,SKY,GOLD,MELON,PAPER,LILAC,SKY,GOLD,LIME]
MODES = ['Classic','Roast','Wholesome','Situationship','Besties']
LINES = [
    ['One chat. A lot of stories.', 'Every message counts.', 'From one sender to the next.', 'Some thoughts need a sequel.', 'A fresh start after a long pause.', 'Your busiest hour on the clock.', 'The words that kept coming back.', 'One message a day keeps the streak alive.', 'A little recognition for the regulars.', 'Your chat in numbers.'],
    ['Your keyboards deserve paid leave.', 'The mic was clearly on.', 'Typing… still typing…', 'The send button had no peace.', 'Someone had to end the awkward silence.', 'Office hours for professional yappers.', 'Vocabulary budget looking tight.', 'Attendance has been recorded.', 'Please collect your imaginary trophies.', 'A screenshot for the group chat tribunal.'],
    ['Little check-ins add up.', 'Everyone brought something to the chat.', 'A small moment between messages.', 'Always one more thing to share.', 'Picking up where you left off.', 'The hour you kept finding each other.', 'Your own little language.', 'Showing up, one day at a time.', 'A round of applause for the crew.', 'A little time capsule for you.'],
    ['For the plot, obviously.', 'Who had the most to say?', 'Read receipts remain a mystery.', 'A follow-up for the plot.', 'Cue the “hey stranger” era.', 'Prime time for overthinking.', 'What made it into the lore?', 'A whole season of this storyline.', 'Main characters, take a bow.', 'No relationship status required.'],
    ['The friendship archives are open.', 'Who ran the group podcast?', 'Passing the friendship baton.', 'A second message for dramatic effect.', 'Back with a fresh side quest.', 'Peak bestie hours.', 'The unofficial friendship dictionary.', 'A streak worth remembering.', 'Besties, take the stage.', 'Save this for the next reunion.']
]


def duration(seconds):
    if seconds is None:
        return 'No data'
    n = int(seconds + .5)
    if n >= 86400:
        return f'{n//86400}d {n%86400//3600}h'
    if n >= 3600:
        return f'{n//3600}h {n%3600//60}m'
    if n >= 60:
        return f'{n//60}m {n%60}s'
    return f'{n}s'


def caption(s, i, mode=0, sample=False):
    duo=s['duo']
    leader=s['leaders'][0][0][:24]
    lines=[
        f"{s['days']:,} active days. {s['total']/s['days']:.0f} messages per active day.",
        f"{leader} wrote {s['leaders'][0][1]/s['total']:.0%} of the chat.",
        f"{duo[0][:18]} and {duo[1][:18]} traded places {duo[2]:,} times within 5 min." if duo else 'Median gap when the sender changes. Breaks of 6h+ excluded.',
        f"{s['solo'][:25]} sent {s['chain']} in a row. Every gap was a minute or less." if s['chain']>1 else 'No rapid-fire follow-ups. Impressive restraint.',
        f"{s['breaker'][:25]} broke the longest silence." if s['breaker'] else 'No measurable pause yet.',
        f"{s['night']:,} messages between midnight and 5 am.",
        'Fixed activity labels only. No chat text saved.' if s['live'] else (f"“{s['phrase']}” appeared in {s['phrase_n']:,} messages." if s['phrase'] else 'No repeated catchphrase stood out.'),
        f"On {s['peak']}, you sent {s['peak_n']:,} messages.",
        "One award per person. Use /awards for the counts and reasons.",
        'Send /share for this photo, /save for the set, or /album to swipe.'
    ]
    if mode==0:
        hooks=['','Someone brought a mic.','Pass the phone.','One thought, many bubbles.',
               'And we’re back.','Still awake?','','','', '']
        hook=hooks[i]
    else:
        hook=LINES[mode][i] if i!=9 else ''
    return (('DEMO · ' if sample else '')+hook+' '+lines[i]).strip()


def send_album(api,chat,s,sample=False,mode=0,images=None,ids=None):
    media=[]
    files={}
    for i in range(10):
        key=f'card{i}'
        ref=(ids or {}).get(i)
        if not ref:
            files[key]=(key+'.jpg','image/jpeg',images[i] if images else render(s,i,sample))
        item=dict(type='photo',media=ref or 'attach://'+key)
        if not s['live']:
            item['caption']=caption(s,i,mode,sample) if i!=9 else 'Use /share for the summary or /save for all ten originals.'
        media.append(item)
    label='Observed messages · SGT' if s['live'] else 'Chat export'
    if sample:
        label='Fictional chat'
    media[0]['caption']=f"YapWrapped • {s['first']} – {s['last']}\n{label}. Open the first photo and swipe."
    if s['live']:
        media[0]['caption'] += '\nUse /awards for everyone and their counts.'
    else:
        media[0]['caption']+='\n'+caption(s,0,mode,sample)+'\n/cards for buttons'
    return api('sendMediaGroup',chat_id=chat,media=media,files=files or None)


_fonts = local()


def font(size, condensed=False, cjk=False):
    # FreeType faces carry mutable glyph state. Keep a cache per rendering thread.
    if not hasattr(_fonts, 'load'):
        _fonts.load = lru_cache(maxsize=100)(_load_font)
    return _fonts.load(size, condensed, cjk)


def _load_font(size, condensed, cjk):
    if cjk:
        for path in ['/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc','C:/Windows/Fonts/msyh.ttc',
                     'C:/Windows/Fonts/malgun.ttf','/System/Library/Fonts/PingFang.ttc']:
            if Path(path).exists():
                return ImageFont.truetype(path, size)
    path=ROOT/'fonts'/('BarlowCondensed_700Bold.ttf' if condensed else 'SpaceGrotesk_700Bold.ttf')
    return ImageFont.truetype(str(path),size)


def burst(draw,x,y,r,color,n=12):
    points=[]
    for i in range(n*2):
        a=math.pi*i/n
        d=r if i%2==0 else r*.57
        points.append((x+d*math.cos(a),y+d*math.sin(a)))
    draw.polygon(points,color)


def mascot(im,x,y,width,color,angle=-12):
    tile=Image.new('RGBA',(740,640))
    d=ImageDraw.Draw(tile)
    for k,c in [(25,INK),(0,color)]:
        d.polygon([(178+k,357+k),(141+k,553+k),(352+k,396+k)],c)
        d.rounded_rectangle((50+k,86+k,655+k,456+k),166,c,INK,13)
    d.polygon([(182,403),(141,553),(314,442)],color)
    d.line([(166,430),(141,553),(307,452)],INK,13)
    for left in (223,363):
        d.ellipse((left,132,left+134,310),PAPER,INK,11)
        d.ellipse((left+55,176,left+122,291),INK)
    d.arc((229,236,502,389),12,165,INK,15)
    tile=tile.rotate(angle,resample=Image.Resampling.BICUBIC,expand=True)
    tile=tile.resize((width,round(tile.height*width/tile.width)),Image.Resampling.LANCZOS)
    im.paste(tile,(x-width//2,y-tile.height//2),tile)


def render(s, i, sample=False, *, award_page=0):
    bg=COLORS[i]
    im=Image.new('RGB',(1080,1350),bg)
    d=ImageDraw.Draw(im)
    def label(x,y,value,size=52,w=940,color=INK,cond=False,right=False):
        t=str(value)
        cjk=any(ord(c)>0x2fff for c in t)
        f=font(size,cond,cjk)
        length=f.getlength(t)
        if length>w:
            size=max(29,int(size*w/length)-1)
            f=font(size,cond,cjk)
        if f.getlength(t)>w:
            while t and f.getlength(t+'…')>w:
                t=t[:-1]
            t+='…'
        d.text((x,y),t,font=f,fill=color,anchor='rm' if right else 'lm')
    def row(y,title,value):
        d.line((65,y-57,1015,y-57),INK,3)
        label(67,y,title,56,640)
        label(1013,y,value,57,290,right=True)
    def name(t):
        return EMOJI.sub('',t).strip() or 'Sender'
    def big(y,value,size=245):
        label(58,y,value,size,958,cond=True)
    def sub(y,t):
        label(67,y,t,51)
    def banner(y,txt):
        d.rounded_rectangle((65,y-58,1015,y+58),60,INK)
        label(104,y,txt,49,870,PAPER)
    burst(d,96,91,38,INK,10)
    label(151,90,'YapWrapped',50,430)
    label(824,91,('DEMO  ·  ' if sample else '')+s['year'],38,315,right=True)
    label(1013,91,f'{i+1}/{len(COLORS)}',40,138,right=True)
    d.line((65,154,1015,154),INK,4)
    total=s['total']
    if i==0:
        big(300,f'{total:,}',278)
        label(65,481,'message.' if total==1 else 'messages.',129)
        for j in range(23):
            x=36+j*46
            h=56+136*(.5+.5*math.sin(j*.67+1))**2
            d.rounded_rectangle((x-15,879-h,x+15,879+h),16,INK)
        mascot(im,551,873,810,MELON)
        burst(d,929,683,78,LILAC,9)
        burst(d,130,1110,65,INK,8)
    elif i==1:
        big(283,'MIC CHECK.',168)
        lead=s['leaders'][0][1]
        banner(480,f"{s['people']:,} senders   /   {s['days']:,} active days")
        for j,(person,n) in enumerate(s['leaders']):
            y=633+j*121
            label(68,y,f'0{j+1}',41,80)
            label(168,y,name(person),53,585)
            label(1010,y,f'{n:,}',53,240,right=True)
            d.rounded_rectangle((168,y+42,169+int(836*n/lead),y+59),8,INK)
    elif i==2:
        big(299,duration(s['delay']),225)
        sub(465,'median gap between senders')
        for j in range(9):
            x=60+j*108
            y=656+int(48*math.sin(j*math.pi/4))
            d.ellipse((x,y-54,x+100,y+46),INK if j%2==0 else PAPER,INK,6)
        if s['duo']:
            a,b,n=s['duo']
            label(67,842,'MOST BACK-AND-FORTH',36)
            label(67,953,name(a)+' + '+name(b),96,924)
            banner(1140,f'{n:,} switches within 5 minutes')
        elif s['speed']:
            for j,(person,t) in enumerate(s['speed']):
                row(859+j*120,name(person),duration(t))
        else:
            banner(921,f"{s['samples']:,} qualifying turns")
    elif i==3:
        big(320,f"{s['chain']:,} IN A ROW",195)
        sub(492,(name(s['solo'])+' had the floor.') if s['chain']>1 else 'Everyone took turns.')
        mascot(im,335,803,635,LILAC)
        mascot(im,731,891,635,MELON,15)
        banner(1170,f"{s['doubles']:,} follow-ups within 60 seconds")
    elif i==4:
        big(310,duration(s['silence']),231)
        sub(486,'longest silence')
        for j in range(13):
            d.ellipse((64+35*j,570+15*j,1010-35*j,990-15*j),INK if j%2==0 else bg)
        burst(d,539,781,152,LIME,9)
        if s['breaker']:
            banner(1140,name(s['breaker'])+' ended the silence')
        else:
            banner(1140,'Waiting for the next message')
    elif i==5:
        big(306,f"{s['hour']:02}:00",227)
        sub(462,'busiest hour of the day')
        for j,v in enumerate(s['hours']):
            x=68+j*40
            h=int(303*v/max(s['hours']))+8
            d.rounded_rectangle((x,884-h,x+30,884),14,MELON if j==s['hour'] else INK)
        for j in (0,6,12,18):
            label(65+40*j,933,f'{j:02}h',35)
        row(1081,'Busiest weekday',s['weekday'])
        label(67,1170,f"{s['night']:,} messages from midnight to 5 am",38)
    elif i==6:
        if s['live']:
            big(274,'CHAT HABITS',158)
            labels={'Laugh track':'Laughs','Supper planner':'Food mentions','Apology tour':'Apologies',
                    'Singlish MVP':'Singlish','Question machine':'Questions','Hype squad':'Hype',
                    'On the way':'“On my way”','Plot twist':'“Wait”, “actually”…','Link dealer':'Links',
                    'Heart supplier':'Hearts','Essayist':'Long texts','Caps lock':'All caps',
                    'Sticker dealer':'Stickers','Voice note DJ':'Voice notes'}
            for j,(title,n) in enumerate(s['spotlight'][:5]):
                row(480+j*154,labels.get(title,title),f'{n:,}')
            if not s['spotlight']:
                banner(634,'No standout habits yet')
            label(67,1215,'Messages matching each habit',36)
            s=dict(s,words=[],phrase='',emoji=[])
        else:
            big(274,'ON REPEAT.',160)
        for j,(word,n) in enumerate(s['words']):
            row(471+j*122,word,f'{n:,}')
        if not s['words'] and not s['live']:
            sub(529,'No qualifying words')
        if s['phrase']:
            label(68,1000,f"CATCHPHRASE   /   {s['phrase_n']:,} MESSAGES" ,33)
            label(68,1091,s['phrase'],69,660)
        if s['emoji']:
            tile=Image.new('RGBA',(170,155))
            ed=ImageDraw.Draw(tile)
            try:
                ed.text((0,0),s['emoji'][0][0][:16],font=ImageFont.truetype(str(ROOT/'fonts/NotoColorEmoji.ttf'),109),embedded_color=True)
            except (OSError,ValueError):
                burst(ed,85,77,72,GOLD)
            tile=tile.resize((270,246),Image.Resampling.LANCZOS)
            im.paste(tile,(780,945),tile)
    elif i==7:
        big(298,f"{s['streak']:,} "+('DAY' if s['streak']==1 else 'DAYS'),205)
        sub(464,'longest messaging streak')
        for j in range(7):
            burst(d,182+119*j,738,140,(INK,MELON,GOLD)[j%3],10)
        row(976,'Busiest date',s['peak'])
        row(1106,'Messages that day',f"{s['peak_n']:,}")
    elif i==8:
        start = award_page * CARD_SIZE
        awards = s['awards'][start:start + CARD_SIZE]
        count = len(s['awards'])
        big(292, 'AWARDS', 176)
        mascot(im, 859, 293, 360, LILAC, 12)
        height = 188
        bottom = 434 + height * len(awards)
        d.rounded_rectangle((65, 434, 1015, bottom), 48, PAPER)
        for j, (key, person, n) in enumerate(awards):
            y = 434 + j * height
            if j:
                d.line((103, y, 977, y), '#ded7c9', 3)
            burst(d, 151, y + 94, 55, (MELON, LILAC, SKY, LIME)[j], 10)
            d.ellipse((140, y + 83, 162, y + 105), INK)
            label(239, y + 63, name(person), 62, 726)
            label(240, y + 130, award_copy(key, n)[0], 43, 727, '#554b60')
        if len(awards) <= 2:
            mascot(im, 540, (bottom + 1215)//2, 445, MELON)
        if count > CARD_SIZE:
            label(67, 1262, f'{start+1}–{start+len(awards)} of {count:,}', 38, 340)
            label(1013, 1262, 'Full list  /awards', 38, 590, right=True)
        else:
            label(67, 1262, 'Why they won  /awards', 38)
    elif i==9:
        big(260,'OUR CHAT',142)
        big(397,'IN NUMBERS',142)
        mascot(im,862,323,399,LILAC,16)
        for j,(title,v) in enumerate([('Messages',f'{total:,}'),('Active days',f"{s['days']:,}"),
                                      ('Longest streak',f"{s['streak']:,} d"),('Peak hour',f"{s['hour']:02}:00"),
                                      ('Median gap',duration(s['delay']))]):
            row(614+j*139,title,v)
    out=io.BytesIO()
    im.save(out,'JPEG',quality=86,subsampling=2)
    return out.getvalue()


def album(s,sample=False,images=None):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for i in range(10):
            z.writestr(f'YapWrapped-{i+1:02}.jpg',images[i] if images else render(s,i,sample))
        # Keep work bounded for very large groups. The text roll always covers everyone.
        if len(s['awards']) > CARD_SIZE:
            z.writestr('Awards/all-awards.txt', award_text(s))
            for start in range(CARD_SIZE, min(40, len(s['awards'])), CARD_SIZE):
                page = start // CARD_SIZE
                z.writestr(f'Awards/awards-{page+1:02}.jpg', render(s,8,sample,award_page=page))
    return out.getvalue()
