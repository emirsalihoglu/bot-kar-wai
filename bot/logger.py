"""Logging: everything goes to the terminal and to logs/bot.log."""

import logging
from logging.handlers import RotatingFileHandler

import discord

from bot.config import LOG_DIR

MAX_BYTES = 1_000_000  # about 1 MB per file
OLD_FILES = 3          # bot.log.1 ... bot.log.3; older ones are deleted


def setup_logging():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    discord.utils.setup_logging(level=logging.INFO)  # terminal, with discord.py's colors

    file = RotatingFileHandler(LOG_DIR / "bot.log", maxBytes=MAX_BYTES, backupCount=OLD_FILES, encoding="utf-8")
    file.setFormatter(logging.Formatter("{asctime} {levelname:<8} {name}: {message}", "%Y-%m-%d %H:%M:%S", style="{"))
    logging.getLogger().addHandler(file)

    # Otherwise every AI request adds a line
    logging.getLogger("httpx").setLevel(logging.WARNING)
