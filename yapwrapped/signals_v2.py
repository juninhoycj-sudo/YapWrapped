"""Local signals shared between JSON imports and group tracking."""
import os
import re
from collections import Counter

NOISE = set("""a an the in to at by is of if so as on be he it go or do we me i am my us up
for and but are im ok no ya ye oh ah ur idk rt like just how what can now got its
you your been going gonna very only them dont wanna want have her his she him this that 
here there with from were get was then why too let know out sure really also all when""".split())
KEEP = {'oh my god','see you','on my way','i love you','miss you','love you','can or not',
        'touch grass','lets go','let s go','wait what','what the hell','no way','good night',
        'good morning','thank you','oh shit','see how','how sia','cannot lah','can lah'}
TOKEN = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
SIGNALS = {
    'Laugh track':r'\b(?:[ah]{4,}|he(?:he)+|lmao+|lol+)\b|😂|🤣',
    'Supper planner':r'\b(?:supper|makan|dinner|brunch|lunch|kopi|boba|hotpot|haidilao)\b',
    'Apology tour':r'\b(?:sorry+|sry+|psps|paiseh|my bad|apologies)\b',
    'Singlish MVP':r'\b(?:lah+|leh+|lor+|sia+|meh+|walao|wah+|alamak|paiseh|sian+|shiok|aiyo+)\b',
    'Question machine':r'[?？]',
    'Hype squad':r'\b(?:slay+|congrats+|jiayou|proud|lets go+|you got this)\b|🔥|👏',
    'On the way':r'\b(?:otw|omw|on (?:my|the) way|reaching|coming soon|be there soon)\b',
    'Plot twist':r'\b(?:wait+|guess what|hear me out|actually)\b',
    'Link dealer':r'https?://|www\.',
    'Heart supplier':r'[❤💜💕💖💗🫶🥰😍💙💚💛💓]',
}
PATTERNS={title:re.compile(pattern,re.I) for title,pattern in SIGNALS.items()}


def tags(text):
    result=[title for title,pattern in PATTERNS.items() if pattern.search(text)]
    if len(text)>=250:
        result.append('Essayist')
    if len(text)>=6 and text.isupper():
        result.append('Caps lock')
    return result


def phrases(text):
    seen=set()
    for part in re.split(r'[.!?,;\n…！？。]+',text.casefold()):
        tokens=[m.group().replace("’","'") for m in TOKEN.finditer(part)]
        for n in (2,3):
            for i in range(len(tokens)-n+1):
                seq=tokens[i:i+n]
                phrase=' '.join(seq)
                if phrase in KEEP or (all(2<=len(t)<=18 and t not in NOISE for t in seq)
                                      and len(set(seq))>1):
                    seen.add(phrase)
    return seen


def sender_name(m):
    sender = m.get('from')
    if isinstance(sender, dict):
        return ' '.join(v for v in (sender.get('first_name'), sender.get('last_name'))
                        if isinstance(v, str)) or str(sender.get('username') or '')
    return sender if isinstance(sender, str) else ''


def sender_id(m):
    sender = m.get('from')
    uid = m.get('from_id') or (sender.get('id') if isinstance(sender, dict) else None)
    return str(uid).removeprefix('user')[:128] if uid else ''


def bot_sender(m):
    sender = m.get('from')
    nested = sender if isinstance(sender, dict) else {}
    flags = (m.get('is_bot'), m.get('from_is_bot'), m.get('sender_is_bot'), nested.get('is_bot'))
    if any(flags) or m.get('sender_chat') or str(m.get('from_id', '')).startswith('channel'):
        return True
    if any(flag is False for flag in flags):
        return False
    username = str(m.get('from_username') or m.get('username') or nested.get('username') or '').lower()
    name = sender_name(m).strip()
    return username.endswith('bot') or bool(re.search(r'(?i)(?:^|[ _@-])bot$|^@\w+bot$', name)
                                           or re.search(r'[a-z0-9]Bot$', name))


def excluded_ids():
    return {s.strip().removeprefix('user') for s in os.getenv('EXCLUDE_IDS','').split(',') if s.strip()}


def highlights(counts, names, counters, active_days):
    """Pick a real habit per sender. Prefer variety, then reuse titles for similar habits."""
    total = sum(counts.values())
    candidates = []
    for title, counter in counters.items():
        baseline = sum(counter.values()) / total
        for who, n in counter.items():
            if n:
                # Reward distinctive habits and give repeated evidence more weight.
                score = n / counts[who] / (baseline + .01) * min(1, n / 4)
                candidates.append((score, title, who, n))
    candidates.sort(key=lambda item: -item[0])
    winners = {}
    used = set()
    for _, title, who, n in candidates:
        if who not in winners and title not in used:
            winners[who] = (title, names[who], n)
            used.add(title)
    for _, title, who, n in candidates:
        winners.setdefault(who, (title, names[who], n))
    for who, n in counts.most_common():
        if who in winners:
            continue
        if active_days[who] > 1:
            award = 'Regular', names[who], active_days[who]
        else:
            award = ('Cameo' if n == 1 else 'Contributor'), names[who], n
        winners[who] = award
    return list(winners.values())
