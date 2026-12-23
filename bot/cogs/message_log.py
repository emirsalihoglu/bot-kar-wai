"""Message log: writes deleted and edited messages to the log channel.

Discord does not send the old text, so it is only known for messages the bot
has seen since it was started (discord.py keeps the last 1000 in RAM).
"""

import logging
from datetime import timedelta

import discord
from discord.ext import commands

log = logging.getLogger(__name__)

RED = discord.Color.red()
ORANGE = discord.Color.orange()
UNKNOWN = "*Eski içerik bilinmiyor (mesaj, bot açılmadan önce yazılmış olabilir).*"


def describe(message: discord.Message, limit: int) -> str:
    """Message text plus attachment names, cut to the limit."""
    text = message.content or "*(metin yok)*"
    if message.attachments:
        text += "\nEkler: " + ", ".join(a.filename for a in message.attachments)
    return text if len(text) <= limit else text[: limit - 1] + "…"


class MessageLog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def _log_channel(self, guild_id: int | None, source_id: int) -> discord.TextChannel | None:
        """The log channel, or None if logging is off or the event is from the log channel itself."""
        if guild_id is None:
            return None
        channel_id = self.bot.db.get_channel_setting(guild_id, "log")
        if not channel_id or channel_id == source_id:
            return None
        return self.bot.get_channel(channel_id)

    async def _send(self, channel: discord.TextChannel, embed: discord.Embed):
        embed.timestamp = discord.utils.utcnow()
        try:
            await channel.send(embed=embed)
        except discord.HTTPException as e:
            log.error(f"Message log failed: {e}")

    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent):
        channel = self._log_channel(payload.guild_id, payload.channel_id)
        message = payload.cached_message
        if channel is None or (message and message.author.bot):
            return
        embed = discord.Embed(
            title="Mesaj silindi", color=RED, description=describe(message, 3500) if message else UNKNOWN
        )
        embed.add_field(name="Yazan", value=message.author.mention if message else "Bilinmiyor")
        embed.add_field(name="Kanal", value=f"<#{payload.channel_id}>")
        await self._send(channel, embed)

    @commands.Cog.listener()
    async def on_raw_bulk_message_delete(self, payload: discord.RawBulkMessageDeleteEvent):
        channel = self._log_channel(payload.guild_id, payload.channel_id)
        if channel is None:
            return
        messages = sorted(payload.cached_messages, key=lambda m: m.id)
        lines = [f"**{m.author.display_name}:** {describe(m, 200)}" for m in messages]
        text = "\n".join(lines) or UNKNOWN
        embed = discord.Embed(
            title=f"{len(payload.message_ids)} mesaj toplu silindi",
            color=RED,
            description=text if len(text) <= 4000 else text[:3999] + "…",
        )
        embed.add_field(name="Kanal", value=f"<#{payload.channel_id}>")
        await self._send(channel, embed)

    @commands.Cog.listener()
    async def on_raw_message_edit(self, payload: discord.RawMessageUpdateEvent):
        channel = self._log_channel(payload.guild_id, payload.channel_id)
        before, after = payload.cached_message, payload.message
        if channel is None or after.author.bot:
            return
        # Link previews and pins also arrive as "edits"; only log real text changes.
        if before:
            if before.content == after.content:
                return
        elif not after.edited_at or discord.utils.utcnow() - after.edited_at > timedelta(minutes=1):
            return

        old = describe(before, 1800) if before else UNKNOWN
        embed = discord.Embed(
            title="Mesaj düzenlendi",
            color=ORANGE,
            description=f"**Eski**\n{old}\n\n**Yeni**\n{describe(after, 1800)}",
        )
        embed.add_field(name="Yazan", value=after.author.mention)
        embed.add_field(name="Kanal", value=f"<#{payload.channel_id}>")
        embed.add_field(name="Bağlantı", value=f"[Mesaja git]({after.jump_url})")
        await self._send(channel, embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(MessageLog(bot))
