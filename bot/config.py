"""Central configuration. Secrets are read from the .env file."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Project root (the folder that contains main.py)
ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _required(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise SystemExit(f"Missing {name} in .env file.")
    return value


# Secrets
DISCORD_TOKEN = _required("DISCORD_TOKEN")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

# AI model (can be changed in .env without touching the code)
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

# IDs
OWNER_ID = int(_required("OWNER_ID"))

# Folders
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "bot.db"      # SQLite database
BACKUP_DIR = DATA_DIR / "backups"  # Database backups (Stage 7)
LOG_DIR = ROOT / "logs"            # Log files (Stage 7)

# Cogs loaded on startup (files in bot/cogs/)
EXTENSIONS = [
    "bot.cogs.general",
    "bot.cogs.chat",
    "bot.cogs.reminders",
    "bot.cogs.polls",
    "bot.cogs.notes",
    "bot.cogs.welcome",
    "bot.cogs.message_log",
    "bot.cogs.moderation",
    "bot.cogs.owner",
]
