"""Polls: /anket, using Discord's own poll feature (Discord counts the votes)."""

from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands

Option = app_commands.Range[str, 1, 55]  # Discord's limit for a poll answer


class Polls(commands.Cog):
    @app_commands.command(name="anket", description="Bu kanalda bir anket başlatır.")
    @app_commands.rename(
        question="soru", hours="süre", multiple="çoklu-seçim",
        **{f"option{i}": f"seçenek{i}" for i in range(1, 11)},
    )
    @app_commands.describe(
        question="Anketin sorusu",
        hours="Kaç saat açık kalsın? (varsayılan 24, en fazla 768)",
        multiple="Birden fazla seçenek işaretlenebilsin mi?",
    )
    async def poll(
        self,
        interaction: discord.Interaction,
        question: app_commands.Range[str, 1, 300],
        option1: Option,
        option2: Option,
        option3: Option | None = None,
        option4: Option | None = None,
        option5: Option | None = None,
        option6: Option | None = None,
        option7: Option | None = None,
        option8: Option | None = None,
        option9: Option | None = None,
        option10: Option | None = None,
        hours: app_commands.Range[int, 1, 768] = 24,
        multiple: bool = False,
    ):
        poll = discord.Poll(question=question, duration=timedelta(hours=hours), multiple=multiple)
        for option in (option1, option2, option3, option4, option5,
                       option6, option7, option8, option9, option10):
            if option:
                poll.add_answer(text=option)
        await interaction.response.send_message(poll=poll)


async def setup(bot: commands.Bot):
    await bot.add_cog(Polls())
