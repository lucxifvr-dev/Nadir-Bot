# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sugerencias con votación por botones y respuesta del staff."""
from __future__ import annotations

import re

import discord
from discord import app_commands
from discord.ext import commands

from .. import brand
from ..storage import JsonStore

STATUS = {
    "open": ("Abierta", brand.ACCENT),
    "approved": ("Aprobada", 0x9CC5A1),
    "denied": ("Rechazada", brand.ERROR),
}


class VoteButton(discord.ui.DynamicItem[discord.ui.Button], template=r"sugg:(?P<kind>up|down)"):
    def __init__(self, kind: str, count: int = 0):
        super().__init__(discord.ui.Button(
            label=str(count), emoji="▲" if kind == "up" else "▼",
            style=discord.ButtonStyle.secondary, custom_id=f"sugg:{kind}"))
        self.kind = kind

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match: re.Match[str]):
        return cls(match["kind"])

    async def callback(self, interaction: discord.Interaction):
        cog: Suggestions = interaction.client.get_cog("Suggestions")  # type: ignore[assignment]
        await cog.vote(interaction, self.kind)


class Suggestions(commands.Cog):
    suggestion = app_commands.Group(name="suggestion", description="Gestionar sugerencias",
                                    default_permissions=discord.Permissions(manage_guild=True), guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.s = bot.settings  # type: ignore[attr-defined]
        self.store = JsonStore("suggestions.json", {})

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(VoteButton)

    def _view(self, data: dict) -> discord.ui.View:
        view = discord.ui.View(timeout=None)
        view.add_item(VoteButton("up", len(data["up"])))
        view.add_item(VoteButton("down", len(data["down"])))
        return view

    def _embed(self, data: dict) -> discord.Embed:
        label, color = STATUS[data["status"]]
        e = brand.embed(title=f"Sugerencia #{data['n']}", description=data["text"], module="sugerencias", color=color)
        e.set_author(name=data["author_name"], icon_url=data.get("author_icon"))
        up, down = len(data["up"]), len(data["down"])
        e.add_field(name="Estado", value=label, inline=True)
        e.add_field(name="Apoyo", value=f"`{brand.bar(up, up + down, 10)}`", inline=True)
        if data.get("reply"):
            e.add_field(name="Respuesta del staff", value=data["reply"], inline=False)
        return e

    @app_commands.command(name="suggest", description="Propón una idea para el servidor")
    @app_commands.checks.cooldown(1, 120)
    @app_commands.guild_only()
    async def suggest(self, interaction: discord.Interaction, idea: app_commands.Range[str, 10, 1500]):
        cid = self.s.get(interaction.guild_id, "suggestion_channel")
        channel = interaction.guild.get_channel(cid) if cid else None  # type: ignore[union-attr]
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message(embed=brand.warn("Las sugerencias no están activadas. El staff puede hacerlo con `/config sugerencias`."), ephemeral=True)
            return
        n = sum(1 for d in self.store.data.values() if d["guild"] == interaction.guild_id) + 1
        data = {
            "n": n, "guild": interaction.guild_id, "channel": channel.id, "text": idea,
            "author": interaction.user.id, "author_name": interaction.user.display_name,
            "author_icon": interaction.user.display_avatar.url, "up": [], "down": [], "status": "open",
        }
        msg = await channel.send(embed=self._embed(data), view=self._view(data))
        self.store.data[str(msg.id)] = data
        self.store.save()
        try:
            await msg.create_thread(name=f"Sugerencia #{n}", auto_archive_duration=10080)
        except discord.HTTPException:
            pass
        await interaction.response.send_message(embed=brand.ok(f"Sugerencia publicada en {channel.mention}."), ephemeral=True)

    async def vote(self, interaction: discord.Interaction, kind: str):
        data = self.store.data.get(str(interaction.message.id)) if interaction.message else None
        if not data or data["status"] != "open":
            await interaction.response.send_message(embed=brand.warn("Esta sugerencia ya está cerrada."), ephemeral=True)
            return
        uid = interaction.user.id
        other = "down" if kind == "up" else "up"
        if uid in data[kind]:
            data[kind].remove(uid)
        else:
            data[kind].append(uid)
            if uid in data[other]:
                data[other].remove(uid)
        self.store.save()
        await interaction.response.edit_message(embed=self._embed(data), view=self._view(data))

    async def _resolve(self, interaction: discord.Interaction, mensaje_id: str, status: str, reply: str | None):
        data = self.store.data.get(mensaje_id.strip())
        if not data or data["guild"] != interaction.guild_id:
            await interaction.response.send_message(embed=brand.error("No encontré esa sugerencia."), ephemeral=True)
            return
        data["status"], data["reply"] = status, reply
        self.store.save()
        channel = self.bot.get_channel(data["channel"])
        if isinstance(channel, discord.TextChannel):
            try:
                await channel.get_partial_message(int(mensaje_id)).edit(embed=self._embed(data), view=None)
            except discord.HTTPException:
                pass
        await interaction.response.send_message(embed=brand.ok(f"Sugerencia #{data['n']} {STATUS[status][0].lower()}."), ephemeral=True)
        try:
            user = await self.bot.fetch_user(data["author"])
            await user.send(embed=self._embed(data))
        except discord.HTTPException:
            pass

    @suggestion.command(name="aprobar", description="Aprueba una sugerencia")
    async def approve(self, interaction: discord.Interaction, mensaje_id: str, respuesta: str | None = None):
        await self._resolve(interaction, mensaje_id, "approved", respuesta)

    @suggestion.command(name="rechazar", description="Rechaza una sugerencia")
    async def deny(self, interaction: discord.Interaction, mensaje_id: str, respuesta: str | None = None):
        await self._resolve(interaction, mensaje_id, "denied", respuesta)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Suggestions(bot))
