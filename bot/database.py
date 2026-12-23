"""SQLite database: one file (data/bot.db), created automatically on first start.

All times are stored as Unix timestamps (UTC seconds).
Queries are tiny, so they run directly on the event loop without a thread.
"""

import sqlite3
import time
from pathlib import Path

SCHEMA = """
-- Owner's chat history (Stage 3)
CREATE TABLE IF NOT EXISTS owner_memory (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    role        TEXT    NOT NULL CHECK (role IN ('user', 'assistant')),
    content     TEXT    NOT NULL,
    created_at  INTEGER NOT NULL
);

-- Reminders (Stage 4)
CREATE TABLE IF NOT EXISTS reminders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    guild_id    INTEGER,             -- NULL in DMs
    channel_id  INTEGER NOT NULL,
    text        TEXT    NOT NULL,
    due_at      INTEGER NOT NULL,
    created_at  INTEGER NOT NULL,
    sent_at     INTEGER              -- NULL until delivered
);
CREATE INDEX IF NOT EXISTS idx_reminders_pending ON reminders (due_at) WHERE sent_at IS NULL;

-- Personal notes (Stage 4)
CREATE TABLE IF NOT EXISTS notes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    content     TEXT    NOT NULL,
    created_at  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notes_user ON notes (user_id);

-- Users the owner allowed to use notes (Stage 4)
CREATE TABLE IF NOT EXISTS note_permissions (
    user_id     INTEGER PRIMARY KEY,
    granted_at  INTEGER NOT NULL
);

-- Days on which the owner was already greeted (Stage 5)
CREATE TABLE IF NOT EXISTS owner_greetings (
    day         TEXT    PRIMARY KEY, -- local date, YYYY-MM-DD
    greeted_at  INTEGER NOT NULL
);

-- Channels chosen with /kanal-ayarla, per server (Stage 5)
CREATE TABLE IF NOT EXISTS channel_settings (
    guild_id    INTEGER NOT NULL,
    kind        TEXT    NOT NULL,    -- 'welcome' or 'log'
    channel_id  INTEGER NOT NULL,
    PRIMARY KEY (guild_id, kind)
);
"""


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def close(self):
        self.conn.close()

    # --- Owner chat memory ---

    def load_owner_memory(self, limit: int) -> list[dict]:
        """Returns the last `limit` messages, oldest first."""
        rows = self.conn.execute(
            "SELECT role, content FROM owner_memory ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

    def add_owner_exchange(self, question: str, reply: str, keep: int):
        """Saves one exchange and deletes everything older than the last `keep` messages."""
        now = int(time.time())
        with self.conn:  # one transaction: all or nothing
            self.conn.executemany(
                "INSERT INTO owner_memory (role, content, created_at) VALUES (?, ?, ?)",
                [("user", question, now), ("assistant", reply, now)],
            )
            self.conn.execute(
                "DELETE FROM owner_memory WHERE id NOT IN "
                "(SELECT id FROM owner_memory ORDER BY id DESC LIMIT ?)",
                (keep,),
            )

    def clear_owner_memory(self):
        with self.conn:
            self.conn.execute("DELETE FROM owner_memory")

    # --- Reminders ---

    def add_reminder(self, user_id: int, guild_id: int | None, channel_id: int, text: str, due_at: int):
        with self.conn:
            self.conn.execute(
                "INSERT INTO reminders (user_id, guild_id, channel_id, text, due_at, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, guild_id, channel_id, text, due_at, int(time.time())),
            )

    def list_reminders(self, user_id: int) -> list[sqlite3.Row]:
        """The user's pending reminders, soonest first."""
        return self.conn.execute(
            "SELECT * FROM reminders WHERE user_id = ? AND sent_at IS NULL ORDER BY due_at, id", (user_id,)
        ).fetchall()

    def due_reminders(self, now: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM reminders WHERE sent_at IS NULL AND due_at <= ? ORDER BY due_at, id", (now,)
        ).fetchall()

    def mark_reminder_sent(self, reminder_id: int):
        with self.conn:
            self.conn.execute("UPDATE reminders SET sent_at = ? WHERE id = ?", (int(time.time()), reminder_id))

    def delete_reminder(self, reminder_id: int, user_id: int) -> bool:
        """Deletes a pending reminder. The user id makes sure nobody deletes someone else's."""
        with self.conn:
            cursor = self.conn.execute(
                "DELETE FROM reminders WHERE id = ? AND user_id = ? AND sent_at IS NULL", (reminder_id, user_id)
            )
        return cursor.rowcount > 0

    # --- Notes ---

    def add_note(self, user_id: int, content: str) -> int:
        with self.conn:
            cursor = self.conn.execute(
                "INSERT INTO notes (user_id, content, created_at) VALUES (?, ?, ?)",
                (user_id, content, int(time.time())),
            )
        return cursor.lastrowid

    def list_notes(self, user_id: int) -> list[sqlite3.Row]:
        """The user's notes, newest first."""
        return self.conn.execute(
            "SELECT * FROM notes WHERE user_id = ? ORDER BY id DESC", (user_id,)
        ).fetchall()

    def delete_note(self, note_id: int, user_id: int) -> bool:
        with self.conn:
            cursor = self.conn.execute("DELETE FROM notes WHERE id = ? AND user_id = ?", (note_id, user_id))
        return cursor.rowcount > 0

    # --- Note permissions ---

    def can_use_notes(self, user_id: int) -> bool:
        row = self.conn.execute("SELECT 1 FROM note_permissions WHERE user_id = ?", (user_id,)).fetchone()
        return row is not None

    def grant_notes(self, user_id: int) -> bool:
        """Returns False if the user already had permission."""
        with self.conn:
            cursor = self.conn.execute(
                "INSERT OR IGNORE INTO note_permissions (user_id, granted_at) VALUES (?, ?)",
                (user_id, int(time.time())),
            )
        return cursor.rowcount > 0

    def revoke_notes(self, user_id: int) -> bool:
        """Returns False if the user had no permission."""
        with self.conn:
            cursor = self.conn.execute("DELETE FROM note_permissions WHERE user_id = ?", (user_id,))
        return cursor.rowcount > 0

    def list_note_users(self) -> list[int]:
        rows = self.conn.execute("SELECT user_id FROM note_permissions ORDER BY granted_at").fetchall()
        return [r["user_id"] for r in rows]

    # --- Owner greeting ---

    def claim_greeting(self, day: str) -> bool:
        """Marks the day as greeted. Returns False if it already was."""
        with self.conn:
            cursor = self.conn.execute(
                "INSERT OR IGNORE INTO owner_greetings (day, greeted_at) VALUES (?, ?)", (day, int(time.time()))
            )
        return cursor.rowcount > 0

    def release_greeting(self, day: str):
        """Undoes claim_greeting when the message could not be sent."""
        with self.conn:
            self.conn.execute("DELETE FROM owner_greetings WHERE day = ?", (day,))

    # --- Channel settings ("welcome", "log") ---

    def get_channel_setting(self, guild_id: int, kind: str) -> int | None:
        row = self.conn.execute(
            "SELECT channel_id FROM channel_settings WHERE guild_id = ? AND kind = ?", (guild_id, kind)
        ).fetchone()
        return row["channel_id"] if row else None

    def set_channel_setting(self, guild_id: int, kind: str, channel_id: int | None):
        """None turns the feature off."""
        with self.conn:
            if channel_id is None:
                self.conn.execute(
                    "DELETE FROM channel_settings WHERE guild_id = ? AND kind = ?", (guild_id, kind)
                )
            else:
                self.conn.execute(
                    "INSERT OR REPLACE INTO channel_settings (guild_id, kind, channel_id) VALUES (?, ?, ?)",
                    (guild_id, kind, channel_id),
                )
