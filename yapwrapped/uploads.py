"""Read single-chat uploads in memory, including compressed Telegram Desktop JSON."""
from io import BufferedReader, BytesIO
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED
from zlib import error as ZlibError

import ijson
from ijson.common import ObjectBuilder

from yapwrapped.activity import InputError, period
from yapwrapped.stats import analyse_messages
from yapwrapped.telegram_api import APIError

UPLOAD_MB = 20
JSON_MB = 100
LIMIT = UPLOAD_MB * 1_000_000
JSON_LIMIT = JSON_MB * 1_000_000
MESSAGE_LIMIT = 300_000
SENDER_LIMIT = 20_000
TOO_LARGE = (f'Telegram downloads stop at {UPLOAD_MB} MB. Compress just result.json into a ZIP '
             f'(up to {JSON_MB} MB of JSON). If the ZIP is still too large, use /offline with the original JSON.')
ZIP_HELP = 'Send one unencrypted ZIP containing only result.json, without media. See /export.'
CHAT_HELP = 'Choose result.json exported from one chat. Account-wide archives are unsupported.'


def _messages(stream):
    """Validate the root and build only one messages[] entry at a time."""
    depth = 0
    found = reading = expecting = False
    builder = None
    if stream.peek(3).startswith(b'\xef\xbb\xbf'):
        stream.read(3)
    for event, value in ijson.basic_parse(stream, use_float=True):
        if depth == 0 and event != 'start_map':
            raise InputError(CHAT_HELP)
        if expecting:
            if event != 'start_array' or found:
                raise InputError(CHAT_HELP)
            found = reading = True
            expecting = False
        elif depth == 1 and event == 'map_key' and value == 'messages':
            expecting = True
        elif reading and depth == 2 and event == 'end_array':
            reading = False
        elif reading:
            if depth == 2:
                builder = ObjectBuilder()
                parts = characters = 0
            parts += 1
            if isinstance(value, str):
                characters += len(value)
            if parts > 50_000 or characters > 1_000_000:
                raise InputError('A single message is too complex. Try /offline.')
            builder.event(event, value)

        if event in ('start_map', 'start_array'):
            depth += 1
            if depth > 64:
                raise InputError('The JSON is too deeply nested. Choose a single-chat export.')
        elif event in ('end_map', 'end_array'):
            depth -= 1
        if builder is not None and depth == 2:
            yield builder.value
            builder = None
    if not found:
        raise InputError(CHAT_HELP)


def _analyse(open_stream, caption):
    def messages():
        with BufferedReader(open_stream()) as source:
            yield from _messages(source)

    return analyse_messages(messages, caption, max_messages=MESSAGE_LIMIT, max_senders=SENDER_LIMIT)


def _zipped(raw, caption):
    # Bound directory parsing before ZipFile builds objects for every central entry.
    if raw.count(b'PK\x01\x02') > 32:
        raise InputError(ZIP_HELP)
    with ZipFile(BytesIO(raw)) as archive:
        files = [entry for entry in archive.infolist() if not entry.is_dir()]
        if len(files) != 1:
            raise InputError(ZIP_HELP)
        entry = files[0]
        if (not entry.filename.lower().endswith('.json') or entry.flag_bits & 1
                or entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED)):
            raise InputError(ZIP_HELP)
        if entry.file_size > JSON_LIMIT:
            raise InputError(f'The JSON inside the ZIP exceeds {JSON_MB} MB. Export a shorter period or use /offline.')
        # ZipExtFile bounds output to file_size and checks CRC on reaching EOF.
        # Never extract paths or write a chat to disk.
        return _analyse(lambda: archive.open(entry), caption)


def analyse_upload(api, document, caption):
    name = document.get('file_name', '').lower()
    if not name.endswith(('.json', '.zip')):
        raise InputError('Choose a single-chat JSON or ZIP. See /export or /offline.')
    if document.get('file_size', 0) > LIMIT:
        raise InputError(TOO_LARGE)
    period(caption)
    try:
        raw = api.download(document['file_id'], LIMIT)
    except APIError as exc:
        if exc.reason == 'file too large':
            raise InputError(TOO_LARGE) from None
        raise
    if len(raw) > LIMIT:
        raise InputError(TOO_LARGE)
    try:
        if name.endswith('.zip'):
            return _zipped(raw, caption)
        return _analyse(lambda: BytesIO(raw), caption)
    except (BadZipFile, ZlibError, EOFError, NotImplementedError):
        raise InputError(ZIP_HELP) from None
    except ijson.JSONError:
        raise InputError('Could not parse the export. Check your JSON and try /export.') from None
