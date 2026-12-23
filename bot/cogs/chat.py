"""AI chat: replies when the bot is mentioned (or in DMs). Only the owner's conversation is remembered."""

import asyncio
import logging
import math
import sqlite3
import time
from collections import deque

import discord
from discord import app_commands
from discord.ext import commands

from bot import ai
from bot.permissions import address, is_owner, owner_only
from bot.personality import build_system_prompt

log = logging.getLogger(__name__)

OWNER_MEMORY_MESSAGES = 20   # last 10 exchanges (owner + bot), saved in the database
USER_COOLDOWN_SECONDS = 10   # for non-owners, protects the free Groq quota
MAX_INPUT_CHARS = 2000
DISCORD_LIMIT = 2000
INTRO = "Ben Bot Kar-Wai, Saiou'nun asistanıyım. Size nasıl yardımcı olabilirim?"


def split_message(text: str, limit: int = DISCORD_LIMIT) -> list[str]:
    """Splits long text into Discord-sized pieces, preferably at line breaks or spaces."""
    parts = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = text.rfind(" ", 0, limit)
        if cut <= 0:
            cut = limit
        parts.append(text[:cut])
        text = text[cut:].lstrip()
    if text:
        parts.append(text)
    return parts


def format_wait(seconds: float | None) -> str:
    """Turkish 'when to try again' text."""
    if seconds is None:
        return "biraz sonra"
    seconds = math.ceil(seconds)
    if seconds < 90:
        return f"{seconds} saniye sonra"
    if seconds < 3600:
        return f"yaklaşık {math.ceil(seconds / 60)} dakika sonra"
    return f"yaklaşık {math.ceil(seconds / 3600)} saat sonra"


class Chat(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.owner_memory: deque[dict] = deque(
            bot.db.load_owner_memory(OWNER_MEMORY_MESSAGES), maxlen=OWNER_MEMORY_MESSAGES
        )
        self.owner_lock = asyncio.Lock()       # one owner message at a time, keeps memory in order
        self.last_used: dict[int, float] = {}  # user id -> time of last AI request

    def _clean_text(self, message: discord.Message) -> str:
        """Removes the bot's mention and turns other mentions into readable names."""
        text = message.content
        for user in message.mentions:
            name = "" if user.id == self.bot.user.id else f"@{user.display_name}"
            text = text.replace(f"<@{user.id}>", name).replace(f"<@!{user.id}>", name)
        return text.strip()[:MAX_INPUT_CHARS]

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot:
            return
        # In servers: only when mentioned. In DMs: always.
        if message.guild is not None and self.bot.user not in message.mentions:
            return

        owner = is_owner(message.author)
        text = self._clean_text(message)

        if not text:
            await message.reply("Buyurun, Patron." if owner else INTRO, mention_author=False)
            return

        if not owner:
            now = time.monotonic()
            wait = USER_COOLDOWN_SECONDS - (now - self.last_used.get(message.author.id, 0))
            if wait > 0:
                await message.reply(
                    f"Lütfen {math.ceil(wait)} saniye bekleyip tekrar yazın.", mention_author=False
                )
                return
            self.last_used[message.author.id] = now

        async with message.channel.typing():
            if owner:
                reply = await self._owner_reply(text)
            else:
                reply = await self._user_reply(text, message.author)

        for i, part in enumerate(split_message(reply)):
            if i == 0:
                await message.reply(part, mention_author=False)
            else:
                await message.channel.send(part)

    async def _owner_reply(self, text: str) -> str:
        async with self.owner_lock:
            messages = [
                {"role": "system", "content": build_system_prompt(owner=True, name="Patron")},
                *self.owner_memory,
                {"role": "user", "content": text},
            ]
            reply, ok = await self._ask(messages, owner=True)
            if ok:
                self.owner_memory.append({"role": "user", "content": text})
                self.owner_memory.append({"role": "assistant", "content": reply})
                try:
                    self.bot.db.add_owner_exchange(text, reply, keep=OWNER_MEMORY_MESSAGES)
                except sqlite3.Error as e:  # still answer, even if saving fails
                    log.error(f"Database error (owner memory not saved): {e}")
            return reply

    async def _user_reply(self, text: str, user: discord.abc.User) -> str:
        messages = [
            {"role": "system", "content": build_system_prompt(owner=False, name=address(user))},
            {"role": "user", "content": text},
        ]
        reply, _ = await self._ask(messages, owner=False)
        return reply

    async def _ask(self, messages: list[dict], owner: bool) -> tuple[str, bool]:
        """Returns (text, success). On failure, the text is a Turkish error message."""
        try:
            return await ai.complete(messages), True
        except ai.AINotConfigured:
            log.error("AI error: GROQ_API_KEY is missing in .env")
            if owner:
                return "Groq anahtarı tanımlı değil. .env dosyasına GROQ_API_KEY eklenmeli.", False
            return "Sohbet özelliği şu an kullanılamıyor.", False
        except ai.AIRateLimited as e:
            log.error(f"AI rate limited (429), retry after: {e.retry_after}")
            when = format_wait(e.retry_after)
            if owner:
                return f"Groq'un ücretsiz kullanım limitine takıldık. {when.capitalize()} tekrar deneyebilirsiniz.", False
            return f"Şu an çok yoğunum. Lütfen {when} tekrar deneyin.", False
        except ai.AIUnavailable as e:
            log.error(f"AI error: {e}")
            if owner:
                return "Yapay zekâ servisine ulaşamadım. Ayrıntılar terminalde.", False
            return "Şu an cevap veremiyorum. Lütfen biraz sonra tekrar deneyin.", False

    @app_commands.command(name="unut", description="Patron ile olan sohbet hafızasını siler.")
    @owner_only()
    async def forget(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)  # a reply in progress may hold the lock
        async with self.owner_lock:
            count = len(self.owner_memory) // 2
            self.bot.db.clear_owner_memory()
            self.owner_memory.clear()
        await interaction.followup.send(
            f"Hafıza temizlendi, Patron. {count} konuşma silindi; hiç tanışmamışız gibi.", ephemeral=True
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(Chat(bot))
