"""Shared Discord buttons."""

import logging
from collections.abc import Awaitable, Callable

import discord

log = logging.getLogger(__name__)


class ConfirmView(discord.ui.View):
    """Confirm / cancel buttons. `action` runs only after confirming and returns the result text.

    `origin` is the interaction whose (ephemeral) reply carries the buttons.
    """

    def __init__(self, origin: discord.Interaction, label: str, action: Callable[[], Awaitable[str]]):
        super().__init__(timeout=120)
        self.origin = origin
        self.action = action
        self.confirm.label = label

    @discord.ui.button(style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stop()  # a second click must not run the action again
        await interaction.response.edit_message(content="Hallediyorum...", embed=None, view=None)
        try:
            text = await self.action()
        except discord.HTTPException as e:
            log.error(f"Confirmed action failed: {e}")
            text = "Discord işlemi reddetti. Ayrıntılar terminalde."
        await interaction.edit_original_response(content=text)

    @discord.ui.button(label="Vazgeç", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.stop()
        await interaction.response.edit_message(content="Vazgeçildi. Hiçbir şey yapmadım.", embed=None, view=None)

    async def on_timeout(self):
        try:
            await self.origin.edit_original_response(
                content="Süre doldu. Hiçbir şey yapmadım.", embed=None, view=None
            )
        except discord.HTTPException:
            pass  # the message was dismissed
