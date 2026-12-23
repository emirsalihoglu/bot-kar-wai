"""Owner recognition, forms of address and permission checks."""

import discord
from discord import app_commands

from bot.config import OWNER_ID


def is_owner(user: discord.abc.User) -> bool:
    """Is this user Saiou?"""
    return user.id == OWNER_ID


def address(user: discord.abc.User) -> str:
    """Returns 'Patron' for the owner, the server display name for everyone else."""
    return "Patron" if is_owner(user) else user.display_name


def owner_only():
    """Restricts a slash command to the owner. Usage: put @owner_only() above the command.

    Discord also hides the command from members without "Manage Server". That is only
    cosmetic (it keeps their list tidy); the real protection is the check below.
    """

    async def predicate(interaction: discord.Interaction) -> bool:
        return is_owner(interaction.user)

    def decorator(command):
        return app_commands.default_permissions(manage_guild=True)(app_commands.check(predicate)(command))

    return decorator

class NotesNotAllowed(app_commands.CheckFailure):
    """The user has no permission for the notebook."""


def notes_allowed():
    """Restricts a slash command to the owner and users added with /izin-ver."""

    async def predicate(interaction: discord.Interaction) -> bool:
        if is_owner(interaction.user) or interaction.client.db.can_use_notes(interaction.user.id):
            return True
        raise NotesNotAllowed()

    return app_commands.check(predicate)
