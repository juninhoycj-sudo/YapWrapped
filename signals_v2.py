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


def bot_sender(m):
    if m.get('is_bot') or m.get('from_is_bot') or m.get('sender_is_bot'):
        return True
    sender=m.get('from')
    if isinstance(sender,dict) and sender.get('is_bot'):
        return True
    if str(m.get('from_id','')).startswith('channel'):
        return True
    username=str(m.get('from_username') or m.get('username') or '').lower()
    name=str(sender or '').strip()
    return username.endswith('bot') or bool(re.search(r'(?i)(?:^|[ _@-])bot$|^@\w+bot$',name)
        or re.search(r'[a-z0-9]Bot$',name))


def excluded_ids():
    return {s.strip().removeprefix('user') for s in os.getenv('EXCLUDE_IDS','').split(',') if s.strip()}


def highlights(counts,names,counters):
    # Only actual leaders can win. Prioritise distinctive habits over raw volume.
    minimum=min(10,max(1,sum(counts.values())//max(len(counts)*8,1)))
    candidates=[]
    for title,counter in counters.items():
        eligible=[k for k in counter if counts[k]>=minimum and counter[k]>0]
        if not eligible:
            continue
        best=max(counter[k]/counts[k] for k in eligible)
        tied=[k for k in eligible if counter[k]/counts[k]==best]
        for k in tied:
            baseline=sum(counter.values())/sum(counts.values())
            score=(best/(baseline+.01))*min(1,counter[k]/4)
            candidates.append((score,title,k,counter[k]))
    used, titles, awards=set(),set(),[]
    for _,title,k,n in sorted(candidates,key=lambda item:-item[0]):
        if k in used or title in titles or names[k] in used:
            continue
        awards.append((title,names[k],n))
        used.update([k,names[k]])
        titles.add(title)
    return awards,minimum
