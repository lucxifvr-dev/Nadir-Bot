# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Perfiles, reputación y cumpleaños."""
from __future__ import annotations

import datetime as dt
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .. import brand
from ..storage import JsonStore

MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
          "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DAYS_IN = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
REP_COOLDOWN = 86400


class Social(commands.Cog):
    birthday = app_commands.Group(name="birthday", description="Cumpleaños", guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.s = bot.settings  # type: ignore[attr-defined]
        self.store = JsonStore("social.json", {"profiles": {}, "announced": ""})
        self.profile_menu = app_commands.ContextMenu(name="Ver perfil", callback=self._profile_menu)
        self.context_menus = [self.profile_menu]

    async def cog_load(self) -> None:
        self.bot.tree.add_command(self.profile_menu)
        self.birthday_loop.start()

    async def cog_unload(self) -> None:
        self.bot.tree.remove_command(self.profile_menu.name, type=self.profile_menu.type)
        self.birthday_loop.cancel()

    def profile(self, uid: int) -> dict:
        return self.store.data["profiles"].setdefault(str(uid), {"bio": "", "rep": 0, "rep_at": 0, "bday": None})

    # ── perfil ──────────────────────────────────────────────────
    def build_profile(self, member: discord.Member | discord.User, guild_id: int | None) -> discord.Embed:
        p = self.profile(member.id)
        e = brand.embed(title=member.display_name, description=p["bio"] or "-# Sin biografía. Escribe una con /bio.",
                        module="perfil", color=getattr(member, "color", None) and member.color.value or brand.ACCENT)  # type: ignore[union-attr]
        e.set_thumbnail(url=member.display_avatar.url)

        rows: list[tuple[str, object]] = [("reputación", p["rep"])]
        levels = self.bot.get_cog("Levels")
        economy = self.bot.get_cog("Economy")
        if guild_id and levels:
            from .levels import level_from_xp
            lvl, cur, need = level_from_xp(levels.total(guild_id, member.id))  # type: ignore[attr-defined]
            rows.append(("nivel", f"{lvl}  ({cur}/{need})"))
        if guild_id and economy:
            from .economy import fmt
            rows.append(("monedas", fmt(economy.account(guild_id, member.id)["bal"])))  # type: ignore[attr-defined]
        if p["bday"]:
            d, m = p["bday"]
            rows.append(("cumpleaños", f"{d} de {MONTHS[m - 1]}"))
        e.add_field(name="Datos", value=brand.kv(rows), inline=False)
        return e

    @app_commands.command(name="profile", description="Perfil de un miembro")
    async def profile_cmd(self, interaction: discord.Interaction, miembro: discord.Member | None = None):
        await interaction.response.send_message(embed=self.build_profile(miembro or interaction.user, interaction.guild_id))

    async def _profile_menu(self, interaction: discord.Interaction, member: discord.Member):
        await interaction.response.send_message(embed=self.build_profile(member, interaction.guild_id), ephemeral=True)

    @app_commands.command(name="bio", description="Escribe tu biografía (vacío para borrarla)")
    async def bio(self, interaction: discord.Interaction, texto: app_commands.Range[str, 0, 300] = ""):
        self.profile(interaction.user.id)["bio"] = texto.strip()
        self.store.save()
        await interaction.response.send_message(embed=brand.ok("Biografía actualizada." if texto else "Biografía borrada."), ephemeral=True)

    @app_commands.command(name="rep", description="Da un punto de reputación (uno al día)")
    async def rep(self, interaction: discord.Interaction, miembro: discord.Member):
        if miembro.bot or miembro.id == interaction.user.id:
            await interaction.response.send_message(embed=brand.error("Elige a otra persona."), ephemeral=True)
            return
        giver = self.profile(interaction.user.id)
        if time.time() - giver["rep_at"] < REP_COOLDOWN:
            await interaction.response.send_message(embed=brand.warn(f"Podrás dar otra <t:{int(giver['rep_at'] + REP_COOLDOWN)}:R>."), ephemeral=True)
            return
        giver["rep_at"] = time.time()
        target = self.profile(miembro.id)
        target["rep"] += 1
        self.store.save()
        await interaction.response.send_message(embed=brand.embed(
            description=f"{interaction.user.mention} da un punto de reputación a {miembro.mention}.\n-# ahora tiene {target['rep']}", module="perfil"))

    # ── cumpleaños ──────────────────────────────────────────────
    @birthday.command(name="set", description="Guarda tu cumpleaños")
    @app_commands.choices(mes=[app_commands.Choice(name=m, value=i + 1) for i, m in enumerate(MONTHS)])
    async def bday_set(self, interaction: discord.Interaction, dia: app_commands.Range[int, 1, 31], mes: int):
        if dia > DAYS_IN[mes - 1]:
            await interaction.response.send_message(embed=brand.error("Esa fecha no existe."), ephemeral=True)
            return
        self.profile(interaction.user.id)["bday"] = [dia, mes]
        self.store.save()
        await interaction.response.send_message(embed=brand.ok(f"Apuntado: {dia} de {MONTHS[mes - 1]}."), ephemeral=True)

    @birthday.command(name="remove", description="Borra tu cumpleaños")
    async def bday_remove(self, interaction: discord.Interaction):
        self.profile(interaction.user.id)["bday"] = None
        self.store.save()
        await interaction.response.send_message(embed=brand.ok("Cumpleaños borrado."), ephemeral=True)

    @birthday.command(name="list", description="Próximos cumpleaños del servidor")
    async def bday_list(self, interaction: discord.Interaction):
        guild = interaction.guild
        assert guild is not None
        today = dt.date.today()

        def days_until(d: int, m: int) -> int:
            for year in (today.year, today.year + 1, today.year + 4):
                try:
                    date = dt.date(year, m, d)
                except ValueError:
                    continue
                if date >= today:
                    return (date - today).days
            return 999

        rows = []
        for uid, p in self.store.data["profiles"].items():
            if p.get("bday") and guild.get_member(int(uid)):
                d, m = p["bday"]
                rows.append((days_until(d, m), uid, d, m))
        rows.sort()
        if not rows:
            await interaction.response.send_message(embed=brand.warn("Nadie ha guardado su cumpleaños. Usa `/birthday set`."), ephemeral=True)
            return
        lines = [f"<@{uid}>  {brand.DOT}  {d} de {MONTHS[m - 1]}" + ("  **hoy**" if n == 0 else f"  -# en {n} días")
                 for n, uid, d, m in rows[:15]]
        await interaction.response.send_message(embed=brand.embed(title="Cumpleaños", description="\n".join(lines), module="perfil"))

    @tasks.loop(minutes=30)
    async def birthday_loop(self):
        today = dt.datetime.now(dt.timezone.utc).date()
        if self.store.data.get("announced") == today.isoformat():
            return
        self.store.data["announced"] = today.isoformat()
        self.store.save()
        people = [int(uid) for uid, p in self.store.data["profiles"].items()
                  if p.get("bday") and tuple(p["bday"]) == (today.day, today.month)]
        if not people:
            return
        for guild in self.bot.guilds:
            cid = self.s.get(guild.id, "birthday_channel")
            channel = guild.get_channel(cid) if cid else None
            members = [guild.get_member(u) for u in people]
            members = [m for m in members if m]
            if not isinstance(channel, discord.TextChannel) or not members:
                continue
            mentions = ", ".join(m.mention for m in members)
            e = brand.embed(title=f"{brand.MARK}  Feliz cumpleaños", description=f"Hoy celebramos a {mentions}.", module="cumpleaños")
            try:
                await channel.send(content=mentions, embed=e, allowed_mentions=discord.AllowedMentions(users=True))
            except discord.HTTPException:
                pass

    @birthday_loop.before_loop
    async def _ready(self):
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Social(bot))
