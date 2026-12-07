# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Niveles por actividad: XP por mensaje, /rank, /leaderboard y roles por nivel."""
from __future__ import annotations

import random
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .. import brand
from ..storage import JsonStore

COOLDOWN = 60          # segundos entre mensajes que dan XP
XP_RANGE = (15, 25)


def xp_for_next(level: int) -> int:
    """XP necesaria para pasar de `level` a `level + 1`."""
    return 5 * level ** 2 + 50 * level + 100


def level_from_xp(total: int) -> tuple[int, int, int]:
    """Devuelve (nivel, xp dentro del nivel, xp necesaria para el siguiente)."""
    level = 0
    while total >= xp_for_next(level):
        total -= xp_for_next(level)
        level += 1
    return level, total, xp_for_next(level)


class Levels(commands.Cog):
    xp = app_commands.Group(name="xp", description="Gestión de experiencia",
                            default_permissions=discord.Permissions(manage_guild=True), guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.s = bot.settings  # type: ignore[attr-defined]
        self.store = JsonStore("levels.json", {})
        self.last: dict[tuple[int, int], float] = {}
        self.dirty = False

    async def cog_load(self) -> None:
        self.flush.start()

    async def cog_unload(self) -> None:
        self.flush.cancel()
        if self.dirty:
            self.store.save()

    @tasks.loop(seconds=30)
    async def flush(self):
        if self.dirty:
            self.store.save()
            self.dirty = False

    def _guild(self, guild_id: int) -> dict:
        return self.store.data.setdefault(str(guild_id), {})

    def total(self, guild_id: int, user_id: int) -> int:
        return self._guild(guild_id).get(str(user_id), 0)

    async def _sync_roles(self, member: discord.Member, level: int) -> None:
        rewards = self.s.get(member.guild.id, "level_roles")
        give = [member.guild.get_role(rid) for lvl, rid in rewards.items() if int(lvl) <= level]
        give = [r for r in give if r and r not in member.roles and r < member.guild.me.top_role]
        if give:
            try:
                await member.add_roles(*give, reason=f"Recompensa de nivel {level}")
            except discord.Forbidden:
                pass

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild or not isinstance(message.author, discord.Member):
            return
        if not self.s.get(message.guild.id, "levels_enabled"):
            return
        key = (message.guild.id, message.author.id)
        now = time.monotonic()
        if now - self.last.get(key, 0) < COOLDOWN:
            return
        self.last[key] = now

        before = self.total(*key)
        after = before + random.randint(*XP_RANGE)
        self._guild(message.guild.id)[str(message.author.id)] = after
        self.dirty = True

        old_level, new_level = level_from_xp(before)[0], level_from_xp(after)[0]
        if new_level > old_level:
            await self._sync_roles(message.author, new_level)
            cid = self.s.get(message.guild.id, "level_channel")
            channel = message.guild.get_channel(cid) if cid else message.channel
            if isinstance(channel, discord.abc.Messageable):
                e = brand.embed(description=f"{message.author.mention} alcanza el **nivel {new_level}**.",
                                module="levels")
                try:
                    await channel.send(embed=e)
                except discord.HTTPException:
                    pass

    def _rank_position(self, guild_id: int, user_id: int) -> int:
        ordered = sorted(self._guild(guild_id).items(), key=lambda kv: kv[1], reverse=True)
        return next((i for i, (uid, _) in enumerate(ordered, 1) if uid == str(user_id)), len(ordered) + 1)

    @app_commands.command(name="rank", description="Tu nivel y experiencia")
    @app_commands.guild_only()
    async def rank(self, interaction: discord.Interaction, miembro: discord.Member | None = None):
        m = miembro or interaction.user
        total = self.total(interaction.guild_id, m.id)  # type: ignore[arg-type]
        level, current, needed = level_from_xp(total)
        e = brand.embed(title=m.display_name, module="levels", color=getattr(m, "color", None) and m.color.value or brand.ACCENT)  # type: ignore[union-attr]
        e.description = (
            brand.kv([("nivel", level), ("puesto", f"#{self._rank_position(interaction.guild_id, m.id)}"),  # type: ignore[arg-type]
                      ("xp total", total), ("siguiente", f"{current}/{needed}")])
            + f"`{brand.bar(current, needed, 18)}`"
        )
        e.set_thumbnail(url=m.display_avatar.url)
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="leaderboard", description="Los miembros más activos")
    @app_commands.guild_only()
    async def leaderboard(self, interaction: discord.Interaction):
        ordered = sorted(self._guild(interaction.guild_id).items(), key=lambda kv: kv[1], reverse=True)[:10]  # type: ignore[arg-type]
        if not ordered:
            await interaction.response.send_message(embed=brand.warn("Aún nadie tiene experiencia.", module="levels"), ephemeral=True)
            return
        lines = []
        for i, (uid, total) in enumerate(ordered, 1):
            lvl = level_from_xp(total)[0]
            lines.append(f"`{i:>2}` <@{uid}> · nivel **{lvl}** · {total} xp")
        mine = self._rank_position(interaction.guild_id, interaction.user.id)  # type: ignore[arg-type]
        e = brand.embed(title="Leaderboard", description="\n".join(lines), module="levels")
        e.set_footer(text=f"{brand.NAME}  ·  tu puesto #{mine}")
        await interaction.response.send_message(embed=e)

    @xp.command(name="dar", description="Suma (o resta, con negativo) XP a un miembro")
    async def give(self, interaction: discord.Interaction, miembro: discord.Member, cantidad: app_commands.Range[int, -100000, 100000]):
        g = self._guild(interaction.guild_id)  # type: ignore[arg-type]
        g[str(miembro.id)] = max(0, g.get(str(miembro.id), 0) + cantidad)
        self.dirty = True
        level = level_from_xp(g[str(miembro.id)])[0]
        await self._sync_roles(miembro, level)
        await interaction.response.send_message(embed=brand.ok(f"{miembro.mention} ahora tiene {g[str(miembro.id)]} xp (nivel {level}).", module="levels"), ephemeral=True)

    @xp.command(name="reset", description="Pone a cero la XP de un miembro")
    async def reset(self, interaction: discord.Interaction, miembro: discord.Member):
        self._guild(interaction.guild_id).pop(str(miembro.id), None)  # type: ignore[arg-type]
        self.dirty = True
        await interaction.response.send_message(embed=brand.ok(f"XP de {miembro.mention} reiniciada.", module="levels"), ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Levels(bot))
