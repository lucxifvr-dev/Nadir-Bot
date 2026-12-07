# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sorteos con botón de participación. Sobreviven a reinicios."""
from __future__ import annotations

import datetime as dt
import random
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .. import brand
from ..storage import JsonStore
from .utility import parse_duration


def _when(ts: float, style: str = "R") -> str:
    return discord.utils.format_dt(dt.datetime.fromtimestamp(ts, dt.timezone.utc), style)


class JoinView(discord.ui.View):
    def __init__(self, cog: "Giveaways"):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Participar", style=discord.ButtonStyle.success, custom_id="giveaway:join")
    async def join(self, interaction: discord.Interaction, _button: discord.ui.Button):
        await self.cog.toggle_entry(interaction)


class Giveaways(commands.Cog):
    giveaway = app_commands.Group(name="giveaway", description="Sorteos",
                                  default_permissions=discord.Permissions(manage_guild=True), guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.store = JsonStore("giveaways.json", {})

    async def cog_load(self) -> None:
        self.bot.add_view(JoinView(self))
        self.checker.start()

    async def cog_unload(self) -> None:
        self.checker.cancel()

    def _embed(self, g: dict) -> discord.Embed:
        ended = g.get("ended")
        e = brand.embed(title=g["prize"], module="giveaway", color=brand.MUTED if ended else brand.ACCENT)
        if ended:
            winners = " ".join(f"<@{w}>" for w in g.get("winners_ids", [])) or "nadie participó"
            e.description = f"Sorteo terminado {_when(g['ends'])}\n\n**Ganador(es):** {winners}"
        else:
            e.description = (
                f"Pulsa **Participar** para entrar.\n\n"
                f"Termina {_when(g['ends'])} ({_when(g['ends'], 'f')})\n"
                f"Ganadores: **{g['winners']}** · Participantes: **{len(g['entrants'])}**"
            )
        e.add_field(name="Organiza", value=f"<@{g['host']}>", inline=True)
        return e

    async def toggle_entry(self, interaction: discord.Interaction):
        g = self.store.data.get(str(interaction.message.id)) if interaction.message else None
        if not g or g.get("ended"):
            await interaction.response.send_message(embed=brand.warn("Este sorteo ya terminó.", module="giveaway"), ephemeral=True)
            return
        uid = interaction.user.id
        if uid in g["entrants"]:
            g["entrants"].remove(uid)
            text = "Has salido del sorteo."
        else:
            g["entrants"].append(uid)
            text = "Estás dentro. Suerte."
        self.store.save()
        await interaction.response.edit_message(embed=self._embed(g))
        await interaction.followup.send(embed=brand.ok(text, module="giveaway"), ephemeral=True)

    async def finish(self, msg_id: str, reroll: bool = False) -> list[int]:
        g = self.store.data[msg_id]
        pool = list(g["entrants"])
        winners = random.sample(pool, min(g["winners"], len(pool))) if pool else []
        g["ended"] = True
        g["winners_ids"] = winners
        self.store.save()

        channel = self.bot.get_channel(g["channel"])
        if isinstance(channel, discord.TextChannel):
            try:
                msg = channel.get_partial_message(int(msg_id))
                await msg.edit(embed=self._embed(g), view=None)
                if winners:
                    mentions = " ".join(f"<@{w}>" for w in winners)
                    verb = "Nuevo sorteo de ganador" if reroll else "Enhorabuena"
                    await channel.send(f"{verb}: {mentions} — **{g['prize']}**", reference=msg,
                                       allowed_mentions=discord.AllowedMentions(users=True))
                else:
                    await channel.send(embed=brand.warn(f"Nadie participó en **{g['prize']}**.", module="giveaway"))
            except discord.HTTPException:
                pass
        return winners

    @tasks.loop(seconds=15)
    async def checker(self):
        now = time.time()
        for msg_id, g in list(self.store.data.items()):
            if not g.get("ended") and g["ends"] <= now:
                await self.finish(msg_id)
        # limpia sorteos terminados hace más de 30 días
        old = [k for k, g in self.store.data.items() if g.get("ended") and g["ends"] < now - 30 * 86400]
        for k in old:
            self.store.data.pop(k)
        if old:
            self.store.save()

    @checker.before_loop
    async def _ready(self):
        await self.bot.wait_until_ready()

    @giveaway.command(name="crear", description="Empieza un sorteo")
    @app_commands.describe(premio="Qué se sortea", duracion="10m, 2h, 3d…", ganadores="Cuántos ganan", canal="Dónde publicarlo")
    async def create(self, interaction: discord.Interaction, premio: app_commands.Range[str, 1, 200], duracion: str,
                     ganadores: app_commands.Range[int, 1, 20] = 1, canal: discord.TextChannel | None = None):
        seconds = parse_duration(duracion)
        if not seconds or seconds < 30 or seconds > 30 * 86400:
            await interaction.response.send_message(embed=brand.error("Duración entre 30s y 30d, p. ej. `2h` o `1d12h`.", module="giveaway"), ephemeral=True)
            return
        target = canal or interaction.channel
        g = {"prize": premio, "winners": ganadores, "ends": time.time() + seconds, "entrants": [],
             "host": interaction.user.id, "channel": target.id, "ended": False}  # type: ignore[union-attr]
        msg = await target.send(embed=self._embed(g), view=JoinView(self))  # type: ignore[union-attr]
        self.store.data[str(msg.id)] = g
        self.store.save()
        await interaction.response.send_message(embed=brand.ok(f"Sorteo publicado en {target.mention}.", module="giveaway"), ephemeral=True)  # type: ignore[union-attr]

    @giveaway.command(name="terminar", description="Termina un sorteo ahora")
    async def end(self, interaction: discord.Interaction, mensaje_id: str):
        g = self.store.data.get(mensaje_id.strip())
        if not g or g.get("ended"):
            await interaction.response.send_message(embed=brand.error("No hay un sorteo activo con ese ID.", module="giveaway"), ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        winners = await self.finish(mensaje_id.strip())
        await interaction.followup.send(embed=brand.ok(f"Sorteo terminado · {len(winners)} ganador(es).", module="giveaway"))

    @giveaway.command(name="reroll", description="Elige ganadores nuevos de un sorteo terminado")
    async def reroll(self, interaction: discord.Interaction, mensaje_id: str):
        g = self.store.data.get(mensaje_id.strip())
        if not g or not g.get("ended"):
            await interaction.response.send_message(embed=brand.error("Ese sorteo no existe o sigue activo.", module="giveaway"), ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        await self.finish(mensaje_id.strip(), reroll=True)
        await interaction.followup.send(embed=brand.ok("Ganadores elegidos de nuevo.", module="giveaway"))

    @giveaway.command(name="lista", description="Sorteos activos")
    async def list_(self, interaction: discord.Interaction):
        active = [(k, g) for k, g in self.store.data.items()
                  if not g.get("ended") and (ch := self.bot.get_channel(g["channel"])) and getattr(ch, "guild", None) == interaction.guild]
        if not active:
            await interaction.response.send_message(embed=brand.warn("No hay sorteos activos.", module="giveaway"), ephemeral=True)
            return
        lines = [f"`{k}` **{g['prize']}** · <#{g['channel']}> · termina {_when(g['ends'])}" for k, g in active]
        await interaction.response.send_message(embed=brand.embed("Sorteos activos", "\n".join(lines), module="giveaway"), ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Giveaways(bot))
