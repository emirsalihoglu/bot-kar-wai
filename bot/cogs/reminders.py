"""Reminders: /hatırlat, /hatırlatıcılarım and the background delivery loop."""

import logging
import sqlite3
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from bot.permissions import is_owner
from bot.timeparse import TimeParseError, parse_when

log = logging.getLogger(__name__)

CHECK_SECONDS = 5
LATE_AFTER_SECONDS = 60
MAX_PENDING = 25   # per user; also Discord's limit for a select menu


def shorten(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def build_list(rows: list[sqlite3.Row]) -> discord.Embed:
    lines = [
        f"**{i}.** <t:{r['due_at']}:f> (<t:{r['due_at']}:R>)\n{shorten(r['text'], 80)}"
        for i, r in enumerate(rows, 1)
    ]
    return discord.Embed(title="Bekleyen hatırlatıcılar", description="\n".join(lines))


class DeleteSelect(discord.ui.Select):
    def __init__(self, rows: list[sqlite3.Row]):
        super().__init__(
            placeholder="Silmek istediğiniz hatırlatıcıyı seçin",
            options=[
                discord.SelectOption(label=f"{i}. {shorten(r['text'], 80)}", value=str(r["id"]))
                for i, r in enumerate(rows, 1)
            ],
        )

    async def callback(self, interaction: discord.Interaction):
        db = interaction.client.db
        deleted = db.delete_reminder(int(self.values[0]), interaction.user.id)
        rows = db.list_reminders(interaction.user.id)
        await interaction.response.edit_message(
            content="Hatırlatıcı silindi." if deleted else "Bu hatırlatıcı zaten gönderilmiş ya da silinmiş.",
            embed=build_list(rows) if rows else None,
            view=ReminderView(rows) if rows else None,
        )


class ReminderView(discord.ui.View):
    def __init__(self, rows: list[sqlite3.Row]):
        super().__init__(timeout=600)
        self.add_item(DeleteSelect(rows))


class Reminders(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.delivered: set[int] = set()  # sent, but not yet marked in the database
        self.failed: set[int] = set()     # already logged as failing

    async def cog_load(self):
        self.deliver_due.start()

    async def cog_unload(self):
        self.deliver_due.cancel()

    @app_commands.command(name="hatırlat", description="Belirttiğiniz zamanda size bir şeyi hatırlatır.")
    @app_commands.rename(when="zaman", text="metin")
    @app_commands.describe(when="Örn: 30dk, 2sa, 21:30, yarın 09:00, cuma 18:00", text="Ne hatırlatayım?")
    async def remind(
        self,
        interaction: discord.Interaction,
        when: app_commands.Range[str, 1, 50],
        text: app_commands.Range[str, 1, 500],
    ):
        try:
            due_at = int(parse_when(when).timestamp())
        except TimeParseError as e:
            await interaction.response.send_message(str(e), ephemeral=True)
            return

        db = self.bot.db
        if len(db.list_reminders(interaction.user.id)) >= MAX_PENDING:
            await interaction.response.send_message(
                f"En fazla {MAX_PENDING} bekleyen hatırlatıcınız olabilir. "
                "/hatırlatıcılarım ile birini silebilirsiniz.",
                ephemeral=True,
            )
            return

        db.add_reminder(interaction.user.id, interaction.guild_id, interaction.channel_id, text, due_at)
        start = "Not ettim." if is_owner(interaction.user) else "Hatırlatıcı kuruldu."
        await interaction.response.send_message(
            f"{start} <t:{due_at}:f> (<t:{due_at}:R>) bu kanalda hatırlatacağım: {text}", ephemeral=True
        )

    @app_commands.command(name="hatırlatıcılarım", description="Bekleyen hatırlatıcılarınızı gösterir ve siler.")
    async def my_reminders(self, interaction: discord.Interaction):
        rows = self.bot.db.list_reminders(interaction.user.id)
        if not rows:
            await interaction.response.send_message("Bekleyen hatırlatıcınız yok.", ephemeral=True)
            return
        await interaction.response.send_message(embed=build_list(rows), view=ReminderView(rows), ephemeral=True)

    # --- Delivery ---

    @tasks.loop(seconds=CHECK_SECONDS)
    async def deliver_due(self):
        # Errors are caught here because an unhandled one would stop the loop for good.
        try:
            rows = self.bot.db.due_reminders(int(time.time()))
        except sqlite3.Error as e:
            log.error(f"Database error (reminders not read): {e}")
            return
        for row in rows:
            try:
                if row["id"] not in self.delivered:
                    await self._deliver(row)
                    self.delivered.add(row["id"])
                self.bot.db.mark_reminder_sent(row["id"])
                self.delivered.discard(row["id"])
            except Exception as e:
                if row["id"] not in self.failed:  # log once, not every few seconds
                    self.failed.add(row["id"])
                    log.error(f"Reminder {row['id']} failed, will retry: {e!r}")

    @deliver_due.before_loop
    async def _wait_until_ready(self):
        await self.bot.wait_until_ready()

    async def _deliver(self, row: sqlite3.Row):
        """Sends to the original channel, or by DM if the channel is not usable."""
        user = discord.Object(id=row["user_id"])
        text = f"<@{user.id}> Hatırlatmamı istemiştiniz: {row['text']}"
        if time.time() - row["due_at"] > LATE_AFTER_SECONDS:
            text += f"\n-# Gecikmeli iletildi. Asıl zamanı: <t:{row['due_at']}:f>"
        mentions = discord.AllowedMentions(everyone=False, roles=False, users=[user])

        try:
            channel = self.bot.get_channel(row["channel_id"]) or await self.bot.fetch_channel(row["channel_id"])
            await channel.send(text, allowed_mentions=mentions)
            return
        except (discord.NotFound, discord.Forbidden):
            pass  # channel deleted or no permission

        try:
            person = await self.bot.fetch_user(user.id)
            await person.send(text, allowed_mentions=mentions)
        except (discord.NotFound, discord.Forbidden) as e:
            log.error(f"Reminder {row['id']} could not be delivered, giving up: {e}")


async def setup(bot: commands.Bot):
    await bot.add_cog(Reminders(bot))
