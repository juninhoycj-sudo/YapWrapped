"""Stable V2.1 database keys map to reader-facing titles and one-line evidence."""
# Keep these keys in sync with signals_v2.tags and stats.analyse. Do not
# rename stored keys when changing copy. Existing groups have them on disk.
AWARDS = {
    'Laugh track': ('Laughs at everything', 'with laughter'),
    'Supper planner': ('Always hungry', 'about food or drinks'),
    'Apology tour': ('Sorry ah', 'with an apology'),
    'Singlish MVP': ('Can lah', 'with Singlish'),
    'Question machine': ('One more question', 'with a question mark'),
    'Hype squad': ('Biggest cheerleader', 'with cheers or hype'),
    'On the way': ('Forever OTW', 'about being en route'),
    'Plot twist': ('Wait, hear me out', 'like “wait” or “actually”'),
    'Link dealer': ('You need to see this', 'with a web link'),
    'Heart supplier': ('All heart', 'with hearts or affection'),
    'Essayist': ('Wrote a whole essay', 'of 250+ characters'),
    'Caps lock': ('WHY ARE WE YELLING?', 'in all caps (6+ chars)'),
    'Chat reviver': ('Broke the silence', 'after 6+ hours of quiet'),
    'Night owl': ('Still awake?', 'from midnight to 5 am'),
    'Double texter': ('And another thing', 'as fast follow-ups'),
    'Sticker dealer': ('Says it in stickers', 'sent as stickers'),
    'Voice note DJ': ('Started a podcast', 'sent as voice notes'),
    'Quick draw': ('Already typing', 'within 10s of a handoff'),
}


FALLBACKS = {'Cameo': 'Special guest', 'Contributor': 'In the mix', 'Regular': 'Keeps coming back'}
CARD_SIZE = 4
TEXT_SIZE = 16


def award_copy(key, count):
    if key == 'Quick draw':
        return AWARDS[key][0], f'{count:,} fast turn{"s" if count != 1 else ""} within 10 seconds'
    if key == 'Double texter':
        return AWARDS[key][0], f'{count:,} follow-up{"s" if count != 1 else ""} within a minute'
    if key == 'Regular':
        return FALLBACKS[key], f'Joined in on {count:,} days'
    if key in FALLBACKS:
        return FALLBACKS[key], f'{count:,} message{"s" if count != 1 else ""} sent'
    title, detail = AWARDS.get(key, (key, 'matching this habit'))
    if key in ('Voice note DJ', 'Sticker dealer'):
        unit = 'voice note' if key == 'Voice note DJ' else 'sticker'
        suffix = '' if count == 1 else 's'
        return title, f'{count:,} {unit}{suffix} sent'
    noun = 'message' if count == 1 else 'messages'
    return title, f'{count:,} {noun} {detail}'


def award_text(stats, page=None, period=''):
    """Full list for local files, or one bounded Telegram message (one-based)."""
    awards = stats['awards']
    if not awards:
        return 'No qualifying habits yet.'
    lines = [f'Chat awards · {len(awards):,} people' if len(awards) > 1 else 'Chat awards']
    if page is not None:
        pages = (len(awards) + TEXT_SIZE - 1) // TEXT_SIZE
        if not 1 <= page <= pages:
            return f'Choose a page from 1 to {pages}.'
        awards = awards[(page - 1) * TEXT_SIZE:page * TEXT_SIZE]
        if pages > 1:
            lines[0] += f' · {page}/{pages}'
    for key, person, count in awards:
        title, reason = award_copy(key, count)
        lines.append(f'{person}  ·  {title}\n{reason}')
    if page is not None and page < pages:
        prefix = f' {period}' if period else ''
        lines.append(f'Next page → /awards{prefix} page {page + 1}')
    return '\n\n'.join(lines)


def award_request(arg):
    period, sep, number = (' ' + arg.strip()).rpartition(' page ')
    if not sep:
        return arg.strip(), 1
    return period.strip(), int(number) if number.isascii() and number.isdigit() and len(number) <= 8 else 0
