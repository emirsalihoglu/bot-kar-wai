"""General commands: /yardım, /ping, /kimim, /patron-testi. (Mention replies moved to chat.py in Stage 2.)"""

import discord
from discord import app_commands
from discord.ext import commands

from bot.permissions import address, is_owner, owner_only


class General(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="yardım", description="Kullanabileceğiniz komutları gösterir.")
    async def help(self, interaction: discord.Interaction):
        # Built from the real command list, so new commands appear here by themselves.
        everyone, owner = [], []
        for command in sorted(self.bot.tree.get_commands(), key=lambda c: c.name):
            if await self._can_use(command, interaction):
                line = f"`/{command.name}` {command.description}"
                (owner if command.default_permissions else everyone).append(line)

        text = "Beni etiketleyerek soru sorabilir, sohbet edebilirsiniz.\n\n**Komutlar**\n" + "\n".join(everyone)
        if owner:
            text += "\n\n**Yalnızca size açık**\n" + "\n".join(owner)
        embed = discord.Embed(title="Bot Kar-Wai", description=text, color=discord.Color.blurple())
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @staticmethod
    async def _can_use(command: app_commands.Command, interaction: discord.Interaction) -> bool:
        try:
            for check in command.checks:
                if not await discord.utils.maybe_coroutine(check, interaction):
                    return False
        except app_commands.CheckFailure:
            return False
        return True

    @app_commands.command(name="ping", description="Botun çalıştığını ve gecikmesini gösterir.")
    async def ping(self, interaction: discord.Interaction):
        ms = round(self.bot.latency * 1000)
        if is_owner(interaction.user):
            text = f"Ayaktayım, Patron. Gecikme {ms} ms. Endişelenecek bir durum yok."
        else:
            text = f"Pong. Gecikme: {ms} ms."
        await interaction.response.send_message(text)

    @app_commands.command(name="kimim", description="Botun sizi nasıl tanıdığını gösterir.")
    async def whoami(self, interaction: discord.Interaction):
        if is_owner(interaction.user):
            text = "Siz Patron'sunuz. Bunu unutmam mümkün değil; kimliğiniz ayarlarıma yazılı."
        else:
            text = f"Siz {address(interaction.user)}'siniz. Size nasıl yardımcı olabilirim?"
        await interaction.response.send_message(text, ephemeral=True)

    @app_commands.command(name="patron-testi", description="Yalnızca Patron'un kullanabildiği deneme komutu.")
    @owner_only()
    async def owner_test(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            "Yetki doğrulandı, Patron. Sistem yalnızca sizi dinliyor.", ephemeral=True
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(General(bot))