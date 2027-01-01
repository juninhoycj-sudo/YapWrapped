"""Run with python bot.py. Local preview: python bot.py --demo"""
import argparse
import base64
import getpass
import json
import os
import secrets
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode
from zipfile import ZipFile

from yapwrapped import cards
from yapwrapped.activity import InputError, insight_text, period
from yapwrapped.awards import CARD_SIZE, award_request, award_text
from yapwrapped.groups import Groups
from yapwrapped.jobs import RecapQueue
from yapwrapped.messages import EXPORT, PRIVACY, PUBLIC_PRIVACY, button, details, help_menu, keyboard
from yapwrapped.stats import LIMIT, analyse, demo
from yapwrapped.telegram_api import APIError, Telegram, parse_command

RECAP_COMMANDS = {'/album', '/stats', '/insights', '/share', '/save', '/awards', '/cards', '/network', '/language'}
TESTER_LIMIT = 30
SESSION_LIMIT = 24
PUBLIC_LIMIT = 6_000_000
PUBLIC_MESSAGE_LIMIT = 50_000
TTL = 1800


@dataclass
class Session:
    stats: dict
    sample: bool
    key: str
    expires: float
    message: int = 0
    page: int = 0
    award_page: int = 0
    mode: int = 0
    revision: int = 0
    last_download: float = -100
    images: dict = field(default_factory=dict)
    ids: dict = field(default_factory=dict)


class Bot:
    def __init__(self, api, owner=None, pin=None, groups=None, *, albums=True, ack_pool=None, jobs=None, public=False):
        self.public = public
        self.bursts = OrderedDict()
        self.albums=albums
        self.ack_pool=ack_pool
        self.groups=groups
        self.jobs = jobs or (groups.jobs if groups else RecapQueue())
        if groups:
            groups.jobs = self.jobs
        self.invites={}
        if groups:
            with groups.db:
                groups.db.execute("""CREATE TABLE IF NOT EXISTS private_testers(
                    bot INTEGER, owner INTEGER, uid INTEGER, PRIMARY KEY(bot,owner,uid))""")
        self.api, self.owner, self.pin = api,owner,pin
        self.sessions, self.styles, self.last_use = {},{},{}

    def expire(self):
        if self.groups:
            self.groups.sweep()
        now=time.monotonic()
        while self.bursts and next(iter(self.bursts.values()))[0] <= now:
            self.bursts.popitem(last=False)
        for key,deadline in list(self.invites.items()):
            if now>=deadline:
                del self.invites[key]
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
        results = cards.send_album(self.api,uid,s.stats,s.sample,s.mode,s.images,s.ids)
        for index, response in results.items():
            self.remember(s, index, response)

    def show(self, uid, session, i, *, fresh=False, award_page=0):
        caption=cards.caption(session.stats,i,session.mode,session.sample)
        index = cards.award_index(award_page) if i == 8 else i
        image = session.images.get(index)
        if image is None:
            image = cards.photo(session.stats, index, session.sample)
        # Each edit gets a distinct revision so a delayed tap cannot rewind a newer page.
        revision=session.revision+1
        common=dict(chat_id=uid,reply_markup=keyboard(session,i,revision,award_page))
        file={'photo':('card.jpg','image/jpeg',image)}
        editing=bool(session.message and not fresh)
        ref=session.ids.get(index)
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
                    session.ids.pop(index,None)
                    ref=None
                    continue
                elif editing and e.reason=='uneditable message':
                    print(e,'Opening a replacement card.',flush=True)
                    editing=False
                    continue
                else:
                    raise
            if index in session.images:
                self.remember(session,index,response)
            session.award_page = award_page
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

    def extras(self,uid,action,arg=''):
        s=self.sessions.get(uid)
        if not s:
            return self.say(uid,'Start a recap first with /demo or a JSON export.')
        if action in ('album','share','save','cards','network'):
            if time.monotonic()-s.last_download<4:
                return self.say(uid,'Please wait a few seconds between downloads.')
            s.last_download=time.monotonic()
        if action=='album':
            return self.swipe(uid,s)
        if action=='cards':
            return self.show(uid,s,0,fresh=True)
        if action=='stats':
            return self.say(uid,details(s.stats))
        if action == 'insights':
            if arg.strip():
                return self.say(uid, 'Use /insights for this recap. To change dates, send the export with a new caption.')
            return self.say(uid, insight_text(s.stats, sample=s.sample))
        if action=='awards':
            period_arg, page = award_request(arg)
            if period_arg:
                return self.say(uid, 'Use /awards or /awards page 2 for this recap.')
            return self.say(uid,award_text(s.stats, page))
        if action == 'language':
            return self.say(uid, cards.language_text(s.stats))
        if action == 'network':
            def send_graph(image):
                if self.sessions.get(uid) is s and s.expires > time.monotonic():
                    self.api('sendPhoto', chat_id=uid, caption='Review names before forwarding.',
                             files={'photo': ('network.jpg', 'image/jpeg', image)})
            return self.jobs.submit(uid, lambda: cards.network_image(s.stats, s.sample),
                                    send_graph, lambda text: self.say(uid, text))
        if action=='share':
            return self.api('sendPhoto',chat_id=uid,files={'photo':('summary.jpg','image/jpeg',s.images[9])})
        if action=='save':
            def deliver(archive):
                if self.sessions.get(uid) is s and s.expires > time.monotonic():
                    self.api('sendDocument', chat_id=uid,
                             caption='Your recap. Some cards include names and chat words.',
                             files={'document': ('YapWrapped.zip', 'application/zip', archive)})
            self.jobs.submit(uid, lambda: cards.album(s.stats, s.sample, s.images),
                             deliver, lambda text: self.say(uid, text))

    def settings(self, uid):
        buttons=[button(t,'mode:'+str(i)) for i,t in enumerate(cards.MODES)]
        return self.say(uid,'Pick a caption style for this recap and the next 30 minutes. The numbers stay the same.',
                        reply_markup={'inline_keyboard':[buttons[:3],buttons[3:]]})

    def callback(self, uid, q):
        def answer(text=''):
            self.acknowledge(q['id'],text)
        key, _, action=q.get('data','').partition(':')
        s=self.sessions.get(uid)
        if key == 'help':
            answer()
            return self.show_help(uid, action, q['message']['message_id'])
        if key=='mode' and action in ('0','1','2','3','4'):
            mode=int(action)
            answer(cards.MODES[mode]+' selected')
            self.styles[uid]=(mode,time.monotonic()+TTL)
            if s and s.mode!=mode:
                s.mode=mode
                if s.message:
                    self.show(uid,s,s.page,award_page=s.award_page)
                else:
                    self.show(uid,s,0,fresh=True)
            return
        if not s or key!=s.key or q['message'].get('message_id')!=s.message:
            return answer('This recap has expired. Send the file again or use /demo.')
        answer()
        revision,sep,target=action.partition(':')
        if not sep or revision != str(s.revision):
            return
        if ((s.page == 8 and target in (f'a{s.award_page-1}', f'a{s.award_page+1}'))
                or (s.page == 9 and target == f'a{cards.award_pages(s.stats)-1}')):
            page = int(target[1:])
            if 0 <= page * CARD_SIZE < len(s.stats['awards']):
                self.show(uid, s, 8, award_page=page)
        elif target in list('0123456789') and int(target)!=s.page:
            self.show(uid,s,int(target))

    def show_help(self, uid, topic='home', message_id=None):
        username = self.groups.me['username'] if self.groups else None
        text, markup = help_menu(topic, uid == self.owner, self.public, username)
        if message_id is None:
            return self.say(uid, text, reply_markup=markup)
        try:
            return self.api('editMessageText', chat_id=uid, message_id=message_id,
                            text=text, reply_markup=markup)
        except APIError as error:
            if error.reason == 'uneditable message':
                return self.say(uid, text, reply_markup=markup)
            if error.reason != 'unchanged message':
                raise

    def clear_session(self,uid):
        self.jobs.cancel(uid)
        for book in (self.sessions,self.styles,self.last_use):
            book.pop(uid,None)

    def leave_public(self, uid):
        self.clear_session(uid)
        if self.groups:
            with self.groups.db as db:
                db.execute('DELETE FROM private_testers WHERE bot=? AND owner=? AND uid=?',
                           (self.groups.me['id'], self.owner, uid))

    def access(self, uid, cmd, arg):
        """Private beta invitation handling. All owner checks use Telegram sender IDs."""
        if self.public:
            if cmd == '/whoami' and uid == self.owner:
                self.say(uid, f'Your Telegram user ID is {uid}.')
                return False
            if cmd in ('/invite', '/friends', '/whoami', '/revoke', '/cancelinvites'):
                self.say(uid, 'Public access is open. Invitations and tester management are disabled.')
                return False
            if cmd == '/leave':
                self.leave_public(uid)
                self.say(uid, 'Private recap and any previous tester access cleared. Use /forgetme in each group.')
                return False
            return True
        if not self.groups or not self.owner:
            return uid==self.owner
        db=self.groups.db
        bot_id=self.groups.me['id']
        scope=(bot_id,self.owner)
        def testers():
            return [str(r[0]) for r in db.execute(
                'SELECT uid FROM private_testers WHERE bot=? AND owner=? ORDER BY uid', scope)]

        if uid==self.owner:
            if cmd=='/invite':
                if len(testers()) + len(self.invites) >= TESTER_LIMIT:
                    self.say(uid,f'Beta limit of {TESTER_LIMIT} testers and pending invites. Use /cancelinvites to clear unused links or /friends to manage access.')
                    return False
                code=secrets.token_urlsafe(20)
                self.invites[code]=time.monotonic()+86400
                url=f"https://t.me/{self.groups.me['username']}?start=join_{code}"
                share = 'https://t.me/share/url?' + urlencode({'url': url, 'text': 'Try YapWrapped! Tap Start, then /demo for a fictional chat. Please keep this one-use link private.'})
                self.say(uid,'Share privately with ONE friend. First account to tap Start gets access. '
                         'Valid for 24 hours or until restart.\n\n'+url,
                         link_preview_options={'is_disabled':True},
                         reply_markup={'inline_keyboard':[[{'text':'Share with one friend', 'url':share}]]})
                return False
            if cmd=='/cancelinvites':
                self.invites.clear()
                self.say(uid,'All unused links cancelled. Existing testers keep access.')
                return False
            if cmd=='/friends':
                ids=testers()
                self.say(uid,f'{len(ids)} testers · {len(self.invites)} pending · {TESTER_LIMIT-len(ids)-len(self.invites)} spots left\n'
                         '/invite for a link · /cancelinvites to reset unused links · /revoke ID to remove one\n'+
                         ('\n'.join(ids) or 'No testers yet. Send /invite for a one-use link.'))
                return False
            if cmd=='/revoke':
                if not arg.isascii() or not arg.isdigit() or len(arg)>18 or int(arg)==uid:
                    self.say(uid,'Use /revoke followed by a tester ID from /friends.')
                    return False
                target=int(arg)
                with db:
                    deleted=db.execute('DELETE FROM private_testers WHERE bot=? AND owner=? AND uid=?',
                                       (*scope,target)).rowcount
                self.clear_session(target)
                self.say(uid,'Tester removed. Their Telegram copies remain.' if deleted else 'Tester ID not found.')
                return False
            if cmd=='/whoami':
                self.say(uid,f'Your Telegram user ID is {uid}. Set OWNER_ID to this number on your host.')
                return False
            return True
        active=db.execute('SELECT 1 FROM private_testers WHERE bot=? AND owner=? AND uid=?',
                          (*scope,uid)).fetchone()
        if active:
            if cmd=='/leave':
                with db:
                    db.execute('DELETE FROM private_testers WHERE bot=? AND owner=? AND uid=?',(*scope,uid))
                self.clear_session(uid)
                self.say(uid,'Private beta access and current recap removed. Delete Telegram copies separately.')
                return False
            if cmd in ('/invite','/cancelinvites','/friends','/whoami','/revoke'):
                self.say(uid,'That command is for the bot owner.')
                return False
            return True
        if cmd in ('/start', '/help'):
            code=arg.removeprefix('join_')
            if cmd == '/start' and arg.startswith('join_') and self.invites.get(code,0)>time.monotonic():
                with db:
                    db.execute('INSERT INTO private_testers VALUES (?,?,?)',(*scope,uid))
                del self.invites[code]
                self.say(uid,'Welcome to YapWrapped! Try /demo for a fictional recap.\n\n'
                         'Your Telegram ID is stored for access until you use /leave or the owner removes you. '
                         'If you upload a chat, the bot host processes it. Only use chats you have permission to analyse. '
                         'Use /help for the menu or /offline to keep your file on your device.')
            else:
                self.say(uid,'Private beta. Ask the owner for a fresh invite link.')
        return False

    def rate_limited(self, uid):
        """Bound private command bursts, including callbacks, without writing a user registry."""
        now = time.monotonic()
        if uid not in self.bursts:
            if len(self.bursts) >= 2048:
                return True
            self.bursts[uid] = [now + 10, 0]
        self.bursts[uid][1] += 1
        return self.bursts[uid][1] > 20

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
        text = '' if q else m.get('text', '').strip()
        cmd, _, arg = parse_command(text)
        if self.pin:
            if not q and secrets.compare_digest(text.encode(),self.pin.encode()):
                self.owner=uid
                self.pin=None
                print('Paired. To skip pairing next time set OWNER_ID='+str(uid),flush=True)
                return self.show_help(uid)
            if cmd == '/start':
                return self.say(uid,'The owner needs to finish setup. Never send a BotFather token here.')
            return
        if self.public and self.rate_limited(uid):
            if cmd == '/clear':
                self.clear_session(uid)
            elif cmd == '/leave':
                self.leave_public(uid)
            return
        if not self.access(uid, cmd, arg):
            return
        if q:
            return self.callback(uid,q)
        if cmd in ('/start','/help'):
            return self.show_help(uid)
        if cmd in RECAP_COMMANDS:
            return self.extras(uid, cmd[1:], arg)
        if cmd=='/clear':
            self.clear_session(uid)
            return self.say(uid,'Session cleared. You can delete uploads and cards separately in Telegram.')
        if cmd=='/settings':
            return self.settings(uid)
        if cmd=='/offline':
            return self.api('sendDocument',chat_id=uid,caption='Open this seven-card recap in a desktop browser. Your JSON stays on your device.',
                        files={'document':('YapWrapped.html','text/html',(cards.ROOT/'offline.html').read_bytes())})
        if cmd in ('/export','/wrapped'):
            return self.say(uid, EXPORT.replace('19 MB', '6 MB, 50,000 messages') if self.public else EXPORT)
        if cmd=='/privacy':
            return self.say(uid, PUBLIC_PRIVACY if self.public else PRIVACY)
        doc=m.get('document')
        if not doc and cmd!='/demo':
            return self.show_help(uid)
        if self.public and uid not in self.sessions and len(self.sessions) >= SESSION_LIMIT:
            return self.say(uid, 'Recap slots are full. Try again shortly or use /offline.')
        if uid in self.last_use:
            return self.say(uid,'Please wait a few seconds before starting another recap.')
        cap = m.get('caption', '')
        if self.jobs.submit(uid, lambda: self.prepare(doc, cap),
                            lambda result: self.publish(uid, result), lambda text: self.say(uid, text)):
            self.last_use[uid] = (True, time.monotonic()+4)

    def prepare(self, doc, cap):
        try:
            if doc:
                limit = PUBLIC_LIMIT if self.public else LIMIT
                if not doc.get('file_name','').lower().endswith('.json') or doc.get('file_size',0)>limit:
                    raise InputError(f'Choose a single-chat JSON up to {limit // 1_000_000} MB. See /export or /offline.')
                period(cap)
                data = json.loads(self.api.download(doc['file_id'], limit))
                if self.public and isinstance(data, dict) and len(data.get('messages', [])) > PUBLIC_MESSAGE_LIMIT:
                    raise InputError('Choose an export with up to 50,000 messages or use /offline.')
                stats = analyse(data, cap)
                del data
            else:
                stats = demo()
        except InputError:
            raise
        except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
            raise InputError('Could not parse the export. Check your JSON and try /export.') from None
        images = cards.prepare_images(stats, not doc)
        return stats, not doc, images

    def publish(self, uid, result):
        if self.public and uid not in self.sessions and len(self.sessions) >= SESSION_LIMIT:
            return self.say(uid, 'Recap slots are full. Try again shortly or use /offline.')
        stats, sample, images = result
        session = Session(stats, sample, secrets.token_hex(5), time.monotonic()+TTL,
                          mode=self.styles.get(uid,(0,))[0], images=images)
        if not self.albums:
            self.show(uid,session,0)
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
    access = os.getenv('YAP_ACCESS', 'public').strip().lower()
    if access not in ('public', 'invite'):
        raise SystemExit('Set YAP_ACCESS to public or invite.')
    tracking = os.getenv('YAP_GROUPS', 'enabled').strip().lower()
    if tracking not in ('enabled', 'paused'):
        raise SystemExit('Set YAP_GROUPS to enabled or paused.')
    token = (os.getenv('TELEGRAM_BOT_TOKEN') or getpass.getpass('Paste BotFather token here (hidden), then press Enter: ')).strip()
    api = Telegram(token, reuse=True)
    owner=os.getenv('OWNER_ID','').strip()
    if owner and (not owner.isdecimal() or int(owner)==0):
        raise SystemExit('OWNER_ID must be a numeric Telegram user ID.')
    try:
        me=api('getMe')
        username=me['username']
    except APIError:
        raise SystemExit('Could not connect. Check the BotFather token and network connection.')
    pin=None if owner else secrets.token_hex(5)
    path=os.getenv('YAP_DB') or str(Path.home()/'.yapwrapped'/'groups.sqlite3')
    albums=os.getenv('YAP_VIEW','album').lower()!='buttons'
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix='recap') as workers, \
            ThreadPoolExecutor(max_workers=2, thread_name_prefix='ack') as acks:
        member_key = (os.getenv('YAP_MEMBER_KEY') or token).encode()
        groups = Groups(path, me, api, member_key=member_key, paused=tracking == 'paused')
        bot = Bot(api, int(owner) if owner else None, pin, groups, albums=albums,
                  ack_pool=acks, jobs=RecapQueue(workers), public=access == 'public')
        try:
            poll(api, bot, username, pin, albums)
        finally:
            groups.db.close()


def poll(api, bot, username, pin, albums):
    print('YapWrapped -', 'Public access' if bot.public else 'Invite only', flush=True)
    print('Open https://t.me/'+username,flush=True)
    if pin:
        print('Send this pairing code to your bot once: '+pin,flush=True)
    print('Try /demo. For groups use /track then /join. Ctrl+C stops the bot.', flush=True)
    offset=0
    while True:
        bot.expire()
        bot.jobs.drain()
        try:
            updates=api('getUpdates',offset=offset,timeout=1 if bot.jobs.pending else 25,limit=100,allowed_updates=['message','callback_query','my_chat_member'])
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
                chat=(update.get('message') or update.get('callback_query',{}).get('message',{})).get('chat',{})
                if chat.get('type')=='private' and chat.get('id') and not (isinstance(error,APIError) and error.code==403):
                    try:
                        if 'callback_query' in update:
                            bot.say(chat['id'],'That button failed. Use /album to swipe, or /cards to reopen the buttons.')
                        elif isinstance(error,APIError) and error.method=='sendMediaGroup':
                            bot.say(chat['id'],'Album delivery failed. Try /cards to open one photo at a time.')
                        else:
                            bot.say(chat['id'],'Could not finish that action. Please try again or use /offline.')
                    except APIError:
                        pass
        updates.clear()
        update=None


if __name__=='__main__':
    if os.name == 'posix':
        os.umask(0o077)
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
            (folder / 'Language.txt').write_text(cards.language_text(s), encoding='utf8')
            if s['links']:
                (folder / 'Network.jpg').write_bytes(cards.network_image(s, not args.local))
            if args.demo and not args.local:
                # Only embed this run's fictional images, never files from the working folder.
                photos = ''.join('<img src="data:image/jpeg;base64,' +
                                 base64.b64encode(archive.read(name)).decode('ascii') + '">'
                                 for name in archive.namelist() if name.endswith('.jpg'))
                template = (cards.ROOT/'preview.template').read_text(encoding='utf8')
                (folder/'YapWrapped-Demo.html').write_text(
                    template.replace('<!--SAMPLE_PHOTOS-->', photos), encoding='utf8')
        print('Saved recap in',folder.resolve())
    else:
        try:
            run()
        except KeyboardInterrupt:
            print('Stopped.')
