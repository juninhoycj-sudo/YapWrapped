"""Opt-in group recaps. Persist only message metadata and fixed signal labels."""
import json
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from yapwrapped.signals_v2 import tags
from yapwrapped.stats import analyse
from yapwrapped.cards import prepare_images, send_album
from yapwrapped.awards import award_request, award_text
from yapwrapped.jobs import RecapQueue

SGT=timezone(timedelta(hours=8))
GROUP_HELP = """✳ Group recaps

An admin can add me and send /track after everyone agrees. I need access to ordinary messages. Only new messages count.

/wrapped · Get the group recap
/awards · Read awards as text
/status · Check what’s tracked
/privacy · See what’s stored

Admins can use /stop to stop tracking and delete the group’s records."""

NOTICE = ("YapWrapped is counting new human messages here. /wrapped gives the group a photo album. "
          "I keep IDs, display names, times, message length, media type and fixed activity labels "
          "for up to 366 days. I don’t store message text or media. Admins can delete the group’s data with /stop.")
INFO = ("An admin can start with /track after everyone agrees. The bot needs permission to read ordinary messages. "
        "The recap covers new messages only. Use /status to check coverage and /stop to erase group data.")


class Groups:
    def __init__(self, path, me, api):
        self.me,self.api=me,api
        self.path = path
        self.jobs = RecapQueue()
        self.award_cooldowns = {}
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
        """)
        self.next_sweep=0
        self.sweep()

    def sweep(self):
        now=time.time()
        if now>=self.next_sweep:
            with self.db:
                self.db.execute('DELETE FROM events WHERE stamp < ?', (now-366*86400,))
            self.next_sweep=now+3600

    def forget(self,chat):
        self.jobs.cancel(chat)
        self.award_cooldowns.pop(chat, None)
        with self.db:
            self.db.execute('DELETE FROM events WHERE chat=?',(chat,))
            self.db.execute('DELETE FROM groups WHERE chat=?',(chat,))

    def admin(self, chat, uid):
        return any(x['user']['id']==uid for x in self.api('getChatAdministrators',chat_id=chat))

    def dataset(self,chat,db=None,through=None):
        rows=[]
        for _,_,ts,who,name,kind,length,flags,reply,fwd in (db or self.db).execute(
                'SELECT * FROM events WHERE chat=? AND mid<=? ORDER BY mid',
                (chat, through if through is not None else 2**63-1)):
            item={'date':datetime.fromtimestamp(ts,SGT).isoformat(),'type':'message','from':name,
                  'from_id':'user'+str(who),'media_type':kind,'_length':length,'_flags':json.loads(flags)}
            if reply:
                item['reply_to_message_id']=True
            if fwd:
                item['forwarded_from']=True
            rows.append(item)
        return {'messages':rows}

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
        group=self.db.execute('SELECT start,last FROM groups WHERE chat=?',(chat,)).fetchone()
        text=m.get('text','').strip()
        if text.startswith('/'):
            words=text.split(maxsplit=1)
            cmd,_,dest=words[0].lower().partition('@')
            if dest and dest!=self.me['username'].lower():
                return
            if cmd == '/help':
                return say(GROUP_HELP)
            if cmd not in ('/track','/wrapped','/awards','/stop','/status','/privacy'):
                return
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
                    self.db.execute('INSERT INTO groups(chat,start) VALUES(?,?)',(chat,m['date']))
                return
            if not group:
                return say(INFO)
            if cmd not in ('/wrapped','/awards'):
                count=self.db.execute('SELECT count(*) FROM events WHERE chat=?',(chat,)).fetchone()[0]
                since=datetime.fromtimestamp(group[0],SGT).strftime('%d %b %Y, %H:%M')
                return say(f'{count:,} messages stored. Started {since} SGT. '+NOTICE)
            through = self.db.execute('SELECT max(mid) FROM events WHERE chat=?', (chat,)).fetchone()[0]
            if through is None:
                return say('No new messages counted yet. Send a couple of ordinary messages, then try /wrapped.')
            if cmd=='/wrapped' and time.time()-group[1]<90:
                return say('An album was just requested. Please wait 90 seconds between albums.')
            arg = words[1] if len(words) > 1 else ''
            cap, page = award_request(arg) if cmd == '/awards' else (arg, 1)
            if cmd == '/awards' and self.award_cooldowns.get(chat, 0) > time.monotonic():
                return say('Please wait a few seconds between awards requests.')
            # Read file-backed histories up to the request on a worker-owned connection.
            snapshot = self.dataset(chat) if self.path == ':memory:' else None

            def prepare():
                data = snapshot
                if data is None:
                    with closing(sqlite3.connect(self.path)) as reader:
                        data = self.dataset(chat, reader, through)
                stats = analyse(data, cap, live=True)
                if cmd == '/awards':
                    return award_text(stats, page, cap)
                return stats, prepare_images(stats)

            def deliver(result):
                if cmd == '/awards':
                    return say(result)
                stats, images = result
                send_album(self.api, chat, stats, images=images)
                with self.db:
                    self.db.execute('UPDATE groups SET last=? WHERE chat=?',(int(time.time()),chat))

            if self.jobs.submit(chat, prepare, deliver, say) and cmd == '/awards':
                self.award_cooldowns[chat] = time.monotonic() + 4
            return
        if not group or m.get('date',0)<group[0] or m.get('date',0)<time.time()-366*86400:
            return
        media=next((key for key in ('sticker','voice','photo','video','animation','video_note','audio',
                    'document','poll','location','contact','dice') if key in m),'')
        if not media and not text:
            return
        content=text or m.get('caption','')
        kind={'voice':'voice_message','video':'video_file'}.get(media,media)
        name=' '.join(filter(None,[user.get('first_name'),user.get('last_name')]))[:64]
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?,?,?,?,?)',
                (chat,m['message_id'],m['date'],user['id'],name,kind,len(content),json.dumps(tags(content)),
                 'reply_to_message' in m,'forward_origin' in m))
