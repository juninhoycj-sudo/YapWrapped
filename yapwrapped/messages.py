"""Telegram help, text summaries and inline keyboards."""
from yapwrapped import cards
from yapwrapped.uploads import JSON_MB, MESSAGE_LIMIT, SENDER_LIMIT, UPLOAD_MB

HELP = """✳ YapWrapped

/demo · Try a sample chat
/export · Learn how to send your chat
/offline · Keep your file on your device

Only upload chats you have permission to use. Telegram and the bot host process uploads."""

GROUP_HELP = """✳ Group recaps

1. Discuss tracking with everyone. A visible admin sends /track.
2. Each person who wants to participate sends /join. Only their new messages count.
3. Use /me to get your own stats privately.

/wrapped · Group album
/awards · Awards by alias
/insights · Activity patterns
/network · Map quick changes of speaker
/status · Check tracking
/privacy · What’s stored
/forgetme · Erase my data and opt out
/stop · Admins can erase the whole group

Reports use Singapore time. Add a year or two dates to narrow the range."""

GROUP_PRIVACY = """✳ Group privacy

Telegram may deliver ordinary messages to the bot. Only members who send /join are counted after an admin enables /track. We store the group ID, message IDs, times, a group-specific member code, media type and reply/forward flags. No names, raw user IDs, message text or media in new tracking records.

Group reports show aliases, times, habits and speaker changes. People may recognize you. Records expire after 30 days, and membership expires after 30 days of inactivity. Cleanup runs hourly and on startup.

/me sends your stats privately. /forgetme erases your records here. Admins can erase the whole group with /stop. Old pilot groups are paused until reset and may still have names and IDs for up to 366 days. Telegram copies and host backups are separate."""

RECAP_HELP = """✳ Your recap

/album · Swipe through the photos
/cards · Browse with buttons
/awards · Read awards as text
/insights · Find your chat’s rhythm
/stats · See more numbers
/network · Map speaker changes
/language · Find shared phrases

/share · Get a summary without names
/save · Download cards and insights
/settings · Change caption style
/clear · Forget this recap"""

OWNER_HELP = """✳ Friend access

/invite · Create a one-use link
/friends · See testers and available spots
/revoke ID · Remove a tester
/cancelinvites · Cancel unused links
/whoami · See your Telegram ID

Unused links expire after 24 hours or a restart."""

EXPORT = f"""In Telegram Desktop, open one chat → ⋮ → Export chat history. Deselect media and choose machine-readable JSON.

Send result.json here up to {UPLOAD_MB} MB. Larger chat? Compress just result.json into a ZIP. Send the ZIP up to {UPLOAD_MB} MB, with up to {JSON_MB} MB of JSON inside. Leave media files out. Stickers, voice notes and videos count when listed in the JSON.

Leave the caption blank for all dates, or add a year (2026) or a date range (2026-01-01 2026-06-30). Up to {MESSAGE_LIMIT:,} messages from {SENDER_LIMIT:,} senders in the selected period.

Only upload chats with permission. Telegram and the bot host process the file. Use /offline with the original JSON to keep it on your device."""

PRIVATE_DATA = """The bot host processes private uploads in memory. Your latest recap includes names, words, phrases, activity and speaker changes. It expires after 30 minutes or when replaced, cleared or restarted. Use /clear to erase it.

Review before sharing. Telegram copies and host backups are separate. /offline lets you analyze a file in your browser."""

PRIVACY = ("Private beta access stores a tester’s Telegram ID until /leave or owner removal. "
           "The owner can list tester IDs.\n\n" + PRIVATE_DATA + "\n\n" + GROUP_PRIVACY)
PUBLIC_PRIVACY = ("Public access needs no signup. Temporary session, preference and rate limits use your "
                  "Telegram ID in memory. Use /leave to remove a previous tester record.\n\n"
                  + PRIVATE_DATA + "\n\n" + GROUP_PRIVACY)


def button(text, data):
    return dict(text=text, callback_data=data)


def help_menu(topic, owner, public=False, username=None):
    privacy = PUBLIC_PRIVACY if public else PRIVACY
    topics = {'recap': RECAP_HELP, 'group': GROUP_HELP, 'privacy': privacy}
    if owner and not public:
        topics['owner'] = OWNER_HELP
    if topic in topics:
        return topics[topic], {'inline_keyboard': [[button('‹ Back to help', 'help:home')]]}

    rows = [[button('Recap tools', 'help:recap'), button('Group setup', 'help:group')],
            [button('Privacy', 'help:privacy')]]
    if public:
        if username:
            rows[1].append({'text': 'Add to a group', 'url': f'https://t.me/{username}?startgroup=setup'})
        footer = 'Open to everyone · /clear removes your private recap.'
    elif owner:
        footer = '/invite · Invite a friend'
        rows[1].append(button('Friend access', 'help:owner'))
    else:
        footer = '/leave · Leave the beta'
    return f'{HELP}\n\n{footer}', {'inline_keyboard': rows}


def keyboard(session, index, revision, award_page=0):
    def navigation(label, target):
        return button(label, f'{session.key}:{revision}:{target}')

    pages = cards.award_pages(session.stats)
    back = (index - 1) % 10
    forward = (index + 1) % 10
    next_label = 'Replay ↻' if index == 9 else 'Next ›'
    if index == 8:
        if award_page:
            back = f'a{award_page - 1}'
        if award_page + 1 < pages:
            forward = f'a{award_page + 1}'
            next_label = 'More awards ›'
    elif index == 9 and pages > 1:
        back = f'a{pages - 1}'
    row = [navigation('‹ Back' if index else 'Summary', back), navigation(next_label, forward)]
    return {'inline_keyboard': [row]}


def details(s):
    speed = ' · '.join(f'{name[:24]} {cards.duration(t)}' for name, t in s['speed'])
    emoji = '  '.join(f'{e[:16]} × {n:,}' for e, n in s['emoji'])
    return '\n'.join([
        f"✳ {s['total']:,} messages • {s['people']:,} senders",
        f"{s['days']:,} active days out of {s['span']:,}",
        f"{s['total']/s['days']:.1f} messages per active day",
        f"{s['chars']:,} text characters",
        f"{s['replies']:,} explicit replies • {s['forwards']:,} forwards",
        f"{s['stickers']:,} stickers • {s['voice']:,} voice notes • {s['videos']:,} videos",
        f"{s['night']:,} messages between midnight and 5 am",
        f"Most-used emoji · {emoji or 'none'}",
        '',
        f"{s['samples']:,} sender changes within 6h",
        f"{s['fast']:,} switches within 10 seconds",
        f"Fastest median turns (3+) · {speed or 'too few turns'}",
        '',
        f"Skipped bots, channels and excluded senders · {s['ignored']:,} messages",
        "/insights · See when the chat was busiest",
    ])
