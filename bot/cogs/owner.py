"""Owner commands: /kanal-ayarla, /kanal-kapat, /ayarlar, /duyuru, /çağır, /brifing."""

import logging
import random
from datetime import datetime, timedelta

import discord
from discord import app_commands
from discord.ext import commands

from bot import ai
from bot.config import GROQ_API_KEY, GROQ_MODEL
from bot.permissions import owner_only
from bot.personality import DAYS, build_system_prompt
from bot.views import ConfirmView

log = logging.getLogger(__name__)

CHANNEL_KINDS = {"welcome": "Karşılama", "log": "Mesaj kaydı"}
KIND_CHOICES = [app_commands.Choice(name=name, value=kind) for kind, name in CHANNEL_KINDS.items()]

# Used in /brifing when the AI is not available
SPARE_JOKES = [
    "Yapay zekâ şu an müsait değil. Doğal zekâ size kaldı.",
    "Espri servisi arızalı. Ciddiyetim ise kesintisiz çalışıyor.",
    "Bugünkü esprim limite takıldı. Siz gülmüş gibi yapın, ben de yapmış sayayım.",
]

# /çağır: the bot speaks as Saiou's envoy. {place} is "<voice channel> odasında" or "burada".
SUMMONS = [
    "{user}, beni Saiou gönderdi. Sizi {place} bekliyor.",
    "{user}, rahatsız ediyorum. Saiou sizi {place} bekliyor; bekletmemenizi öneririm.",
    "{user}, Saiou'nun selamı var. Kendisi {place}, sizi bekliyor.",
    "{user}, size bir davet getirdim. Saiou sizi {place} bekliyor.",
    "{user}, Saiou adına geldim. Müsaitseniz sizi {place} bekliyor. Müsait değilseniz de bekliyor.",
]


class AnnouncementModal(discord.ui.Modal, title="Duyuru"):
    heading = discord.ui.Label(
        text="Başlık", component=discord.ui.TextInput(default="Duyuru", max_length=200)
    )
    body = discord.ui.Label(
        text="Metin", component=discord.ui.TextInput(style=discord.TextStyle.paragraph, max_length=4000)
    )

    def __init__(self, channel: discord.TextChannel, everyone: bool):
        super().__init__()
        self.channel = channel
        self.everyone = everyone

    async def on_submit(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title=self.heading.component.value, description=self.body.component.value, color=discord.Color.blurple()
        )

        async def action() -> str:
            message = await self.channel.send(
                "@everyone" if self.everyone else None,
                embed=embed,
                allowed_mentions=discord.AllowedMentions(everyone=self.everyone),
            )
            return f"Duyuru yayında: {message.jump_url}"

        ping = " ve **herkes etiketlenecek**" if self.everyone else ""
        await interaction.response.send_message(
            f"Duyuru böyle görünecek. {self.channel.mention} kanalına gönderilecek{ping}. Onaylıyor musunuz?",
            embed=embed,
            view=ConfirmView(interaction, "Gönder", action),
            ephemeral=True,
        )


class Owner(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="kanal-ayarla", description="Karşılama ve mesaj kaydı kanallarını belirler.")
    @app_commands.rename(kind="tür", channel="kanal")
    @app_commands.describe(kind="Hangi özellik?", channel="Hangi kanala yazayım?")
    @app_commands.choices(kind=KIND_CHOICES)
    @app_commands.guild_only()
    @owner_only()
    async def set_channel(self, interaction: discord.Interaction, kind: str, channel: discord.TextChannel):
        label = CHANNEL_KINDS[kind]
        perms = channel.permissions_for(interaction.guild.me)
        if not (perms.view_channel and perms.send_messages and perms.embed_links):
            await interaction.response.send_message(
                f"{channel.mention} kanalına yazamıyorum. Kanal izinlerinden bana "
                "Kanalı Gör, Mesaj Gönder ve Bağlantı Yerleştir izinlerini vermeniz gerekiyor.",
                ephemeral=True,
            )
            return

        self.bot.db.set_channel_setting(interaction.guild_id, kind, channel.id)
        text = f"{label} kanalı artık {channel.mention}."
        if kind == "log" and channel.permissions_for(interaction.guild.default_role).view_channel:
            text += "\n**Dikkat:** Bu kanalı herkes görebiliyor. Silinen mesajları yalnızca siz görün istiyorsanız kanalı özel yapın."
        await interaction.response.send_message(text, ephemeral=True)

    @app_commands.command(name="kanal-kapat", description="Karşılamayı ya da mesaj kaydını kapatır.")
    @app_commands.rename(kind="tür")
    @app_commands.describe(kind="Hangi özellik kapansın?")
    @app_commands.choices(kind=KIND_CHOICES)
    @app_commands.guild_only()
    @owner_only()
    async def disable_channel(self, interaction: discord.Interaction, kind: str):
        self.bot.db.set_channel_setting(interaction.guild_id, kind, None)
        await interaction.response.send_message(f"{CHANNEL_KINDS[kind]} kapatıldı.", ephemeral=True)

    @app_commands.command(name="ayarlar", description="Botun bu sunucudaki ayarlarını gösterir.")
    @app_commands.guild_only()
    @owner_only()
    async def settings(self, interaction: discord.Interaction):
        db = self.bot.db
        embed = discord.Embed(title="Ayarlar", color=discord.Color.blurple())
        for kind, name in CHANNEL_KINDS.items():
            channel_id = db.get_channel_setting(interaction.guild_id, kind)
            if channel_id is None:
                value = "Kapalı"
            elif interaction.guild.get_channel(channel_id):
                value = f"<#{channel_id}>"
            else:
                value = "Kanal silinmiş"
            embed.add_field(name=f"{name} kanalı", value=value)

        users = db.list_note_users()
        value = ", ".join(f"<@{user_id}>" for user_id in users[:30]) or "Yalnızca siz"
        if len(users) > 30:
            value += f" ve {len(users) - 30} kişi daha"
        embed.add_field(name="Not defteri izni", value=value, inline=False)
        embed.add_field(name="Yapay zekâ", value=GROQ_MODEL if GROQ_API_KEY else "Groq anahtarı yok", inline=False)
        embed.set_footer(text="Değiştirmek için: /kanal-ayarla, /kanal-kapat, /izin-ver, /izin-al")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="duyuru", description="Bot adına duyuru yayınlar (önce önizleme gösterir).")
    @app_commands.rename(channel="kanal", everyone="herkesi-etiketle")
    @app_commands.describe(channel="Duyuru nereye gitsin?", everyone="@everyone eklensin mi? (varsayılan: hayır)")
    @app_commands.guild_only()
    @owner_only()
    async def announce(self, interaction: discord.Interaction, channel: discord.TextChannel, everyone: bool = False):
        perms = channel.permissions_for(interaction.guild.me)
        missing = [
            name
            for name, allowed in (
                ("Kanalı Gör", perms.view_channel),
                ("Mesaj Gönder", perms.send_messages),
                ("Bağlantı Yerleştir", perms.embed_links),
                ("@everyone'dan Bahset", perms.mention_everyone or not everyone),
            )
            if not allowed
        ]
        if missing:
            await interaction.response.send_message(
                f"{channel.mention} kanalında şu izinlerim eksik: {', '.join(missing)}", ephemeral=True
            )
            return
        await interaction.response.send_modal(AnnouncementModal(channel, everyone))

    @app_commands.command(name="çağır", description="Birini sizin adınıza çağırır.")
    @app_commands.rename(member="kişi", note="not", room="oda")
    @app_commands.describe(
        member="Kimi çağırayım?",
        note="İletmemi istediğiniz bir şey var mı?",
        room="Nerede bekliyorsunuz? (boşsa bulunduğunuz ses kanalı)",
    )
    @app_commands.guild_only()
    @owner_only()
    async def summon(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        note: app_commands.Range[str, 1, 500] | None = None,
        room: discord.VoiceChannel | None = None,
    ):
        channel = interaction.channel
        voice = interaction.user.voice
        room = room or (voice.channel if voice else None)

        problem = None
        if member.id == interaction.user.id:
            problem = "Sizi size çağıramam. Zaten buradasınız."
        elif member.bot:
            problem = "Botlar davete icabet etmiyor. Ben hariç."
        elif room and member.voice and member.voice.channel == room:
            problem = f"{member.mention} zaten {room.mention} odasında."
        elif not channel.permissions_for(member).view_channel:
            problem = f"{member.mention} bu kanalı göremiyor. Görebildiği bir kanaldan çağırmanız gerekiyor."
        elif not channel.permissions_for(interaction.guild.me).send_messages:
            problem = "Bu kanala yazma iznim yok."
        if problem:
            await interaction.response.send_message(problem, ephemeral=True)
            return

        place = f"{room.mention} odasında" if room else "burada"
        text = random.choice(SUMMONS).format(user=member.mention, place=place)
        if note:
            text += f"\nİletmemi istediği not: {note}"

        # A separate message, so that it reads as the envoy's own words and not as a command reply.
        await interaction.response.defer(ephemeral=True)
        await channel.send(text, allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=[member]))
        await interaction.followup.send(f"{member.mention} çağrıldı.", ephemeral=True)

    @app_commands.command(name="brifing", description="Bugünün hatırlatıcıları ve kuru bir espri.")
    @owner_only()
    async def briefing(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        now = datetime.now()
        midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        rows = self.bot.db.list_reminders(interaction.user.id)
        today = [r for r in rows if r["due_at"] < midnight]
        later = len(rows) - len(today)

        lines = []
        for row in today:
            text = " ".join(row["text"].split())
            lines.append(f"**{datetime.fromtimestamp(row['due_at']):%H:%M}** {text[:119] + '…' if len(text) > 120 else text}")
        embed = discord.Embed(
            title=f"Brifing: {now:%d.%m.%Y} {DAYS[now.weekday()]}",
            description="\n".join(lines) or "Bugün için bekleyen hatırlatıcınız yok.",
            color=discord.Color.blurple(),
        )
        if later:
            embed.add_field(name="Sonraki günler", value=f"{later} hatırlatıcı bekliyor.", inline=False)
        embed.add_field(name="Günün notu", value=await self._joke(len(today)), inline=False)
        await interaction.followup.send(embed=embed, ephemeral=True)

    async def _joke(self, reminder_count: int) -> str:
        """One dry joke. Reminder texts are not sent to the AI, only how many there are."""
        request = (
            "Günlük brifingimi tek cümlelik kuru, zeki bir espriyle kapat. "
            f"Bugün bekleyen hatırlatıcı sayım: {reminder_count}. Yalnızca o cümleyi yaz."
        )
        try:
            text = await ai.complete(
                [
                    {"role": "system", "content": build_system_prompt(owner=True, name="Patron")},
                    {"role": "user", "content": request},
                ]
            )
        except ai.AIError as e:
            log.error(f"Briefing joke failed: {e}")
            return random.choice(SPARE_JOKES)
        return text[:1000]


async def setup(bot: commands.Bot):
    await bot.add_cog(Owner(bot))
