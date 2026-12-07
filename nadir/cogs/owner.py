# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Mantenimiento del bot, solo para su dueño."""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from .. import brand
from ..checks import owner_only


class Owner(commands.Cog):
    owner = app_commands.Group(name="owner", description="Mantenimiento del bot",
                               default_permissions=discord.Permissions(administrator=True))

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @owner.command(name="reload", description="Recarga un módulo sin reiniciar")
    @owner_only()
    async def reload(self, interaction: discord.Interaction, modulo: str):
        name = f"nadir.cogs.{modulo}"
        try:
            await self.bot.reload_extension(name)
        except commands.ExtensionError as exc:
            await interaction.response.send_message(embed=brand.error(f"`{modulo}`: {exc}"), ephemeral=True)
            return
        await interaction.response.send_message(embed=brand.ok(f"Módulo `{modulo}` recargado."), ephemeral=True)

    @reload.autocomplete("modulo")
    async def _modules(self, _interaction: discord.Interaction, current: str):
        names = [e.rsplit(".", 1)[-1] for e in self.bot.extensions]
        return [app_commands.Choice(name=n, value=n) for n in sorted(names) if current.lower() in n][:25]

    @owner.command(name="sync", description="Vuelve a registrar los comandos en Discord")
    @owner_only()
    async def sync(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        gid = self.bot.config.guild_id  # type: ignore[attr-defined]
        if gid:
            guild = discord.Object(id=gid)
            self.bot.tree.copy_global_to(guild=guild)
            synced = await self.bot.tree.sync(guild=guild)
        else:
            synced = await self.bot.tree.sync()
        await interaction.followup.send(embed=brand.ok(f"{len(synced)} comandos sincronizados."), ephemeral=True)

    @owner.command(name="servers", description="Servidores donde está el bot")
    @owner_only()
    async def servers(self, interaction: discord.Interaction):
        lines = [f"**{g.name}**  {brand.DOT}  {g.member_count} miembros  -# `{g.id}`"
                 for g in sorted(self.bot.guilds, key=lambda g: g.member_count or 0, reverse=True)[:25]]
        await interaction.response.send_message(embed=brand.embed(title="Servidores", description="\n".join(lines) or "—", module="dueño"), ephemeral=True)

    @owner.command(name="status", description="Fija un estado personalizado (vacío para volver a la rotación)")
    @owner_only()
    async def status(self, interaction: discord.Interaction, texto: app_commands.Range[str, 1, 128] | None = None):
        system = self.bot.get_cog("System")
        if texto:
            if system:
                system.rotate.cancel()  # type: ignore[attr-defined]
            await self.bot.change_presence(activity=discord.CustomActivity(name=texto))
            msg = f"Estado fijado: *{texto}*"
        else:
            if system and not system.rotate.is_running():  # type: ignore[attr-defined]
                system.rotate.start()  # type: ignore[attr-defined]
            msg = "Estado rotativo reactivado."
        await interaction.response.send_message(embed=brand.ok(msg), ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Owner(bot))
