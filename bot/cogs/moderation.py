"""Owner-only moderation: /temizle, /sustur, /susturma-kaldır, /at."""

from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands

from bot.permissions import is_owner, owner_only
from bot.timeparse import TimeParseError, parse_duration
from bot.views import ConfirmView

BULK_DELETE_AGE = timedelta(days=14) - timedelta(minutes=10)  # Discord's limit, with a safety margin
SEARCH_LIMIT = 500                                            # messages searched when a person is given
MAX_TIMEOUT = timedelta(days=28)
Reason = app_commands.Range[str, 1, 400]


def target_problem(guild: discord.Guild, member: discord.Member, permission: str) -> str | None:
    """Why the bot cannot act on this member, or None if it can."""
    if is_owner(member):
        return "Sizi mi, Patron? Bu emri duymamış olayım."
    if member.id == guild.me.id:
        return "Kendime bunu yapamam. İşime yarıyorum."
    if member.id == guild.owner_id:
        return "Sunucu sahibine dokunamam. Discord izin vermiyor."
    if not getattr(guild.me.guild_permissions, permission):
        name = {"moderate_members": "Üyelere Zaman Aşımı Uygula", "kick_members": "Üyeleri At"}[permission]
        return f"Bunun için **{name}** iznim yok. Sunucu ayarlarından rolüme eklemeniz gerekiyor."
    if member.top_role >= guild.me.top_role:
        return (
            f"{member.mention} benimle aynı ya da daha yüksek bir rolde. "
            "Sunucu ayarlarında rolümü onun rolünün üstüne taşımanız gerekiyor."
        )
    if permission == "moderate_members" and member.guild_permissions.administrator:
        return "Yöneticiler susturulamıyor. Discord izin vermiyor."
    return None


async def send_dm(member: discord.Member, text: str) -> discord.Message | None:
    """Returns the sent message, or None if the member's DMs are closed."""
    try:
        return await member.send(text)
    except discord.HTTPException:
        return None


def with_reason(text: str, reason: str | None) -> str:
    return f"{text}\nSebep: {reason}" if reason else text


def dm_status(sent: bool) -> str:
    return "Kendisine DM'den bilgi verdim." if sent else "DM gönderemedim; mesajları kapalı olabilir."


class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # --- /temizle ---

    @app_commands.command(name="temizle", description="Bu kanaldaki son mesajları siler (önce onay ister).")
    @app_commands.rename(count="sayı", user="kişi")
    @app_commands.describe(count="Kaç mesaj silinsin? (1-100)", user="Yalnızca bu kişinin mesajları")
    @app_commands.guild_only()
    @owner_only()
    async def clear(
        self,
        interaction: discord.Interaction,
        count: app_commands.Range[int, 1, 100],
        user: discord.User | None = None,
    ):
        channel = interaction.channel
        perms = channel.permissions_for(interaction.guild.me)
        if not (perms.view_channel and perms.manage_messages and perms.read_message_history):
            await interaction.response.send_message(
                "Bu kanalda **Mesajları Yönet** ve **Mesaj Geçmişini Oku** izinlerine ihtiyacım var.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        # Messages are picked before asking, so exactly the confirmed ones are deleted.
        messages = []
        oldest = discord.utils.utcnow() - BULK_DELETE_AGE
        async for message in channel.history(limit=SEARCH_LIMIT, after=oldest, oldest_first=False):
            if message.pinned or (user and message.author.id != user.id):
                continue
            messages.append(message)
            if len(messages) == count:
                break
        if not messages:
            await interaction.followup.send(
                "Silinecek mesaj bulamadım. Sabitlenmiş ve 14 günden eski mesajlara dokunmuyorum.",
                ephemeral=True,
            )
            return

        async def action() -> str:
            await channel.delete_messages(messages, reason="/temizle")
            return f"{len(messages)} mesaj silindi. Hiç yazılmamış gibi."

        whose = f"{user.mention} tarafından yazılan " if user else ""
        await interaction.followup.send(
            f"Bu kanaldaki {whose}son **{len(messages)}** mesajı sileceğim. Geri alınamaz. Emin misiniz?",
            view=ConfirmView(interaction, "Sil", action),
            ephemeral=True,
        )

    # --- /sustur, /susturma-kaldır ---

    @app_commands.command(name="sustur", description="Birini belirli bir süre susturur.")
    @app_commands.rename(member="kişi", duration="süre", reason="sebep")
    @app_commands.describe(duration="Örn: 10dk, 2sa, 1 gün (en fazla 28 gün)", reason="Kişiye DM'den iletilir")
    @app_commands.guild_only()
    @owner_only()
    async def mute(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        duration: app_commands.Range[str, 1, 50],
        reason: Reason | None = None,
    ):
        problem = target_problem(interaction.guild, member, "moderate_members")
        if not problem:
            try:
                length = parse_duration(duration)
                if not timedelta(minutes=1) <= length <= MAX_TIMEOUT:
                    problem = "Süre 1 dakika ile 28 gün arasında olmalı."
            except TimeParseError as e:
                problem = str(e)
        if problem:
            await interaction.response.send_message(problem, ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        # A few seconds less than 28 days, in case this computer's clock is ahead of Discord's.
        until = discord.utils.utcnow() + min(length, MAX_TIMEOUT - timedelta(seconds=30))
        await member.timeout(until, reason=reason or "/sustur")
        end = f"<t:{int(until.timestamp())}:f>"
        dm = await send_dm(
            member, with_reason(f"**{interaction.guild.name}** sunucusunda susturuldunuz. Bitiş: {end}", reason)
        )
        await interaction.followup.send(
            f"{member.mention} susturuldu. Bitiş: {end}\n{dm_status(dm is not None)}", ephemeral=True
        )

    @app_commands.command(name="susturma-kaldır", description="Birinin susturmasını süresi dolmadan kaldırır.")
    @app_commands.rename(member="kişi")
    @app_commands.guild_only()
    @owner_only()
    async def unmute(self, interaction: discord.Interaction, member: discord.Member):
        if not member.is_timed_out():
            await interaction.response.send_message(f"{member.mention} zaten susturulmuş değil.", ephemeral=True)
            return
        problem = target_problem(interaction.guild, member, "moderate_members")
        if problem:
            await interaction.response.send_message(problem, ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        await member.timeout(None, reason="/susturma-kaldır")
        await interaction.followup.send(f"{member.mention} artık konuşabilir.", ephemeral=True)

    # --- /at ---

    @app_commands.command(name="at", description="Birini sunucudan atar (önce onay ister).")
    @app_commands.rename(member="kişi", reason="sebep")
    @app_commands.describe(reason="Kişiye DM'den iletilir")
    @app_commands.guild_only()
    @owner_only()
    async def kick(self, interaction: discord.Interaction, member: discord.Member, reason: Reason | None = None):
        guild = interaction.guild
        problem = target_problem(guild, member, "kick_members")
        if problem:
            await interaction.response.send_message(problem, ephemeral=True)
            return

        async def action() -> str:
            # The DM goes first: after the kick there may be no shared server left to send it from.
            dm = await send_dm(member, with_reason(f"**{guild.name}** sunucusundan çıkarıldınız.", reason))
            try:
                await member.kick(reason=reason or "/at")
            except discord.HTTPException:
                if dm:
                    await dm.delete()
                raise
            return f"**{member.display_name}** sunucudan atıldı. {dm_status(dm is not None)}"

        await interaction.response.send_message(
            with_reason(f"{member.mention} sunucudan atılacak. Emin misiniz?", reason),
            view=ConfirmView(interaction, "At", action),
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(Moderation(bot))
