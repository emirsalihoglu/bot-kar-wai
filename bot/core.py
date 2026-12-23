"""The bot itself: connection, cog loading, command sync and shared error handling."""

import logging

import discord
from discord import app_commands
from discord.ext import commands

from bot.config import DB_PATH, EXTENSIONS
from bot.database import Database
from bot.permissions import NotesNotAllowed

log = logging.getLogger(__name__)


class KarWaiBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True          # member welcome (Stage 5)
        intents.message_content = True  # chat and message log (Stages 2 and 5)

        # Slash commands only; no prefix commands.
        super().__init__(command_prefix=commands.when_mentioned, intents=intents, help_command=None)
        self.db = Database(DB_PATH)
        log.info(f"Database ready: {DB_PATH.name}")

    async def setup_hook(self):
        # Load cogs
        for ext in EXTENSIONS:
            await self.load_extension(ext)
            log.info(f"Loaded cog: {ext}")

        self.tree.on_error = self.on_app_command_error

        async for guild in self.fetch_guilds():
            await self._sync_commands(guild)

    async def _sync_commands(self, guild: discord.Guild):
        """Per-server sync, because it shows up instantly."""
        self.tree.copy_global_to(guild=guild)
        try:
            synced = await self.tree.sync(guild=guild)
            log.info(f"Synced {len(synced)} commands to {guild.name}.")
        except discord.HTTPException as e:  # one server must not stop the others
            log.error(f"Command sync failed for {guild.name}: {e}")

    async def on_guild_join(self, guild: discord.Guild):
        log.info(f"Joined server: {guild.name} (ID: {guild.id})")
        await self._sync_commands(guild)

    async def close(self):
        await super().close()
        self.db.close()

    async def on_ready(self):
        log.info(f"Bot Kar-Wai is online: {self.user} (ID: {self.user.id})")

    async def on_message(self, message: discord.Message):
        # No prefix commands, so messages are not parsed as commands.
        # Message reactions live inside the cogs.
        return

    async def on_app_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        if isinstance(error, NotesNotAllowed):
            text = "Not defterini kullanmak için Saiou'nun izni gerekiyor."
        elif isinstance(error, app_commands.CheckFailure):
            text = "Bu komut yalnızca Saiou'ya açık. Başka bir konuda yardımcı olabilirim."
        elif isinstance(error, app_commands.TransformerError):
            text = "Girdiğiniz kişiyi ya da kanalı bu sunucuda bulamadım."
        else:
            name = interaction.command.name if interaction.command else "?"
            log.error(f"Command error ({name})", exc_info=error)
            text = "Bir şeyler ters gitti. Kaydını aldım."

        if interaction.response.is_done():
            await interaction.followup.send(text, ephemeral=True)
        else:
            await interaction.response.send_message(text, ephemeral=True)