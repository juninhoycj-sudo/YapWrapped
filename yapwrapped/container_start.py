"""Prepare Docker's mounted SQLite directory before starting the unprivileged bot."""
import os
from pathlib import Path
import sys


def start():
    if not os.environ.get('TELEGRAM_BOT_TOKEN', '').strip():
        raise SystemExit('Set TELEGRAM_BOT_TOKEN in the service variables, then deploy.')
    if not os.environ.get('OWNER_ID', '').strip():
        raise SystemExit('Set OWNER_ID before deploying. Pairing codes are only for local use.')
    if os.getuid() == 0:
        # Railway mounts volumes as root. Touch only the app directory and
        # existing SQLite files, never unrelated entries on a reused volume.
        data = Path('/data')
        db = Path(os.environ.get('YAP_DB', '/data/groups.sqlite3'))
        os.chown(data, 10001, 10001, follow_symlinks=False)
        if db.parent == data:
            for suffix in ('', '-journal', '-wal', '-shm'):
                file = db.with_name(db.name + suffix)
                if file.exists():
                    os.chown(file, 10001, 10001, follow_symlinks=False)
        os.setgroups([])
        os.setgid(10001)
        os.setuid(10001)
    os.execv(sys.executable, [sys.executable, '/app/bot.py'])


if __name__ == '__main__':
    start()
