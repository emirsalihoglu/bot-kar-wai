"""Automatic greetings: the owner (once a day) and new members."""

import logging
import random
from datetime import datetime, timedelta

import discord
from discord.ext import commands

from bot.permissions import is_owner

log = logging.getLogger(__name__)

DAY_STARTS_AT = 5  # a message at 02:00 still belongs to the previous day

MORNING = [
    "Günaydın, Patron. Sistemler çalışıyor; kahvenin durumu sizde.",
    "Günaydın, Patron. Gece sakin geçti. En azından benim tarafımda.",
    "Günaydın, Patron. Gün sizi bekliyordu, ben de öyle.",
]
AFTERNOON = [
    "İyi günler, Patron. Yokluğunuzda hiçbir şeyi yakmadım.",
    "İyi günler, Patron. Emrinizdeyim.",
    "İyi günler, Patron. Günün ilk yarısını sizin adınıza sessizce izledim.",
]
EVENING = [
    "İyi akşamlar, Patron. Geç geldiniz ama kayıtlara geçirmedim.",
    "İyi akşamlar, Patron. Her şey yerli yerinde.",
    "İyi akşamlar, Patron. Mesaiye siz geldiniz, demek ki başlıyoruz.",
]


def current_day(now: datetime) -> str:
    return (now - timedelta(hours=DAY_STARTS_AT)).date().isoformat()


def pick_greeting(hour: int) -> str:
    if DAY_STARTS_AT <= hour < 12:
        return random.choice(MORNING)
    if 12 <= hour < 18:
        return random.choice(AFTERNOON)
    return random.choice(EVENING)


class Welcome(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def _welcome_channel(self, guild: discord.Guild) -> discord.TextChannel | None:
        channel_id = self.bot.db.get_channel_setting(guild.id, "welcome")
        return guild.get_channel(channel_id) if channel_id else None

    async def _greet_owner(self, channel: discord.abc.Messageable, prefix: str = ""):
        now = datetime.now()
        day = current_day(now)
        # Claim the day first, so two events at the same moment cannot greet twice.
        if not self.bot.db.claim_greeting(day):
            return
        try:
            await channel.send(prefix + pick_greeting(now.hour))
        except discord.HTTPException as e:
            self.bot.db.release_greeting(day)
            log.error(f"Owner greeting failed: {e}")

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.guild is not None and is_owner(message.author):
            await self._greet_owner(message.channel)

    @commands.Cog.listener()
    async def on_voice_state_update(
        self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ):
        joined = before.channel is None and after.channel is not None
        if not joined or not is_owner(member):
            return
        channel = self._welcome_channel(member.guild)
        if channel:  # without a channel, the first message of the day is greeted instead
            await self._greet_owner(channel, prefix=f"{member.mention} ")

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.bot or is_owner(member):
            return
        channel = self._welcome_channel(member.guild)
        if channel is None:
            return
        try:
            await channel.send(
                f"Hoş geldiniz, {member.mention}. Ben Bot Kar-Wai, Saiou'nun asistanıyım. "
                "Bir sorunuz olursa beni etiketlemeniz yeterli. Komutlarım için /yardım yazabilirsiniz."
            )
        except discord.HTTPException as e:
            log.error(f"Member welcome failed: {e}")


async def setup(bot: commands.Bot):
    await bot.add_cog(Welcome(bot))
