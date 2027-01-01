"""Single-chat Telegram exports and live group metadata. Only aggregates leave analyse()."""
import random
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from itertools import pairwise
from statistics import median

from yapwrapped.activity import InputError, activity_stats, period
from yapwrapped.awards import AWARDS
from yapwrapped.signals_v2 import (
    NOISE, bot_sender, excluded_ids, highlights, phrases, sender_id, sender_name, tags,
)

STOP = set("""the that this for and have your with just like what there from when then
they about will dont know want some only been very more also really here https http
you are can but was not how all its out got now why yes she his our had who where
what did does should would could than has into their them were any too""".split())
BASE = r'[\U0001F300-\U0001FAFF\u2600-\u27bf\u2b50\u2b55\u231a\u231b\u23f0]\ufe0f?[\U0001F3FB-\U0001F3FF]?'
EMOJI = re.compile(r'[\U0001F1E6-\U0001F1FF]{2}|[0-9#*]\ufe0f?\u20e3|' + BASE + r'(?:\u200d' + BASE + r')*')
LINK = re.compile(r'(?:https?://|www\.|@)\S+', re.I)
WORD = re.compile(r'[^\W\d_]+')


def clean(s):
    return ''.join(c for c in s if not unicodedata.category(c).startswith('C')).strip()


def text_of(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts = (x.get('text') if isinstance(x, dict) else x for x in value)
        return ''.join(x for x in parts if isinstance(x, str))
    return ''


class Vocabulary:
    """Bound distinct terms per export. Live recaps never receive chat text."""

    def __init__(self):
        self.words = Counter()
        self.emojis = Counter()
        self.phrases = Counter()
        self.first_author = {}

    def add(self, text, who):
        text = LINK.sub(' ', text)
        for match in EMOJI.finditer(text):
            emoji = match.group()
            if len(emoji) <= 16 and (len(self.emojis) < 12_000 or emoji in self.emojis):
                self.emojis[emoji] += 1
        for phrase in sorted(phrases(text)):
            if len(self.phrases) < 60_000 or phrase in self.phrases:
                self.phrases[phrase] += 1
                if self.first_author.setdefault(phrase, who) != who:
                    self.first_author[phrase] = None
        for match in WORD.finditer(text.casefold()):
            token = match.group()
            if 3 <= len(token) <= 28 and token not in STOP and token not in NOISE:
                if len(self.words) < 80_000 or token in self.words:
                    self.words[token] += 1

    def summary(self):
        phrase, count = max(
            ((k, v) for k, v in self.phrases.items() if v >= 2),
            key=lambda item: item[1] * (1.15 if item[0].count(' ') == 2 else 1),
            default=('', 0),
        )
        shared = Counter({key: self.phrases[key] for key, author in self.first_author.items() if author is None})
        return dict(shared=shared.most_common(5), emoji=self.emojis.most_common(3), words=self.words.most_common(4),
                    phrase=phrase, phrase_n=count)


def _label_namesakes(names):
    repeated = Counter(names.values())
    seen = Counter()
    for who, name in names.items():
        if repeated[name] > 1:
            seen[name] += 1
            names[who] = f'{name} · {seen[name]}'


def _turn_stats(rows, names):
    """Count consecutive messages and handoffs, including evidence for awards."""
    opens, doubles, fast, relay = Counter(), Counter(), Counter(), Counter()
    gaps, turns = [], defaultdict(list)
    longest = 0
    breaker = None
    chain = best = 1
    solo = rows[0][1]
    for (prev, before), (stamp, who) in pairwise(rows):
        gap = int((stamp - prev).total_seconds())
        if gap > longest:
            longest, breaker = gap, who
        chain = chain + 1 if before == who and gap <= 60 else 1
        if chain > best:
            best, solo = chain, who
        if gap >= 6 * 3600:
            opens[who] += 1
        elif before != who:
            if gap <= 300:
                relay[tuple(sorted((who, before)))] += 1
            if gap <= 10:
                fast[who] += 1
            gaps.append(gap)
            turns[who].append(gap)
        elif gap <= 60:
            doubles[who] += 1

    duo = None
    if relay:
        (a, b), amount = relay.most_common(1)[0]
        duo = names[a], names[b], amount
    speeds = [(names[k], median(v)) for k, v in turns.items() if len(v) >= 3]
    speeds.sort(key=lambda item: item[1])
    # Keep a small graph for display. The full set of sender pairs stays transient.
    links = [(names[a], names[b], n) for (a, b), n in relay.most_common(12) if n >= 3]
    summary = dict(
        silence=longest if len(rows) > 1 else None, breaker=names.get(breaker, ''),
        delay=median(gaps) if gaps else None, samples=len(gaps), speed=speeds[:3],
        solo=names[solo], chain=best, duo=duo, links=links,
        opens=opens.total(), doubles=doubles.total(), fast=fast.total(),
    )
    return summary, opens, doubles, fast


def analyse(data, caption='', *, live=False):
    if not isinstance(data, dict) or not isinstance(data.get('messages'), list):
        raise InputError('Choose result.json exported from one chat. Account-wide archives are unsupported.')
    return analyse_messages(lambda: data['messages'], caption, live=live)


def analyse_messages(messages, caption='', *, live=False, max_messages=None, max_senders=None):
    """Read a fresh iterable per pass so even late bot flags apply to earlier messages."""
    start, end = period(caption)
    names, rows = {}, []
    counts = Counter()
    night, stickers, voice = Counter(), Counter(), Counter()
    vocabulary = Vocabulary()
    chars = replies = forwards = ignored = videos = 0
    habits = defaultdict(Counter)
    block = excluded_ids()
    if not live:
        # Some exports only mark the bot on a subset of its messages.
        for m in messages():
            if isinstance(m, dict) and m.get('type') == 'message' and (uid := sender_id(m)) and bot_sender(m):
                block.add(uid)
                if max_senders and len(block) > max_senders:
                    raise InputError('Too many accounts in this export. Try /offline.')
    identities = {}
    for m in messages():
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
        if max_messages and len(rows) >= max_messages:
            raise InputError(f'Over {max_messages:,} messages in that period. Add a shorter date range as the caption or use /offline.')
        name = clean(sender_name(m)[:64]) or 'Unknown'
        who = 'id:' + uid if uid else 'name:' + name
        # Retain one sender string per person across the timeline.
        who = identities.setdefault(who, who)
        names.setdefault(who, name)
        if max_senders and len(names) > max_senders:
            raise InputError(f'Over {max_senders:,} senders. Choose a shorter date range or use /offline.')
        rows.append((t, who))
        counts[who] += 1
        if t.hour < 5:
            night[who] += 1
        kind = m.get('media_type')
        if kind in ('video_file', 'video_message', 'video_note'):
            videos += 1
        if kind == 'sticker':
            stickers[who] += 1
        if kind == 'voice_message':
            voice[who] += 1
        replies += 'reply_to_message_id' in m
        forwards += 'forwarded_from' in m
        if live:
            # Older databases can contain retired activity labels.
            flags = (flag for flag in m['_flags'] if flag in AWARDS)
            chars += m['_length']
        else:
            text = text_of(m.get('text'))
            if not text:
                continue
            flags = tags(text)
            chars += len(text)
            vocabulary.add(text, who)
        for title in flags:
            habits[title][who] += 1

    rows.sort(key=lambda row: row[0])
    activity = activity_stats(stamp for stamp, _ in rows)
    _label_namesakes(names)
    active_days, last_seen = Counter(), {}
    for stamp, who in rows:
        if last_seen.get(who) != stamp.date():
            active_days[who] += 1
            last_seen[who] = stamp.date()

    turns, opens, doubles, fast = _turn_stats(rows, names)
    habits.update({'Chat reviver': opens, 'Night owl': night, 'Double texter': doubles,
                   'Sticker dealer': stickers, 'Voice note DJ': voice, 'Quick draw': fast})
    hidden = {'Night owl', 'Chat reviver', 'Double texter', 'Quick draw'}
    spotlight = [(title, c.total()) for title, c in habits.items() if title not in hidden and c]
    spotlight.sort(key=lambda item: -item[1])
    return dict(
        **activity, **turns, **vocabulary.summary(),
        people=len(names), leaders=[(names[k], v) for k, v in counts.most_common(5)],
        night=night.total(), stickers=stickers.total(), voice=voice.total(), videos=videos,
        replies=replies, forwards=forwards, chars=chars, ignored=ignored, live=live,
        spotlight=spotlight, awards=highlights(counts, names, habits, active_days),
    )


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
