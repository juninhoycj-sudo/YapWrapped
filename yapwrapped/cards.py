"""Original 4:5 cards. No online fonts, browser or remote rendering."""
import io
import math
import zipfile
from html import escape
from threading import local
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from yapwrapped.activity import insight_text
from yapwrapped.stats import EMOJI, InputError
from yapwrapped.awards import CARD_SIZE, award_copy, award_text
from yapwrapped.telegram_api import APIError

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
        'Reply and media counts. No chat text saved.' if s['live'] else (f"“{s['phrase']}” appeared in {s['phrase_n']:,} messages." if s['phrase'] else 'No repeated catchphrase stood out.'),
        f"On {s['peak']}, you sent {s['peak_n']:,} messages.",
        "One award per person, with the numbers behind it.",
        'Send /insights for chat patterns, /share for this photo or /save for the set.'
    ]
    if mode==0:
        hooks=['','Someone brought a mic.','Pass the phone.','One thought, many bubbles.',
               'And we’re back.','Still awake?','','','', '']
        hook=hooks[i]
    else:
        hook=LINES[mode][i] if i!=9 else ''
    return (('DEMO · ' if sample else '')+hook+' '+lines[i]).strip()


# Keep indices 0-9 stable for /share and cached Telegram photos.
MAX_PHOTO_PAGES = 10


def award_pages(s):
    return max(1, math.ceil(len(s['awards']) / CARD_SIZE))


def award_index(page):
    return 9 + page if page else 8


def photo_order(s):
    return [*range(8), *(award_index(p) for p in range(min(MAX_PHOTO_PAGES, award_pages(s)))), 9]


def photo(s, index, sample):
    if index < 10:
        return render(s, index, sample)
    return render(s, 8, sample, award_page=index-9)


def prepare_images(s, sample=False):
    return {i: photo(s, i, sample) for i in photo_order(s)}


def full_awards(s):
    """Printable cards for large rosters without hundreds of Telegram uploads."""
    html = ["""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>YapWrapped · Awards</title>
<style>
body{background:#191424;color:#191424;font:17px system-ui;margin:0 auto;max-width:520px}
section{background:#ffcd4a;border-radius:24px;padding:22px;margin:14px;break-inside:avoid}
header{display:flex;justify-content:space-between;font-weight:bold;margin-bottom:16px}
article{background:#fff9e9;padding:16px;border-bottom:1px solid #ded7c9;overflow-wrap:anywhere}
article:first-of-type{border-radius:16px 16px 0 0}article:last-child{border-radius:0 0 16px 16px}
bdi{font-size:1.4em;font-weight:800;display:block}strong{display:block;margin:3px 0}
@media print{section{break-after:page;print-color-adjust:exact}}
</style>"""]
    pages = award_pages(s)
    for page in range(pages):
        html.append(f'<section><header>✳ YapWrapped Awards <span>{page+1}/{pages}</span></header>')
        for key, person, n in s['awards'][page*CARD_SIZE:(page+1)*CARD_SIZE]:
            title, reason = award_copy(key, n)
            html.append(f'<article><bdi>{escape(person)}</bdi><strong>{escape(title)}</strong>'
                        f'{escape(reason)}</article>')
        html.append('</section>')
    return ''.join(html).encode('utf8')


def send_album(api,chat,s,sample=False,mode=0,images=None,ids=None):
    order = photo_order(s)
    # Telegram accepts 2–10 items per album. Keep the awards together when possible.
    cut = max(8, len(order) - 10)
    batches = [order] if len(order) == 10 else [order[:cut], order[cut:]]
    label = 'Fictional chat' if sample else 'Observed messages · SGT' if s['live'] else 'Chat export'
    results = {}
    for part, indices in enumerate(batches):
        for attempt in range(2):
            media, files = [], {}
            for i in indices:
                key = f'card{i}'
                ref = (ids or {}).get(i)
                if not ref:
                    data = images[i] if images is not None else photo(s, i, sample)
                    files[key] = (key+'.jpg', 'image/jpeg', data)
                item = dict(type='photo', media=ref or 'attach://'+key)
                if not s['live']:
                    item['caption'] = caption(s, 8 if i >= 10 else i, mode, sample)
                media.append(item)
            if part == 0:
                media[0]['caption'] = f"YapWrapped • {s['first']} – {s['last']}\n{label}. Open the first photo and swipe."
                if len(batches) > 1:
                    media[0]['caption'] += '\nMore cards follow in a second album.'
                if not s['live']:
                    media[0]['caption'] += '\n'+caption(s,0,mode,sample)+'\n/cards for buttons'
            else:
                media[0]['caption'] = 'YapWrapped • Awards and summary'
            try:
                result = api('sendMediaGroup', chat_id=chat, media=media, files=files or None)
            except APIError as error:
                # Retry only this batch so earlier photos are never sent twice.
                if (attempt or len(files) == len(indices) or error.code != 400
                        or error.reason != 'invalid photo reference'):
                    raise
                for i in indices:
                    ids.pop(i, None)
                continue
            if isinstance(result, list) and len(result) == len(indices):
                results.update(zip(indices, result))
            break
    if award_pages(s) > MAX_PHOTO_PAGES:
        api('sendDocument', chat_id=chat, caption='All awards and stats. Open the file in a browser.',
            files={'document': ('YapWrapped-Awards.html', 'text/html', full_awards(s))})
    return results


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
    pages = award_pages(s)
    sheets = min(pages, MAX_PHOTO_PAGES)
    number = i + 1 + (award_page if i == 8 else sheets - 1 if i == 9 else 0)
    position = f'{number}/{9+sheets}'
    if i == 8 and pages > MAX_PHOTO_PAGES:
        position = f'A{award_page+1}/{pages}'
    label(1013,91,position,40,158,right=True)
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
            fields = [('Explicit replies', 'replies'), ('Forwards', 'forwards'), ('Stickers', 'stickers'),
                      ('Voice notes', 'voice'), ('Videos', 'videos')]
            for j, (title, key) in enumerate(fields):
                row(480+j*154, title, f'{s[key]:,}')
            label(67,1215,'Only messages from participants who joined',36)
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
        big(270, 'AWARDS', 151)
        mascot(im, 878, 270, 300, LILAC, 12)
        height = 222
        top = 388
        bottom = top + height * len(awards)
        d.rounded_rectangle((65, top, 1015, bottom), 48, PAPER)
        for j, (key, person, n) in enumerate(awards):
            y = top + j * height
            if j:
                d.line((103, y, 977, y), '#ded7c9', 3)
            burst(d, 150, y + 108, 53, (MELON, LILAC, SKY, LIME)[j], 10)
            d.ellipse((140, y + 98, 160, y + 118), INK)
            label(232, y + 53, name(person), 57, 743)
            title, reason = award_copy(key, n)
            label(233, y + 116, title, 44, 742)
            label(233, y + 171, reason, 37, 742, '#554b60')
        if len(awards) <= 2:
            mascot(im, 540, (bottom + 1260)//2, 460, MELON)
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


def language_text(stats):
    lines = ['✳ Shared vocabulary', 'Phrases used by at least two senders · counted once per message', '']
    for phrase, count in stats['shared']:
        lines.append(f'“{phrase}” · {count:,} messages')
    if not stats['shared']:
        lines.append('No shared phrases found in this recap.')
    lines.extend(['', 'Common words · total uses'])
    lines.extend(f'{word} · {count:,}' for word, count in stats['words'])
    if not stats['words']:
        lines.append('Too little qualifying text.')
    lines.extend(['', 'Short phrases only. Filtering works best in English. Review before sharing.'])
    return '\n'.join(lines)


def network_image(stats, sample=False):
    """A bounded speaker-switch diagram with an indexed legend and exact top counts."""
    nodes, edges = {}, []
    for a, b, n in stats['links']:
        if a == b or len(nodes.keys() | {a, b}) > 6:
            continue
        for name in (a, b):
            nodes.setdefault(name, len(nodes))
        edges.append((nodes[a], nodes[b], n))
    if not edges:
        raise InputError('A map needs at least three switches between the same two senders within five minutes each.')

    image = Image.new('RGB', (1080, 1350), INK)
    draw = ImageDraw.Draw(image)
    colors = [LIME, LILAC, MELON, SKY, GOLD, PAPER]

    def label(x, y, text, size, color=PAPER, anchor='lm', width=None, condensed=False):
        face = font(size, condensed, any(ord(c) > 0x2fff for c in text))
        if width and face.getlength(text) > width:
            while text and face.getlength(text + '…') > width:
                text = text[:-1]
            text += '…'
        draw.text((x, y), text, font=face, fill=color, anchor=anchor)

    burst(draw, 85, 78, 33, LIME, 10)
    label(135, 78, 'YapWrapped', 44)
    label(1015, 78, ('DEMO   /   ' if sample else '') + stats['year'], 36, LIME, 'rm')
    label(55, 201, 'WHO TOOK TURNS?', 122, LIME, condensed=True)
    label(62, 303, f"{stats['first']}  –  {stats['last']}" + ('   ·   SGT' if stats['live'] else ''), 36)
    draw.rounded_rectangle((45, 365, 1035, 944), 50, '#2c263c')

    positions = []
    for i in range(len(nodes)):
        angle = math.tau * i / len(nodes) - (math.pi/2 if len(nodes) > 2 else 0)
        positions.append((325 + 206 * math.cos(angle), 655 + 206 * math.sin(angle)))
    for a, b, n in reversed(edges):
        width = round(5 + 30 * n / edges[0][2])
        draw.line((positions[a], positions[b]), '#a49bb6', width)
    names = [EMOJI.sub('', name).strip() or 'Sender' for name in nodes]
    for i, name in enumerate(names):
        x, y = positions[i]
        draw.ellipse((x-53, y-53, x+53, y+53), colors[i], INK, 6)
        label(x, y, str(i+1), 54, INK, 'mm')
        y = 655 + (i - (len(nodes)-1)/2) * 82
        label(635, y, str(i+1), 37, colors[i], 'mm')
        label(680, y, name, 35, width=320)

    label(62, 1005, 'MOST FREQUENT PAIRS', 37, LIME)
    label(1015, 1005, 'SWITCHES', 30, LILAC, 'rm')
    for i, (a, b, n) in enumerate(edges[:3]):
        y = 1070 + 62*i
        label(65, y, f'{a+1}  {names[a]}', 36, width=328)
        label(412, y, '↔', 38, LILAC)
        label(492, y, f'{b+1}  {names[b]}', 36, width=328)
        label(1015, y, f'{n:,}', 42, PAPER, 'rm')
    label(62, 1260, 'Thicker lines mean more speaker changes within 5 minutes.', 31)
    label(62, 1303, 'Up to 6 people · 3+ switches per pair · Replies may differ.', 29, LILAC)
    out = io.BytesIO()
    image.save(out, 'JPEG', quality=90)
    return out.getvalue()


def album(s,sample=False,images=None):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        z.writestr('Insights.txt', insight_text(s, sample=sample, live=s['live']))
        for i in range(10):
            z.writestr(f'YapWrapped-{i+1:02}.jpg',images[i] if images else render(s,i,sample))
        if len(s['awards']) > CARD_SIZE:
            z.writestr('Awards/all-awards.txt', award_text(s))
            for page in range(1, min(MAX_PHOTO_PAGES, award_pages(s))):
                i = award_index(page)
                data = images[i] if images is not None else photo(s, i, sample)
                z.writestr(f'Awards/awards-{page+1:02}.jpg', data)
            if award_pages(s) > MAX_PHOTO_PAGES:
                z.writestr('Awards/all-awards.html', full_awards(s))
    return out.getvalue()
