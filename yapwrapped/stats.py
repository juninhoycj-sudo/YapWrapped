"""Single-chat Telegram Desktop exports. Only aggregates leave analyse()."""
import calendar
from yapwrapped.awards import AWARDS
from yapwrapped.signals_v2 import tags, phrases, highlights, bot_sender, sender_id, sender_name, excluded_ids, NOISE
import random
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from statistics import median

STOP = set("""the that this for and have your with just like what there from when then
they about will dont know want some only been very more also really here https http
you are can but was not how all its out got now why yes she his our had who where
what did does should would could than has into their them were any too""".split())
BASE = r'[\U0001F300-\U0001FAFF\u2600-\u27bf\u2b50\u2b55\u231a\u231b\u23f0]\ufe0f?[\U0001F3FB-\U0001F3FF]?'
EMOJI = re.compile(r'[\U0001F1E6-\U0001F1FF]{2}|[0-9#*]\ufe0f?\u20e3|' + BASE + r'(?:\u200d' + BASE + r')*')
LINK = re.compile(r'(?:https?://|www\.|@)\S+', re.I)
WORD = re.compile(r'[^\W\d_]+')
LIMIT = 19_000_000


class InputError(ValueError):
    pass


def period(caption):
    s = caption.strip()
    if s.lower() in ('', 'all'):
        return date.min, date.max
    try:
        if re.fullmatch(r'\d{4}', s):
            return date(int(s), 1, 1), date(int(s), 12, 31)
        if re.fullmatch(r'\d{4}-\d{2}-\d{2} +\d{4}-\d{2}-\d{2}', s):
            a, b = map(date.fromisoformat, s.split())
            if a <= b:
                return a, b
    except ValueError:
        pass
    raise InputError('Use a year like 2026, two dates like 2026-01-01 2026-06-30, or no caption.')


def clean(s):
    return ''.join(c for c in s if not unicodedata.category(c).startswith('C')).strip()


def text_of(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts = (x.get('text') if isinstance(x, dict) else x for x in value)
        return ''.join(x for x in parts if isinstance(x, str))
    return ''


def analyse(data, caption='', *, live=False):
    start, end = period(caption)
    if not isinstance(data, dict) or not isinstance(data.get('messages'), list):
        raise InputError('Choose result.json exported from one chat. Account-wide archives are unsupported.')
    names, rows = {}, []
    counts, days, types, words, emojis, pairs = (Counter() for _ in range(6))
    night, stickers, voice, opens, doubles = (Counter() for _ in range(5))
    hours, week = [0]*24, [0]*7
    chars = replies = forwards = 0
    block = excluded_ids()
    if not live:
        # Some exports only mark the bot on a subset of its messages.
        block.update(uid for m in data['messages'] if isinstance(m, dict)
                     and m.get('type') == 'message' and (uid := sender_id(m)) and bot_sender(m))
    ignored=0
    habits=defaultdict(Counter)
    for m in data['messages']:
        if not isinstance(m, dict) or m.get('type') != 'message':
            continue
        stamp = m.get('date')
        if not isinstance(stamp, str) or not re.match(r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d', stamp):
            continue
        try:
            t = datetime.fromisoformat(stamp[:19])
        except ValueError:
            continue
        if not start <= t.date() <= end:
            continue
        uid = sender_id(m)
        if uid in block or (not live and not uid and bot_sender(m)):
            ignored += 1
            continue
        name = clean(sender_name(m)[:64]) or 'Unknown'
        who = 'id:' + uid if uid else 'name:' + name
        names.setdefault(who, name)
        rows.append((t, who))
        counts[who] += 1
        days[t.date()] += 1
        hours[t.hour] += 1
        week[t.weekday()] += 1
        if t.hour < 5:
            night[who] += 1
        kind = m.get('media_type')
        if isinstance(kind, str):
            types[kind] += 1
        if kind == 'sticker':
            stickers[who] += 1
        if kind == 'voice_message':
            voice[who] += 1
        replies += 'reply_to_message_id' in m
        forwards += 'forwarded_from' in m
        text = text_of(m.get('text'))
        if live:
            # Older databases can contain retired activity labels.
            flags = (flag for flag in m['_flags'] if flag in AWARDS)
            chars+=m['_length']
        else:
            flags=tags(text)
            chars+=len(text)
        for title in flags:
            habits[title][who]+=1
        if live:
            continue
        text = LINK.sub(' ', text)
        for match in EMOJI.finditer(text):
            e=match.group()
            if len(e)<=16 and (len(emojis)<12000 or e in emojis):
                emojis[e]+=1
        for phrase in sorted(phrases(text)):
            if len(pairs)<60000 or phrase in pairs:
                pairs[phrase]+=1
        for match in WORD.finditer(text.casefold()):
            token = match.group()
            if 3 <= len(token) <= 28 and token not in STOP and token not in NOISE:
                if len(words) < 80000 or token in words:
                    words[token] += 1
    if not rows:
        raise InputError('No dated messages in that period. Try another year or export.')
    rows.sort(key=lambda row: row[0])
    # Keep namesakes distinct without displaying Telegram IDs.
    repeated = Counter(names.values())
    seen = Counter()
    for who, name in names.items():
        if repeated[name] > 1:
            seen[name] += 1
            names[who] = f'{name} · {seen[name]}'

    active_days, last_seen = Counter(), {}
    for t, who in rows:
        if last_seen.get(who) != t.date():
            active_days[who] += 1
            last_seen[who] = t.date()
    gaps, turns = [], defaultdict(list)
    longest = 0
    breaker=None
    relay=Counter()
    fast=Counter()
    chain=best=1
    solo=rows[0][1]
    for i in range(1, len(rows)):
        prev, before = rows[i-1]
        t, who = rows[i]
        gap = int((t-prev).total_seconds())
        if gap>longest:
            longest=gap
            breaker=who
        chain=chain+1 if before==who and gap<=60 else 1
        if chain>best:
            best,solo=chain,who
        if gap >= 21600:
            opens[who] += 1
        elif before != who:
            if gap<=300:
                relay[tuple(sorted((who,before)))]+=1
            if gap<=10:
                fast[who]+=1
            gaps.append(gap)
            turns[who].append(gap)
        elif gap <= 60:
            doubles[who] += 1
    run = streak = 0
    last_day = None
    for day in sorted(days):
        run = run+1 if last_day and (day-last_day).days == 1 else 1
        streak = max(streak, run)
        last_day = day
    first, last = min(days), max(days)
    peak, peak_n = days.most_common(1)[0]
    habits.update({'Chat reviver':opens,'Night owl':night,'Double texter':doubles,
                   'Sticker dealer':stickers,'Voice note DJ':voice,'Quick draw':fast})
    awards = highlights(counts, names, habits, active_days)
    duo=None
    if relay:
        (a,b),amount=relay.most_common(1)[0]
        duo=(names[a],names[b],amount)
    top_phrase=max(((k,v) for k,v in pairs.items() if v>=2),
                   key=lambda item:item[1]*(1.15 if item[0].count(' ')==2 else 1),default=('',0))
    spotlight=[]
    for title,c in habits.items():
        if title in ('Night owl','Chat reviver','Double texter','Quick draw') or not c:
            continue
        spotlight.append((title,sum(c.values())))
    spotlight.sort(key=lambda x:-x[1])
    return dict(total=len(rows), people=len(names), days=len(days), span=(last-first).days+1,
                year=str(first.year) if first.year==last.year else f'{first.year}–{last.year}',
                first=first.isoformat(), last=last.isoformat(), peak=peak.isoformat(), peak_n=peak_n,
                hour=hours.index(max(hours)), hours=hours, weekday=calendar.day_name[week.index(max(week))],
                leaders=[(names[k], v) for k,v in counts.most_common(5)], streak=streak,
                silence=longest if len(rows)>1 else None, delay=median(gaps) if gaps else None,
                samples=len(gaps), speed=[(names[k], median(v)) for k,v in sorted(
                    turns.items(), key=lambda x: median(x[1])) if len(v)>=3][:3],
                opens=sum(opens.values()), doubles=sum(doubles.values()), night=sum(night.values()),
                stickers=sum(stickers.values()), voice=sum(voice.values()), videos=types['video_file'],
                replies=replies, forwards=forwards, chars=chars, emoji=emojis.most_common(3),
                words=words.most_common(4), phrase=top_phrase[0],phrase_n=top_phrase[1],
                solo=names[solo],chain=best,breaker=names.get(breaker,''),duo=duo,ignored=ignored,
                live=live,spotlight=spotlight,fast=sum(fast.values()),
                awards=awards)


def demo():
    rng = random.Random(73)
    start = datetime(2026, 1, 1)
    messages = []
    for i in range(365):
        if i in range(110,116) or rng.random()<.075:
            continue
        for _ in range(rng.randint(2,7)):
            t = start + timedelta(days=i, hours=rng.choice([0,1,9,12,15,17,18,19,20,21,22,22,22,23]))
            t += timedelta(minutes=rng.randrange(45))
            for _ in range(rng.randint(3,14)):
                t += timedelta(seconds=rng.randrange(1,90))
                sender=rng.choice(['Mia','Mia','Mia','Jay','Jay','Kit','Sam'])
                if t.hour<5 and rng.random()<.6:
                    sender='Kit'
                if _==0 and rng.random()<.7:
                    sender='Jay'
                messages.append(dict(type='message',date=t.isoformat(),
                    **{'from':sender},
                    text=({'Mia':'supper tonight?', 'Sam':'paiseh lah', 'Kit':'omw', 'Jay':'wait what'}[sender]
                         if rng.random()<.27 else rng.choice(['omg 😭','HAHAHA 😭','supper tonight?','supper tonight? 🍜',
                                     'HAHAHA','wait what 💀','wait 😭','coffee?','coffee 🫶','in the','paiseh lah','otw','wait what 😭','omg slay 🔥'])),
                    media_type=rng.choice(['']*12 + (['sticker'] if sender=='Sam' else ['voice_message'] if sender=='Jay' else ['']))))
    return analyse({'messages':messages})
