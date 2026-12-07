# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Estado rotativo y estadísticas de uso de comandos."""
from __future__ import annotations

import itertools

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .. import brand
from ..storage import JsonStore


class System(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.stats = JsonStore("stats.json", {"commands": {}, "total": 0})
        self.dirty = False
        self.statuses = itertools.cycle([
            lambda: (discord.ActivityType.watching, "Underworld/Sky · /help"),
            lambda: (discord.ActivityType.watching, f"{sum(g.member_count or 0 for g in self.bot.guilds)} conexiones"),
            lambda: (discord.ActivityType.listening, "/ask"),
            lambda: (discord.ActivityType.playing, "entre el cielo y el abismo"),
        ])

    async def cog_load(self) -> None:
        self.rotate.start()
        self.flush.start()

    async def cog_unload(self) -> None:
        self.rotate.cancel()
        self.flush.cancel()
        if self.dirty:
            self.stats.save()

    @tasks.loop(minutes=2)
    async def rotate(self):
        kind, name = next(self.statuses)()
        await self.bot.change_presence(activity=discord.Activity(type=kind, name=name))

    @rotate.before_loop
    async def _ready(self):
        await self.bot.wait_until_ready()

    @tasks.loop(seconds=60)
    async def flush(self):
        if self.dirty:
            self.stats.save()
            self.dirty = False

    @commands.Cog.listener()
    async def on_app_command_completion(self, _interaction: discord.Interaction, command: app_commands.Command):
        name = command.qualified_name
        self.stats.data["commands"][name] = self.stats.data["commands"].get(name, 0) + 1
        self.stats.data["total"] += 1
        self.dirty = True

    @app_commands.command(name="stats", description="Uso del bot y comandos más populares")
    async def stats_cmd(self, interaction: discord.Interaction):
        top = sorted(self.stats.data["commands"].items(), key=lambda kv: kv[1], reverse=True)[:10]
        total = self.stats.data["total"] or 1
        lines = [f"`/{name.ljust(18)}` {brand.bar(count, total, 10)} · {count}" for name, count in top]
        e = brand.embed(title="Estadísticas", module="stats")
        e.description = brand.kv([
            ("comandos usados", self.stats.data["total"]),
            ("servidores", len(self.bot.guilds)),
            ("usuarios", sum(g.member_count or 0 for g in self.bot.guilds)),
            ("comandos", len(list(self.bot.tree.walk_commands()))),
        ])
        e.add_field(name="Más usados", value="\n".join(lines) or "aún no hay datos", inline=False)
        await interaction.response.send_message(embed=e)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(System(bot))
