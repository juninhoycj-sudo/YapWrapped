"""Stable V2.1 database keys map to reader-facing titles and one-line evidence."""
# Keep these keys in sync with signals_v2.tags and stats.analyse. Do not
# rename stored keys when changing copy. Existing groups have them on disk.
AWARDS = {
    'Laugh track': ('Laughs at everything', 'with laughter like “HAHA” or “LOL”'),
    'Supper planner': ('Always hungry', 'mentioning food, meals or drinks'),
    'Apology tour': ('Sorry ah', 'with “sorry”, “paiseh” or similar'),
    'Singlish MVP': ('Can lah', 'with Singlish like “lah”, “sia” or “lor”'),
    'Question machine': ('One more question', 'with a question mark'),
    'Hype squad': ('Biggest cheerleader', 'with cheers, claps or fire emojis'),
    'On the way': ('Forever OTW', 'with “otw”, “reaching” or similar'),
    'Plot twist': ('Wait, hear me out', 'with “wait”, “actually” or similar'),
    'Link dealer': ('You need to see this', 'with a web link'),
    'Heart supplier': ('All heart', 'with hearts or affectionate emojis'),
    'Essayist': ('Wrote a whole essay', 'of at least 250 characters'),
    'Caps lock': ('WHY ARE WE YELLING?', 'in all caps, 6+ characters long'),
    'Chat reviver': ('Broke the silence', 'after 6+ hours of quiet'),
    'Night owl': ('Still awake?', 'between midnight and 5 am'),
    'Double texter': ('And another thing', 'in a row within a minute of the last'),
    'Sticker dealer': ('Says it in stickers', 'sent as stickers'),
    'Voice note DJ': ('Started a podcast', 'sent as voice notes'),
    'Quick draw': ('Already typing', 'within 10s of another sender’s message'),
}


def award_copy(key, count):
    title, detail = AWARDS.get(key, (key, 'matching this habit'))
    if key in ('Voice note DJ', 'Sticker dealer'):
        unit = 'voice note' if key == 'Voice note DJ' else 'sticker'
        suffix = '' if count == 1 else 's'
        return title, f'{count:,} {unit}{suffix} sent'
    noun = 'message' if count == 1 else 'messages'
    return title, f'{count:,} {noun} {detail}'


def award_text(stats):
    if not stats['awards']:
        return 'No qualifying habits yet.'
    lines = ['One award each, ranked by the share of each person’s messages.']
    for key, person, count in stats['awards']:
        title, reason = award_copy(key, count)
        lines.append(f'{title}  ·  {person[:40]}\n{reason}')
    return '\n\n'.join(lines)
