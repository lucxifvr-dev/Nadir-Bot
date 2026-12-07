# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Manejo centralizado de errores de slash commands."""
from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from .. import brand
from ..checks import NotOwner

log = logging.getLogger("nadir.errors")


class Errors(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        bot.tree.on_error = self.on_app_command_error

    async def on_app_command_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        if isinstance(error, NotOwner):
            msg = "Este comando está reservado al dueño del bot."
        elif isinstance(error, app_commands.MissingPermissions):
            msg = "No tienes permisos para esto: " + ", ".join(f"`{p}`" for p in error.missing_permissions)
        elif isinstance(error, app_commands.BotMissingPermissions):
            msg = "Me faltan permisos: " + ", ".join(f"`{p}`" for p in error.missing_permissions)
        elif isinstance(error, app_commands.CommandOnCooldown):
            msg = f"Más despacio. Prueba de nuevo en `{error.retry_after:.0f}s`."
        elif isinstance(error, app_commands.NoPrivateMessage):
            msg = "Este comando solo funciona dentro de un servidor."
        elif isinstance(error, app_commands.CheckFailure):
            msg = "No cumples los requisitos para usar este comando."
        else:
            original = getattr(error, "original", error)
            if isinstance(original, discord.Forbidden):
                msg = "Discord me bloqueó la acción. Revisa que mi rol esté por encima de los roles que gestiono."
            else:
                log.exception("error en /%s", interaction.command and interaction.command.name, exc_info=original)
                msg = "Algo falló al ejecutar el comando. Quedó registrado en la consola."

        embed = brand.error(msg, module="errors")
        try:
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except discord.HTTPException:
            pass


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Errors(bot))
