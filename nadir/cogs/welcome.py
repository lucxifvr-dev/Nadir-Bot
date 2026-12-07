# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bienvenidas, despedidas y autorol al entrar."""
from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from .. import brand

log = logging.getLogger("nadir.welcome")


class Welcome(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.s = bot.settings  # type: ignore[attr-defined]

    def _channel(self, guild: discord.Guild) -> discord.TextChannel | None:
        cid = self.s.get(guild.id, "welcome_channel")
        ch = guild.get_channel(cid) if cid else None
        return ch if isinstance(ch, discord.TextChannel) else None

    def build(self, member: discord.Member) -> discord.Embed:
        g = member.guild
        template: str = self.s.get(g.id, "welcome_message")
        try:
            text = template.format(user=member.mention, server=g.name, count=g.member_count, name=member.display_name)
        except (KeyError, IndexError, ValueError):
            text = template
        e = brand.embed(
            title=f"Bienvenido, {member.display_name}",
            description=f"{text}\n\n-# Miembro número {g.member_count}",
            module="welcome",
            timestamp=True,
        )
        e.set_thumbnail(url=member.display_avatar.url)
        if brand.banner_url():
            e.set_image(url=brand.banner_url())
        return e

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        role_id = self.s.get(member.guild.id, "autorole")
        if role_id and not member.bot:
            role = member.guild.get_role(role_id)
            if role:
                try:
                    await member.add_roles(role, reason="Autorol de entrada")
                except discord.Forbidden:
                    log.warning("no puedo dar el autorol %s", role)

        if channel := self._channel(member.guild):
            await channel.send(content=member.mention, embed=self.build(member),
                               allowed_mentions=discord.AllowedMentions(users=True))

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        if channel := self._channel(member.guild):
            e = brand.embed(description=f"**{member.display_name}** ha dejado el servidor.",
                            module="welcome", color=brand.MUTED)
            await channel.send(embed=e)

    @app_commands.command(name="testwelcome", description="Previsualiza el mensaje de bienvenida")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def testwelcome(self, interaction: discord.Interaction):
        await interaction.response.send_message(embed=self.build(interaction.user), ephemeral=True)  # type: ignore[arg-type]


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Welcome(bot))
