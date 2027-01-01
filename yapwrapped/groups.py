"""Opt-in group recaps with scoped member codes and a 30-day activity window."""
import hmac
import sqlite3
import time
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from yapwrapped.activity import InputError, activity_stats, insight_text, period
from yapwrapped.awards import award_request, award_text
from yapwrapped.cards import network_image, prepare_images, send_album
from yapwrapped.jobs import RecapQueue
from yapwrapped.messages import GROUP_HELP, GROUP_PRIVACY
from yapwrapped.signals_v2 import excluded_ids
from yapwrapped.stats import analyse
from yapwrapped.telegram_api import APIError, parse_command

SGT = timezone(timedelta(hours=8))
EPOCH = date(1970, 1, 1)
RETENTION = 30 * 86400
REPORTS = {'/wrapped', '/awards', '/insights', '/network'}
REPORT_LIMIT = 50_000

NOTICE = ("Tracking enabled. Each person must send /join before their messages count. "
          "Group reports can show your alias, activity times, habits and interactions. "
          "We store group and message IDs, a group-specific member code, times, media type and "
          "reply/forward flags for 30 days. No names, message bodies or media. "
          "Use /me for private stats, /forgetme to erase your records and opt out, or /privacy for details. "
          "Admins can erase the group with /stop.")
INFO = ("Tracking is off. After discussing it with the group, a visible admin can send /track. "
        "I need access to ordinary messages. Each person then chooses /join. "
        "See /privacy for details.")
PAUSED = ("This group's earlier tracking is paused. No new messages are counted. "
          "An admin can use /stop to erase the old records, then /track for a fresh opt-in group.")


def _time_bounds(caption):
    """Inclusive SGT dates to half-open Unix seconds, including unbounded periods."""
    start, end = period(caption)
    offset = int(SGT.utcoffset(None).total_seconds())
    return (start - EPOCH).days * 86400 - offset, ((end - EPOCH).days + 1) * 86400 - offset


class Groups:
    def __init__(self, path, me, api, *, member_key, paused=False):
        if not member_key:
            raise ValueError('Group tracking requires a private member key.')
        self.member_key = member_key
        self.paused = paused
        self.me, self.api = me, api
        self.path = path
        self.jobs = RecapQueue()
        self.report_cooldowns = {}
        if path!=':memory:':
            Path(path).parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.db=sqlite3.connect(path)
        self.db.executescript("""
        PRAGMA secure_delete=ON;
        CREATE TABLE IF NOT EXISTS groups(chat INTEGER PRIMARY KEY, start INTEGER, last INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS events(chat INTEGER, mid INTEGER, stamp INTEGER,
            sender INTEGER, name TEXT, kind TEXT, length INTEGER, flags TEXT, reply INTEGER, fwd INTEGER,
            PRIMARY KEY(chat,mid));
        CREATE INDEX IF NOT EXISTS dates ON events(stamp);
        CREATE INDEX IF NOT EXISTS chat_dates ON events(chat, stamp);
        """)
        # Existing pilot groups have no consent marker. Never silently resume them.
        if 'scope' not in {row[1] for row in self.db.execute('PRAGMA table_info(groups)')}:
            self.db.execute('ALTER TABLE groups ADD COLUMN scope TEXT')
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS participants(
            chat INTEGER, member TEXT, joined INTEGER, seen INTEGER, PRIMARY KEY(chat,member));
        CREATE INDEX IF NOT EXISTS member_events ON events(chat,sender,stamp);
        """)
        self.next_sweep=0
        self.sweep()

    def code(self, chat, start, uid):
        # A different pseudonym per bot, group and tracking period.
        context = f"yapwrapped:{self.me['id']}:{chat}:{start}:{uid}".encode()
        return 'p' + hmac.digest(self.member_key, context, 'sha256').hex()[:32]

    def sweep(self):
        now = time.time()
        if now < self.next_sweep:
            return
        with self.db:
            # Old pilot rows retain the previous expiry until erased with /stop.
            self.db.execute('DELETE FROM events WHERE stamp < ?', (now - 366 * 86400,))
            self.db.execute("""DELETE FROM events WHERE stamp < ?
                AND chat IN (SELECT chat FROM groups WHERE scope IS NOT NULL)""", (now - RETENTION,))
            self.db.execute('DELETE FROM participants WHERE seen < ?', (now - RETENTION,))
            self.db.execute("""DELETE FROM groups WHERE start < ? AND scope IS NOT NULL
                AND NOT EXISTS (SELECT 1 FROM participants WHERE participants.chat=groups.chat)""",
                            (now - RETENTION,))
        self.report_cooldowns = {k: v for k, v in self.report_cooldowns.items() if v > time.monotonic()}
        self.next_sweep = now + 3600

    def forget(self,chat):
        self.jobs.cancel(chat)
        for command in REPORTS | {'/me'}:
            self.report_cooldowns.pop((chat, command), None)
        with self.db:
            self.db.execute('DELETE FROM events WHERE chat=?',(chat,))
            self.db.execute('DELETE FROM participants WHERE chat=?', (chat,))
            self.db.execute('DELETE FROM groups WHERE chat=?',(chat,))

    def admin(self, chat, uid):
        return any(x['user']['id']==uid for x in self.api('getChatAdministrators',chat_id=chat))

    def dataset(self, chat, db=None, through=None, bounds=None):
        rows = []
        start, end = bounds or _time_bounds('')
        events = (db or self.db).execute("""
            SELECT stamp, sender, kind, reply, fwd
            FROM events WHERE chat=? AND mid<=? AND stamp>=? AND stamp<? ORDER BY mid
        """, (chat, through if through is not None else 2**63-1, start, end))
        for ts, who, kind, reply, fwd in events:
            if len(rows) >= REPORT_LIMIT:
                raise InputError('More than 50,000 messages. Please choose a shorter date range.')
            item = {'date': datetime.fromtimestamp(ts, SGT).isoformat(), 'type': 'message',
                    'from': 'Member ' + str(who)[1:7].upper(), 'from_id': 'user' + str(who), 'media_type': kind,
                    '_length': 0, '_flags': []}
            if reply:
                item['reply_to_message_id'] = True
            if fwd:
                item['forwarded_from'] = True
            rows.append(item)
        return {'messages': rows}

    def request_report(self, chat, cmd, arg, last_album, say):
        if cmd == '/wrapped' and time.time() - last_album < 90:
            return say('An album was just requested. Please wait 90 seconds between albums.')
        if self.report_cooldowns.get((chat, cmd), 0) > time.monotonic():
            return say(f'Please wait a few seconds between {cmd} requests.')
        cap, page = award_request(arg) if cmd == '/awards' else (arg, 1)
        try:
            start, end = _time_bounds(cap)
            bounds = max(start, time.time() - RETENTION), end
        except InputError as error:
            return say(str(error))
        through = self.db.execute('SELECT max(mid) FROM events WHERE chat=?', (chat,)).fetchone()[0]
        if through is None:
            return say('No new messages counted yet. Send a couple of ordinary messages, then try /wrapped.')

        def read(db):
            if cmd == '/insights':
                events = db.execute("""
                    SELECT stamp FROM events
                    WHERE chat=? AND mid<=? AND stamp>=? AND stamp<? ORDER BY stamp
                """, (chat, through, *bounds))
                return activity_stats(datetime.fromtimestamp(ts, SGT) for ts, in events)
            return self.dataset(chat, db, through, bounds)

        # File-backed jobs read up to the request on a worker-owned connection.
        # An in-memory SQLite connection must stay on its creating thread.
        try:
            snapshot = read(self.db) if self.path == ':memory:' else None
        except InputError as error:
            return say(str(error))

        def prepare():
            data = snapshot
            if data is None:
                with closing(sqlite3.connect(self.path)) as reader:
                    data = read(reader)
            if cmd == '/insights':
                return insight_text(data, live=True)
            stats = analyse(data, live=True)
            if cmd == '/awards':
                return award_text(stats, page, cap)
            if cmd == '/network':
                return network_image(stats)
            return stats, prepare_images(stats)

        def deliver(result):
            if cmd == '/network':
                return self.api('sendPhoto', chat_id=chat, files={'photo': ('network.jpg', 'image/jpeg', result)})
            if cmd != '/wrapped':
                return say(result)
            stats, images = result
            send_album(self.api, chat, stats, images=images)
            with self.db:
                self.db.execute('UPDATE groups SET last=? WHERE chat=?', (int(time.time()), chat))

        if self.jobs.submit(chat, prepare, deliver, say) and cmd != '/wrapped':
            self.report_cooldowns[chat, cmd] = time.monotonic() + 4

    def personal(self, chat, uid, member, say):
        # Never publish someone's private details to the group, even if Telegram refuses the DM.
        if self.report_cooldowns.get((chat, '/me'), 0) > time.monotonic():
            return say('Please wait a few seconds between personal reports.')
        self.report_cooldowns[chat, '/me'] = time.monotonic() + 4
        now = time.time()
        total, active, replies, recent, prior = self.db.execute("""
            SELECT count(*), count(DISTINCT (stamp+28800)/86400), sum(reply),
                   sum(stamp>=?), sum(stamp>=? AND stamp<?)
            FROM events WHERE chat=? AND sender=? AND stamp>=?
        """, (now-7*86400, now-14*86400, now-7*86400, chat, member, now-RETENTION)).fetchone()
        text = (f"✳ Your group recap · Member {member[1:7].upper()}\n"
                f"Last 30 days\nMessages · {total:,}\nActive days · {active}\nExplicit replies · {replies or 0:,}\n\n"
                f"Messages in the last 7 days · {recent or 0:,}\nPrevious 7 days · {prior or 0:,}\n"
                "Only messages seen after you joined count. Send /forgetme in the group to erase them.")
        try:
            self.api('sendMessage', chat_id=uid, text=text)
        except APIError as error:
            if error.code not in (400, 403):
                raise
            return say(f"Open https://t.me/{self.me['username']} privately and press Start, then retry /me here.")

    def handle(self,update):
        self.sweep()
        change=update.get('my_chat_member')
        if change:
            chat=change['chat']['id']
            status=change['new_chat_member']['status']
            if status in ('left','kicked'):
                self.forget(chat)
            elif change['chat']['type'] in ('group','supergroup') and change['old_chat_member']['status'] in ('left','kicked'):
                self.forget(chat)
                self.api('sendMessage',chat_id=chat,text=INFO)
            return
        m=update.get('message',{})
        if m.get('chat',{}).get('type') not in ('group','supergroup'):
            return
        chat=m['chat']['id']
        if 'migrate_to_chat_id' in m:
            self.forget(chat)
            return
        user=m.get('from',{})
        if not user.get('id') or user.get('is_bot') or m.get('sender_chat'):
            return
        def say(text):
            self.api('sendMessage',chat_id=chat,text=text)
        group=self.db.execute('SELECT start,last,scope FROM groups WHERE chat=?',(chat,)).fetchone()
        text=m.get('text','').strip()
        active = group and group[2] == self.code(chat, group[0], 'scope')
        uid = user['id']
        member = self.code(chat, group[0], uid) if active else None
        if text.startswith('/'):
            cmd, dest, arg = parse_command(text)
            if dest and dest!=self.me['username'].lower():
                return
            if cmd == '/start' and arg == 'setup':
                return say(GROUP_HELP)
            if cmd == '/help':
                return say(GROUP_HELP)
            if cmd == '/privacy':
                return say(GROUP_PRIVACY)
            if cmd not in REPORTS and cmd not in ('/track', '/stop', '/status', '/join', '/forgetme', '/me'):
                return
            if self.paused and cmd not in ('/stop', '/forgetme'):
                return say('Group tracking and reports are paused by the host. /forgetme and /stop still work.')
            if cmd in ('/track','/stop') and not self.admin(chat,user['id']):
                return say('Only a group admin can start or erase tracking.')
            if cmd=='/stop':
                self.forget(chat)
                return say('Tracking stopped and local group records deleted. Previously posted photos remain in Telegram.')
            if cmd=='/track' and not group:
                if not self.me.get('can_read_all_group_messages'):
                    member=self.api('getChatMember',chat_id=chat,user_id=self.me['id'])
                    if member['status']!='administrator':
                        return say('I can’t see ordinary messages. Make me a group admin or have the owner disable Group Privacy and re-add me, then send /track.')
                say(NOTICE)
                with self.db:
                    self.db.execute('INSERT INTO groups(chat,start,scope) VALUES(?,?,?)',
                                    (chat, m['date'], self.code(chat, m['date'], 'scope')))
                return
            if not group:
                return say(INFO)
            if cmd == '/forgetme' and (active or group[2] is None):
                with self.db:
                    deleted = self.db.execute('DELETE FROM events WHERE chat=? AND sender=?', (chat, member or uid))
                    self.db.execute('DELETE FROM participants WHERE chat=? AND member=?', (chat, member))
                if deleted.rowcount:
                    self.jobs.cancel(chat)
                return say('Your local records here are erased. You are opted out. Earlier Telegram posts remain.')
            if not active:
                return say(PAUSED)
            if cmd == '/join':
                if str(uid) in excluded_ids():
                    return say('This account is excluded from tracking.')
                with self.db:
                    self.db.execute("""INSERT INTO participants VALUES(?,?,?,?)
                        ON CONFLICT(chat,member) DO UPDATE SET seen=max(seen,excluded.seen)""",
                                    (chat, member, m['date'], m['date']))
                return say('Joined. Only new messages count. Use /me for your private recap or /forgetme to opt out.')
            if cmd == '/me':
                if not self.db.execute('SELECT 1 FROM participants WHERE chat=? AND member=?',
                                       (chat, member)).fetchone():
                    return say('Send /join first if you want your messages counted. See /privacy.')
                return self.personal(chat, uid, member, say)
            if cmd not in REPORTS:
                count, first, last = self.db.execute(
                    'SELECT count(*), min(stamp), max(stamp) FROM events WHERE chat=? AND stamp>=?',
                    (chat, time.time()-RETENTION)).fetchone()
                coverage = 'No recent messages yet.'
                if count:
                    start = datetime.fromtimestamp(first, SGT)
                    end = datetime.fromtimestamp(last, SGT)
                    coverage = f'{count:,} observed messages · {start:%d %b %Y %H:%M} – {end:%d %b %Y %H:%M} SGT.'
                return say(f'{coverage} Tracking may have gaps.\n\n{NOTICE}')
            return self.request_report(chat, cmd, arg, group[1], say)
        if self.paused or not active or m.get('date', 0) < group[0] or m.get('date', 0) < time.time() - RETENTION:
            return
        if str(uid) in excluded_ids() or not self.db.execute(
                'SELECT 1 FROM participants WHERE chat=? AND member=? AND joined<=? AND seen>=?',
                (chat, member, m['date'], time.time() - RETENTION)).fetchone():
            return
        media=next((key for key in ('sticker','voice','photo','video','animation','video_note','audio',
                    'document','poll','location','contact','dice') if key in m),'')
        if not media and not text:
            return
        kind = {'voice': 'voice_message', 'video': 'video_file'}.get(media, media)
        with self.db:
            # Leave legacy name, length and text-derived labels empty.
            self.db.execute('INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?,?,?,?,?)',
                            (chat, m['message_id'], m['date'], member, '', kind, 0, '[]',
                             'reply_to_message' in m, 'forward_origin' in m))
            self.db.execute('UPDATE participants SET seen=max(seen,?) WHERE chat=? AND member=?',
                            (m['date'], chat, member))
