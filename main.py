"""Entry point. Run with: python main.py (or double-click start.bat)"""

import logging
import socket
import sys

from bot.backup import daily_backup
from bot.config import DISCORD_TOKEN
from bot.core import KarWaiBot
from bot.logger import setup_logging

LOCK_PORT = 47281  # any fixed free port; only used to notice a second copy of the bot

log = logging.getLogger("main")


def lock_single_instance() -> socket.socket:
    """Two running copies would answer everything twice. The lock is released when the program ends."""
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", LOCK_PORT))
    except OSError:
        sys.exit("Bot Kar-Wai is already running in another window. Close that one first.")
    return lock


def main():
    lock = lock_single_instance()  # must stay referenced while the bot runs
    setup_logging()
    try:
        daily_backup()
        KarWaiBot().run(DISCORD_TOKEN, log_handler=None)  # logging is already set up
        log.info("Bot stopped.")
    except Exception:
        log.exception("Bot crashed")
        sys.exit(1)
    finally:
        lock.close()


if __name__ == "__main__":
    main()
