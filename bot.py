"""Run with python bot.py. Local preview: python bot.py --demo"""
import argparse
import getpass
import json
import os
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from groups import Groups
from pathlib import Path
from zipfile import ZipFile
from io import BytesIO

import cards
from stats import LIMIT, InputError, analyse, demo, period
from telegram_api import Telegram, APIError

HELP = """✳ YapWrapped

Try /demo or send a single Telegram Desktop result.json. Open the first photo and swipe through all ten.

For a live group, add me and have a group admin send /track after members agree. Use /wrapped for new messages.

For a year, add a caption like 2026. For a date range use two dates, e.g. 2026-01-01 2026-06-30. No caption covers the whole export.

Use only conversations you have permission to process. Files pass through Telegram and this bot host. For local analysis, use /offline.

/cards · Open an interactive card with Back and Next
/album · Send a fresh swipeable album
/share · Summary photo
/save · ZIP of all cards
/awards · All winners
/stats · Extra numbers
/export · Get your JSON
/settings · Choose a caption style
/privacy · See data handling
/clear · Forget your current recap"""
EXPORT = """On Telegram Desktop, open a chat → ⋮ → Export chat history. Deselect all media and choose machine-readable JSON. Send only result.json here, up to 19 MB. For larger files use /offline or export a shorter period.

I only see messages included in your export. If a group export only includes your messages, group statistics will be incomplete."""
PRIVACY = """Group admins can start live tracking with /track. Groups keep IDs, names, times, media and activity metadata locally for up to 366 days. No message bodies or media are saved. /stop deletes group records.

Private chat exports are processed in memory. No raw chats or generated photos are written to the bot’s disk. The latest recap per person (including names, words, a phrase and counts) is held in memory for 30 minutes or until replaced, cleared or restarted.

Use /clear to remove your session. Telegram can retain uploads and cards. Delete them in Telegram separately. Review photos before forwarding. /offline sends the earlier browser analyser so you can keep your JSON on your device."""
TTL = 1800


@dataclass
class Session:
    stats: dict
    sample: bool
    key: str
    expires: float
    message: int = 0
    page: int = 0
    mode: int = 0
    revision: int = 0
    last_download: float = -100
    images: dict = field(default_factory=dict)
    ids: dict = field(default_factory=dict)


def button(text, data):
    return dict(text=text, callback_data=data)


def keyboard(s, i, revision):
    def b(text, action):
        return button(text, f'{s.key}:{revision}:{action}')
    return {'inline_keyboard':[[b('‹ Back' if i else 'Summary', (i-1)%10),
                               b('Next ›' if i<9 else 'Replay ↻',(i+1)%10)]]}


def details(s):
    speed=' · '.join(f'{name[:24]} {cards.duration(t)}' for name,t in s['speed'])
    return (f"Skipped bot/channel/blocked messages: {s['ignored']:,}\n"
            f"{s['fast']:,} switches within 10 seconds\n"
            f"Fastest median turns (3+): {speed or 'too few turns'}\n"
            f"✳ {s['total']:,} messages • {s['people']:,} senders\n"
            f"{s['days']:,} active days out of {s['span']:,}\n"
            f"{s['total']/s['days']:.1f} messages per active day\n"
            f"{s['chars']:,} text characters\n"
            f"{s['replies']:,} explicit replies • {s['forwards']:,} forwards\n"
            f"{s['stickers']:,} stickers • {s['voice']:,} voice notes • {s['videos']:,} videos\n"
            f"{s['samples']:,} sender changes within 6h\n"
            f"{s['night']:,} messages between midnight and 5 am\n"
            f"Most-used emoji: "+('  '.join(f'{e[:16]} × {n:,}' for e,n in s['emoji']) or 'none'))


class Bot:
    def __init__(self, api, owner=None, pin=None, groups=None, *, albums=True, ack_pool=None):
        self.albums=albums
        self.ack_pool=ack_pool
        self.groups=groups
        self.api, self.owner, self.pin = api,owner,pin
        self.sessions, self.styles, self.last_use = {},{},{}

    def expire(self):
        if self.groups:
            self.groups.sweep()
        now=time.monotonic()
        for uid in list(self.sessions):
            if self.sessions[uid].expires<=now:
                del self.sessions[uid]
        for book in (self.styles,self.last_use):
            for uid in list(book):
                if book[uid][1]<=now:
                    del book[uid]

    def say(self, uid, text, **extra):
        return self.api('sendMessage',chat_id=uid,text=text,**extra)

    @staticmethod
    def remember(session,index,response):
        if isinstance(response,dict) and response.get('photo'):
            ref=response['photo'][-1].get('file_id')
            if ref:
                session.ids[index]=ref

    def swipe(self,uid,s):
        # Cache Telegram's actual file_id for each album item, never file_unique_id.
        try:
            result=cards.send_album(self.api,uid,s.stats,s.sample,s.mode,s.images,s.ids)
        except APIError as e:
            if not s.ids or e.code!=400 or e.reason!='invalid photo reference':
                raise
            print(e, 'Retrying album with original images.', flush=True)
            s.ids.clear()
            result=cards.send_album(self.api,uid,s.stats,s.sample,s.mode,s.images)
        if isinstance(result,list) and len(result)==10:
            for i,photo in enumerate(result):
                self.remember(s,i,photo)

    def show(self, uid, session, i, *, fresh=False):
        caption=cards.caption(session.stats,i,session.mode,session.sample)
        if i not in session.images:
            session.images[i]=cards.render(session.stats,i,session.sample)
        # Each edit gets a distinct revision so a delayed tap cannot rewind a newer page.
        revision=session.revision+1
        common=dict(chat_id=uid,reply_markup=keyboard(session,i,revision))
        file={'photo':('card.jpg','image/jpeg',session.images[i])}
        editing=bool(session.message and not fresh)
        ref=session.ids.get(i)
        # At most one invalid-reference retry and one replacement for a lost message.
        for _ in range(3):
            try:
                if editing:
                    response=self.api('editMessageMedia',message_id=session.message,
                        media=dict(type='photo',media=ref or 'attach://photo',caption=caption),
                        files=None if ref else file,**common)
                else:
                    args={'photo':ref} if ref else {'files':file}
                    response=self.api('sendPhoto',caption=caption,**args,**common)
                    session.message=response['message_id']
            except APIError as e:
                if e.code!=400:
                    raise
                if editing and e.reason=='unchanged message':
                    # Telegram already has the desired update, e.g. after a lost response.
                    response=None
                elif ref and e.reason=='invalid photo reference':
                    print(e,'Retrying with the original photo.',flush=True)
                    session.ids.pop(i,None)
                    ref=None
                    continue
                elif editing and e.reason=='uneditable message':
                    print(e,'Opening a replacement card.',flush=True)
                    editing=False
                    continue
                else:
                    raise
            self.remember(session,i,response)
            session.page=i
            session.revision=revision
            return

    def acknowledge(self,query_id,text):
        def send():
            try:
                self.api('answerCallbackQuery',callback_query_id=query_id,text=text)
            except APIError as error:
                # A rejected callback acknowledgement must not cancel a valid navigation.
                print(error,'Callback acknowledgement failed.',flush=True)
        if self.ack_pool is None:
            send()
        else:
            self.ack_pool.submit(send)

    def extras(self,uid,action):
        s=self.sessions.get(uid)
        if not s:
            return self.say(uid,'Start a recap first with /demo or a JSON export.')
        if action in ('album','share','save','cards'):
            if time.monotonic()-s.last_download<4:
                return self.say(uid,'Please wait a few seconds between downloads.')
            s.last_download=time.monotonic()
        if action=='album':
            return self.swipe(uid,s)
        if action=='cards':
            return self.show(uid,s,0,fresh=True)
        if action=='stats':
            return self.say(uid,details(s.stats))
        if action=='awards':
            results=[f'{title} · {person[:40]} ({n:,})' for title,person,n in s.stats['awards']]
            return self.say(uid,'One title each, by highest share of personal messages. Counts in brackets.\n'+
                            ('\n'.join(results) or 'No qualifying habits yet.'))
        if action=='share':
            return self.api('sendPhoto',chat_id=uid,files={'photo':('summary.jpg','image/jpeg',s.images[9])})
        if action=='save':
            return self.api('sendDocument',chat_id=uid,caption='All ten cards. Some include names and chat words.',
                            files={'document':('YapWrapped.zip','application/zip',cards.album(s.stats,s.sample,s.images))})

    def settings(self, uid):
        buttons=[button(t,'mode:'+str(i)) for i,t in enumerate(cards.MODES)]
        return self.say(uid,'Pick a caption style for this recap and the next 30 minutes. The numbers stay the same.',
                        reply_markup={'inline_keyboard':[buttons[:3],buttons[3:]]})

    def callback(self, uid, q):
        def answer(text=''):
            self.acknowledge(q['id'],text)
        key, _, action=q.get('data','').partition(':')
        s=self.sessions.get(uid)
        if key=='mode' and action in ('0','1','2','3','4'):
            mode=int(action)
            answer(cards.MODES[mode]+' selected')
            self.styles[uid]=(mode,time.monotonic()+TTL)
            if s and s.mode!=mode:
                s.mode=mode
                if s.message:
                    self.show(uid,s,s.page)
                else:
                    self.show(uid,s,0,fresh=True)
            return
        if not s or key!=s.key or q['message'].get('message_id')!=s.message:
            return answer('This recap has expired. Send the file again or use /demo.')
        answer()
        revision,sep,target=action.partition(':')
        if sep and revision==str(s.revision) and target in list('0123456789') and int(target)!=s.page:
            self.show(uid,s,int(target))

    def handle(self, update):
        self.expire()
        if self.groups and ('my_chat_member' in update or
                update.get('message',{}).get('chat',{}).get('type') in ('group','supergroup')):
            return self.groups.handle(update)
        q=update.get('callback_query')
        m=q.get('message',{}) if q else update.get('message',{})
        actor=(q or m).get('from',{})
        uid=actor.get('id')
        if not uid or actor.get('is_bot') or m.get('chat',{}).get('type')!='private' or m['chat']['id']!=uid:
            return
        text=m.get('text','').strip()
        if self.pin:
            if not q and secrets.compare_digest(text.encode(),self.pin.encode()):
                self.owner=uid
                self.pin=None
                print('Paired. To skip pairing next time set OWNER_ID='+str(uid),flush=True)
                return self.say(uid,HELP)
            if text=='/start':
                return self.say(uid,'Send the one-time pairing code shown in your terminal. Never send a BotFather token here.')
            return
        if uid!=self.owner:
            return
        if q:
            return self.callback(uid,q)
        cmd=text.split('@')[0].split(' ')[0]
        if cmd in ('/album','/stats','/share','/save','/awards','/cards'):
            return self.extras(uid,cmd[1:])
        if cmd=='/clear':
            for book in (self.sessions,self.styles,self.last_use):
                book.pop(uid,None)
            return self.say(uid,'Session cleared. You can delete uploads and cards separately in Telegram.')
        if cmd=='/settings':
            return self.settings(uid)
        if cmd=='/offline':
            return self.api('sendDocument',chat_id=uid,caption='Open this earlier seven-card version in a desktop browser. Your JSON stays on your device.',
                        files={'document':('Chatter.html','text/html',(cards.ROOT/'offline.html').read_bytes())})
        if cmd in ('/export','/wrapped'):
            return self.say(uid,EXPORT)
        if cmd=='/privacy':
            return self.say(uid,PRIVACY)
        doc=m.get('document')
        if not doc and cmd!='/demo':
            return self.say(uid,HELP)
        if uid in self.last_use:
            return self.say(uid,'Please wait a few seconds before starting another recap.')
        self.last_use[uid]=(True,time.monotonic()+4)
        try:
            if doc:
                if not doc.get('file_name','').lower().endswith('.json') or doc.get('file_size',0)>LIMIT:
                    raise InputError('Choose a single-chat JSON up to 19 MB. See /export or /offline.')
                cap=m.get('caption','')
                period(cap)
                stats=analyse(json.loads(self.api.download(doc['file_id'],LIMIT)),cap)
            else:
                stats=demo()
        except InputError as error:
            return self.say(uid,str(error))
        except (ValueError,TypeError,KeyError,RecursionError,OverflowError):
            return self.say(uid,'Could not parse the export. Check your JSON and try /export.')
        session=Session(stats,not doc,secrets.token_hex(5),time.monotonic()+TTL,
                        mode=self.styles.get(uid,(0,))[0])
        if not self.albums:
            self.show(uid,session,0)
        for i in range(10):
            if i not in session.images:
                session.images[i]=cards.render(session.stats,i,session.sample)
        self.sessions[uid]=session
        if self.albums:
            try:
                self.swipe(uid,session)
            except APIError as e:
                if e.code!=400 or e.reason=='missing permissions':
                    raise
                print(e,'Album rejected. Falling back to interactive cards.',flush=True)
                self.show(uid,session,0)


def run():
    api=Telegram((os.getenv('TELEGRAM_BOT_TOKEN') or getpass.getpass('Paste BotFather token here (hidden), then press Enter: ')).strip(),reuse=True)
    owner=os.getenv('OWNER_ID','').strip()
    if owner and not owner.isdecimal():
        raise SystemExit('OWNER_ID must be a numeric Telegram user ID.')
    try:
        me=api('getMe')
        username=me['username']
    except APIError:
        raise SystemExit('Could not connect. Check the BotFather token and network connection.')
    pin=None if owner else secrets.token_hex(5)
    path=os.getenv('YAP_DB') or str(Path.home()/'.yapwrapped'/'groups.sqlite3')
    albums=os.getenv('YAP_VIEW','album').lower()!='buttons'
    bot=Bot(api,int(owner) if owner else None,pin,Groups(path,me,api),
            albums=albums,ack_pool=ThreadPoolExecutor(max_workers=2,thread_name_prefix='ack'))
    print('YapWrapped 2.1 -', 'Swipe albums' if albums else 'Button mode',flush=True)
    print('Open https://t.me/'+username,flush=True)
    if pin:
        print('Send this pairing code to your bot once: '+pin,flush=True)
    print('Then send /demo. For live groups use /track. Keep this window open. Ctrl+C stops the bot.',flush=True)
    offset=0
    while True:
        bot.expire()
        try:
            updates=api('getUpdates',offset=offset,timeout=25,limit=100,allowed_updates=['message','callback_query','my_chat_member'])
        except APIError as error:
            if error.code in (401,404,409):
                raise SystemExit('Check token, webhook or duplicate bot process.')
            time.sleep(max(error.delay,5))
            continue
        for update in updates:
            offset=update['update_id']+1
            try:
                bot.handle(update)
            except Exception as error:
                print('Update failed:',str(error) if isinstance(error,APIError) else type(error).__name__,flush=True)
                if isinstance(error,APIError) and error.delay:
                    time.sleep(error.delay)
                if bot.owner and (update.get('message') or update.get('callback_query',{}).get('message',{})).get('chat',{}).get('id')==bot.owner:
                    try:
                        if 'callback_query' in update:
                            bot.say(bot.owner,'That button failed. Use /album to swipe, or /cards to reopen the buttons.')
                        elif isinstance(error,APIError) and error.method=='sendMediaGroup':
                            bot.say(bot.owner,'Album delivery failed. Try /cards to open one photo at a time.')
                        else:
                            bot.say(bot.owner,'Could not finish that action. Please try again or use /offline.')
                    except APIError:
                        pass
        updates.clear()
        update=None


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--demo',action='store_true')
    p.add_argument('--local',type=Path,help='Path to a Telegram single-chat JSON')
    p.add_argument('--period',default='',help='Year or two ISO dates separated by a space')
    args=p.parse_args()
    if args.demo or args.local:
        try:
            s=analyse(json.loads(args.local.read_bytes()),args.period) if args.local else demo()
        except (OSError,ValueError,RecursionError):
            raise SystemExit('Check your single-chat JSON, file path and selected period.')
        folder=Path('preview' if not args.local else 'local-'+secrets.token_hex(3))
        with ZipFile(BytesIO(cards.album(s,not args.local))) as archive:
            archive.extractall(folder)
        print('Saved 10 images in',folder.resolve())
    else:
        try:
            run()
        except KeyboardInterrupt:
            print('Stopped.')
