"""Personal notes for the owner and permitted users: /not-ekle, /notlarım, /not-sil, /izin-ver, /izin-al."""

import sqlite3

import discord
from discord import app_commands
from discord.ext import commands

from bot.permissions import is_owner, notes_allowed, owner_only

MAX_NOTES = 100    # per user
PAGE_SIZE = 5      # 5 notes x 500 characters fits in one embed


def build_page(rows: list[sqlite3.Row], page: int) -> discord.Embed:
    pages = (len(rows) - 1) // PAGE_SIZE + 1
    shown = rows[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]
    text = "\n\n".join(f"**#{r['id']}** · <t:{r['created_at']}:d>\n{r['content']}" for r in shown)
    embed = discord.Embed(title="Notlarınız", description=text)
    embed.set_footer(text=f"Sayfa {page + 1}/{pages} · Toplam {len(rows)} not")
    return embed


class NotePages(discord.ui.View):
    def __init__(self, rows: list[sqlite3.Row]):
        super().__init__(timeout=600)
        self.rows = rows
        self.page = 0
        self._update_buttons()

    def _update_buttons(self):
        self.previous.disabled = self.page == 0
        self.next.disabled = (self.page + 1) * PAGE_SIZE >= len(self.rows)

    async def _show(self, interaction: discord.Interaction, page: int):
        self.page = page
        self._update_buttons()
        await interaction.response.edit_message(embed=build_page(self.rows, page), view=self)

    @discord.ui.button(label="Önceki")
    async def previous(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._show(interaction, self.page - 1)

    @discord.ui.button(label="Sonraki")
    async def next(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._show(interaction, self.page + 1)


class Notes(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="not-ekle", description="Not defterinize bir not ekler.")
    @app_commands.rename(text="metin")
    @app_commands.describe(text="Notunuz (en fazla 500 karakter)")
    @notes_allowed()
    async def add_note(self, interaction: discord.Interaction, text: app_commands.Range[str, 1, 500]):
        if len(self.bot.db.list_notes(interaction.user.id)) >= MAX_NOTES:
            reply = f"En fazla {MAX_NOTES} notunuz olabilir. /not-sil ile yer açabilirsiniz."
        else:
            note_id = self.bot.db.add_note(interaction.user.id, text)
            reply = f"Kaydettim. Not numarası: #{note_id}"
        await interaction.response.send_message(reply, ephemeral=True)

    @app_commands.command(name="notlarım", description="Notlarınızı yalnızca size gösterir.")
    @notes_allowed()
    async def my_notes(self, interaction: discord.Interaction):
        rows = self.bot.db.list_notes(interaction.user.id)
        if not rows:
            await interaction.response.send_message("Not defteriniz boş.", ephemeral=True)
        elif len(rows) <= PAGE_SIZE:
            await interaction.response.send_message(embed=build_page(rows, 0), ephemeral=True)
        else:
            await interaction.response.send_message(embed=build_page(rows, 0), view=NotePages(rows), ephemeral=True)

    @app_commands.command(name="not-sil", description="Seçtiğiniz notu siler.")
    @app_commands.rename(note="not")
    @app_commands.describe(note="Listeden seçin ya da not numarasını yazın")
    @notes_allowed()
    async def delete_note(self, interaction: discord.Interaction, note: str):
        number = note.strip().lstrip("#")
        valid = number.isascii() and number.isdigit() and len(number) < 19
        if valid and self.bot.db.delete_note(int(number), interaction.user.id):
            reply = f"#{number} numaralı not silindi."
        else:
            reply = "Böyle bir notunuz yok. Listeden seçebilir ya da /notlarım ile numarasına bakabilirsiniz."
        await interaction.response.send_message(reply, ephemeral=True)

    @delete_note.autocomplete("note")
    async def _note_choices(self, interaction: discord.Interaction, current: str):
        choices = []
        for row in self.bot.db.list_notes(interaction.user.id):
            label = f"#{row['id']} {' '.join(row['content'].split())}"
            if current.lower() in label.lower():
                choices.append(app_commands.Choice(name=label[:100], value=str(row["id"])))
        return choices[:25]

    @app_commands.command(name="izin-ver", description="Birine not defteri izni verir.")
    @app_commands.rename(user="kişi")
    @owner_only()
    async def grant(self, interaction: discord.Interaction, user: discord.User):
        if is_owner(user):
            reply = "Sizin izne ihtiyacınız yok. Defter zaten sizin."
        elif user.bot:
            reply = "Botların not tutmasına gerek yok. Ben yetiyorum."
        elif self.bot.db.grant_notes(user.id):
            reply = f"{user.mention} artık not defterini kullanabilir."
        else:
            reply = f"{user.mention} zaten izinli."
        await interaction.response.send_message(reply, ephemeral=True)

    @app_commands.command(name="izin-al", description="Birinin not defteri iznini kaldırır.")
    @app_commands.rename(user="kişi")
    @owner_only()
    async def revoke(self, interaction: discord.Interaction, user: discord.User):
        if self.bot.db.revoke_notes(user.id):
            reply = f"{user.mention} için not defteri izni kaldırıldı. Notları silinmedi."
        else:
            reply = f"{user.mention} zaten izinli değildi."
        await interaction.response.send_message(reply, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Notes(bot))
