"""Small Telegram Bot API transport. Exceptions omit URLs and tokens."""
import json
import re
import secrets
import time
import urllib.request
import urllib.error
from http.client import HTTPException, HTTPSConnection


def parse_command(text):
    """Normalize only the command and bot handle. Invite codes are case-sensitive."""
    parts = text.strip().split(maxsplit=1)
    if not parts or not parts[0].startswith('/'):
        return '', '', ''
    command, _, destination = parts[0].lower().partition('@')
    return command, destination, parts[1] if len(parts) > 1 else ''


# Log a fixed classification only. Telegram descriptions may echo user input.
def classify(description):
    text=(description or '').lower()
    cases={
        'expired callback':('query is too old','query id is invalid','query_id_invalid','response timeout expired'),
        'unchanged message':('message is not modified','message_not_modified'),
        'uneditable message':("message can't be edited",'message to edit not found','message_id_invalid','message identifier is not specified','message edit time expired'),
        'invalid photo reference':('wrong file identifier','wrong remote file','file_id_invalid','file reference','file_reference','wrong file_id','invalid file id','wrong type of the web page content'),
        'file too large':('file is too big','file is too large'),
        'invalid media':('failed to get http url','photo_invalid','image_process_failed','wrong type of file','media_empty','media not found','failed to get the file'),
        'bad request format':("can't parse",'cannot parse','can’t parse','field is required','must be non-empty'),
        'caption length':('caption is too long',),
        'missing permissions':('not enough rights','chat not found','bot was blocked','forbidden'),
        'rate limit':('too many requests',),
    }
    return next((label for label,terms in cases.items() if any(term in text for term in terms)),'unclassified')


class APIError(Exception):
    def __init__(self, code, delay=0, method='unknown', description=''):
        self.code = code
        self.delay = delay
        self.method = method
        self.reason = classify(description)
        super().__init__(f"Telegram {method} error {code} ({self.reason})")


def multipart(params, files):
    boundary = secrets.token_hex(24)
    parts = []
    for key, value in params.items():
        if not isinstance(value, str):
            value = json.dumps(value)
        parts.extend([f'--{boundary}', f'Content-Disposition: form-data; name="{key}"', '', value])
    for key, (name, mime, content) in files.items():
        parts.extend([f'--{boundary}', f'Content-Disposition: form-data; name="{key}"; filename="{name}"',
                      'Content-Type: '+mime, '', content])
    parts.extend(['--'+boundary+'--', ''])
    return (b'\r\n'.join(x if isinstance(x, bytes) else x.encode() for x in parts),
            'multipart/form-data; boundary='+boundary)


class Telegram:
    def __init__(self, token, *, reuse=False):
        if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
            raise SystemExit("Invalid token format. Copy the full token from BotFather.")
        # Only the serial poll/edit loop uses this socket. Auxiliary workers use urllib.
        self.reuse=reuse and not urllib.request.getproxies().get('https')
        self._connection=None
        self._base = f"https://api.telegram.org/bot{token}/"
        self._files = f"https://api.telegram.org/file/bot{token}/"

    def _poll_or_edit(self,request,method):
        # Retry a dropped persistent connection once for these two idempotent requests.
        for attempt in range(2):
            warm=self._connection is not None
            if not warm:
                self._connection=HTTPSConnection("api.telegram.org",timeout=40)
            try:
                self._connection.request("POST",request.selector,request.data,dict(request.header_items()))
                with self._connection.getresponse() as response:
                    raw=response.read()
                    try:
                        return json.loads(raw)
                    except ValueError:
                        raise APIError(response.status,method=method) from None
            except (OSError, HTTPException) as exc:
                self._connection.close()
                self._connection=None
                if not warm or attempt or isinstance(exc,TimeoutError):
                    raise

    def __call__(self, method, files=None, **params):
        started=time.monotonic()
        body, mime = multipart(params,files) if files else (json.dumps(params).encode(),'application/json')
        req = urllib.request.Request(self._base+method,data=body,headers={'Content-Type':mime})
        try:
            try:
                if self.reuse and method in ('getUpdates','editMessageMedia'):
                    data=self._poll_or_edit(req,method)
                else:
                    with urllib.request.urlopen(req, timeout=5 if method=="answerCallbackQuery" else 60) as response:
                        data=json.load(response)
            except urllib.error.HTTPError as error:
                with error:
                    try:
                        data=json.load(error)
                    except ValueError:
                        raise APIError(error.code,method=method) from None
        except (OSError, HTTPException, ValueError):
            raise APIError(0,method=method) from None
        if not isinstance(data,dict) or 'ok' not in data:
            raise APIError(0,method=method)
        if not data['ok']:
            raise APIError(data['error_code'],data.get('parameters',{}).get('retry_after',0),
                           method, data.get('description',''))
        elapsed=time.monotonic()-started
        if method in ('sendMediaGroup','editMessageMedia','sendPhoto','answerCallbackQuery') and elapsed>=1:
            print(f'Slow Telegram {method}: {elapsed:.2f}s, {len(body)//1024} KiB',flush=True)
        return data['result']

    def download(self, file_id, limit):
        info=self('getFile',file_id=file_id)
        if info.get('file_size',0)>limit:
            raise APIError(400, method='getFile', description='file is too big')
        try:
            with urllib.request.urlopen(self._files+info['file_path'],timeout=60) as response:
                raw=response.read(limit+1)
        except (OSError, HTTPException):
            raise APIError(0) from None
        if len(raw)>limit:
            raise APIError(400, method='getFile', description='file is too big')
        return raw
