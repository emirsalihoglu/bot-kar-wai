"""Database backups in data/backups.

- Automatic: the first start of each day saves one copy; the newest 7 are kept.
- Manual: backup.bat (python -m bot.backup) saves an extra copy that is never deleted automatically.

To restore: stop the bot, copy a backup over data/bot.db, start the bot.
"""

import logging
import sqlite3
from datetime import datetime
from pathlib import Path

from bot.config import BACKUP_DIR, DB_PATH

KEEP_DAILY = 7

log = logging.getLogger(__name__)


def _copy(target: Path):
    """Uses SQLite's own backup, which is safe even while the bot is running."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    unfinished = target.with_suffix(".tmp")
    source = sqlite3.connect(DB_PATH)
    copy = sqlite3.connect(unfinished)
    try:
        source.backup(copy)
    finally:
        copy.close()
        source.close()
    unfinished.replace(target)  # a half-written copy never looks like a finished backup


def daily_backup():
    """Called on startup. A failed backup is logged but never stops the bot."""
    target = BACKUP_DIR / f"daily-{datetime.now():%Y-%m-%d}.db"
    if not DB_PATH.exists() or target.exists():
        return
    try:
        _copy(target)
        for old in sorted(BACKUP_DIR.glob("daily-*.db"))[:-KEEP_DAILY]:
            old.unlink()
        log.info("Database backed up: %s", target.name)
    except (OSError, sqlite3.Error) as e:
        log.error("Backup failed: %r", e)


def manual_backup():
    if not DB_PATH.exists():
        print("There is no database to back up yet.")
        return
    target = BACKUP_DIR / f"manual-{datetime.now():%Y-%m-%d_%H-%M-%S}.db"
    _copy(target)
    print(f"Backup saved: {target}")


if __name__ == "__main__":
    manual_backup()
