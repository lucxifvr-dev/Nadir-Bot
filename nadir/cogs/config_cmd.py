# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""/config: ajustes del servidor sin tocar el .env."""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from .. import brand
from ..settings import Settings


def _ch(cid: int | None) -> str:
    return f"<#{cid}>" if cid else "—"


def _role(rid: int | None) -> str:
    return f"<@&{rid}>" if rid else "—"


class Config(commands.Cog):
    config = app_commands.Group(
        name="config",
        description="Ajustes del bot en este servidor",
        default_permissions=discord.Permissions(manage_guild=True),
        guild_only=True,
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.s: Settings = bot.settings  # type: ignore[attr-defined]

    async def _done(self, interaction: discord.Interaction, text: str):
        await interaction.response.send_message(embed=brand.ok(text, module="config"), ephemeral=True)

    @config.command(name="ver", description="Muestra la configuración actual")
    async def show(self, interaction: discord.Interaction):
        g = interaction.guild_id
        get = lambda k: self.s.get(g, k)  # noqa: E731
        am = get("automod")
        level_roles = get("level_roles")
        e = brand.embed(title="Configuración", module="config")
        e.add_field(name="Canales", value=(
            f"bienvenida {_ch(get('welcome_channel'))}\nlogs {_ch(get('log_channel'))}\n"
            f"ia {_ch(get('ai_channel'))}\nsugerencias {_ch(get('suggestion_channel'))}\ncumpleaños {_ch(get('birthday_channel'))}\nstarboard {_ch(get('starboard_channel'))} (≥{get('starboard_threshold')} ⭐)"
        ), inline=True)
        e.add_field(name="Roles", value=(
            f"autorol {_role(get('autorole'))}\nstaff tickets {_role(get('ticket_staff_role'))}\n"
            f"exento automod {_role(get('automod_exempt_role'))}"
        ), inline=True)
        e.add_field(name="Niveles", value=(
            f"{'activos' if get('levels_enabled') else 'desactivados'} · avisos en {_ch(get('level_channel')) if get('level_channel') else 'el mismo canal'}\n"
            + (" ".join(f"`{lvl}`→<@&{rid}>" for lvl, rid in sorted(level_roles.items(), key=lambda x: int(x[0]))) or "sin roles por nivel")
        ), inline=False)
        e.add_field(name="Automod", value=brand.kv([
            ("invitaciones", "on" if am.get("invites") else "off"),
            ("enlaces", "on" if am.get("links") else "off"),
            ("menciones máx.", am.get("mentions") or "off"),
            ("spam", "on" if am.get("spam") else "off"),
        ]), inline=False)
        e.add_field(name="Bienvenida", value=get("welcome_message")[:1000], inline=False)
        await interaction.response.send_message(embed=e, ephemeral=True)

    @config.command(name="bienvenida", description="Canal y texto de bienvenida")
    @app_commands.describe(canal="Canal de bienvenidas", mensaje="Usa {user}, {server} y {count}", desactivar="Quitar el canal")
    async def welcome(self, interaction: discord.Interaction, canal: discord.TextChannel | None = None,
                      mensaje: app_commands.Range[str, 1, 1500] | None = None, desactivar: bool = False):
        if desactivar:
            self.s.set(interaction.guild_id, "welcome_channel", 0)  # type: ignore[arg-type]
        elif canal:
            self.s.set(interaction.guild_id, "welcome_channel", canal.id)  # type: ignore[arg-type]
        if mensaje:
            self.s.set(interaction.guild_id, "welcome_message", mensaje.replace("\\n", "\n"))  # type: ignore[arg-type]
        await self._done(interaction, "Bienvenidas actualizadas. Pruébalo con `/testwelcome`.")

    @config.command(name="logs", description="Canal de registros")
    async def logs(self, interaction: discord.Interaction, canal: discord.TextChannel | None = None, desactivar: bool = False):
        self.s.set(interaction.guild_id, "log_channel", 0 if desactivar or not canal else canal.id)  # type: ignore[arg-type]
        await self._done(interaction, f"Logs: {_ch(None if desactivar or not canal else canal.id)}")

    @config.command(name="autorol", description="Rol que se da al entrar")
    async def autorole(self, interaction: discord.Interaction, rol: discord.Role | None = None, desactivar: bool = False):
        self.s.set(interaction.guild_id, "autorole", 0 if desactivar or not rol else rol.id)  # type: ignore[arg-type]
        await self._done(interaction, f"Autorol: {_role(None if desactivar or not rol else rol.id)}")

    @config.command(name="ia", description="Canal donde la IA responde a todo")
    async def ai(self, interaction: discord.Interaction, canal: discord.TextChannel | None = None, desactivar: bool = False):
        self.s.set(interaction.guild_id, "ai_channel", 0 if desactivar or not canal else canal.id)  # type: ignore[arg-type]
        await self._done(interaction, f"Canal de IA: {_ch(None if desactivar or not canal else canal.id)}")

    @config.command(name="niveles", description="Sistema de niveles")
    @app_commands.describe(activo="Activar o desactivar", canal="Dónde anunciar subidas (vacío = mismo canal)")
    async def levels(self, interaction: discord.Interaction, activo: bool | None = None, canal: discord.TextChannel | None = None):
        if activo is not None:
            self.s.set(interaction.guild_id, "levels_enabled", activo)  # type: ignore[arg-type]
        self.s.set(interaction.guild_id, "level_channel", canal.id if canal else None)  # type: ignore[arg-type]
        await self._done(interaction, "Niveles actualizados.")

    @config.command(name="nivelrol", description="Rol que se gana al llegar a un nivel")
    @app_commands.describe(nivel="Nivel (1-500)", rol="Rol a dar; vacío para quitar la recompensa")
    async def level_role(self, interaction: discord.Interaction, nivel: app_commands.Range[int, 1, 500], rol: discord.Role | None = None):
        roles = dict(self.s.get(interaction.guild_id, "level_roles"))
        if rol:
            roles[str(nivel)] = rol.id
        else:
            roles.pop(str(nivel), None)
        self.s.set(interaction.guild_id, "level_roles", roles)  # type: ignore[arg-type]
        await self._done(interaction, f"Nivel {nivel} → {_role(rol.id if rol else None)}")

    @config.command(name="starboard", description="Canal de mensajes destacados")
    @app_commands.describe(minimo="Estrellas necesarias")
    async def starboard(self, interaction: discord.Interaction, canal: discord.TextChannel | None = None,
                        minimo: app_commands.Range[int, 1, 50] | None = None, desactivar: bool = False):
        if desactivar:
            self.s.set(interaction.guild_id, "starboard_channel", None)  # type: ignore[arg-type]
        elif canal:
            self.s.set(interaction.guild_id, "starboard_channel", canal.id)  # type: ignore[arg-type]
        if minimo:
            self.s.set(interaction.guild_id, "starboard_threshold", minimo)  # type: ignore[arg-type]
        await self._done(interaction, "Starboard actualizado.")

    @config.command(name="tickets", description="Categoría y rol de staff para tickets")
    async def tickets(self, interaction: discord.Interaction, categoria: discord.CategoryChannel | None = None,
                      staff: discord.Role | None = None):
        if categoria:
            self.s.set(interaction.guild_id, "ticket_category", categoria.id)  # type: ignore[arg-type]
        if staff:
            self.s.set(interaction.guild_id, "ticket_staff_role", staff.id)  # type: ignore[arg-type]
        await self._done(interaction, "Tickets actualizados. Publica el panel con `/ticket panel`.")

    @config.command(name="automod", description="Filtros automáticos")
    @app_commands.describe(
        invitaciones="Borrar invitaciones a otros servidores",
        enlaces="Borrar cualquier enlace",
        menciones="Máximo de menciones por mensaje (0 = sin límite)",
        spam="Silenciar a quien envíe 6 mensajes en 5 segundos",
        exento="Rol al que no se le aplica (el staff con 'Gestionar mensajes' ya está exento)",
    )
    async def automod(self, interaction: discord.Interaction, invitaciones: bool | None = None, enlaces: bool | None = None,
                      menciones: app_commands.Range[int, 0, 50] | None = None, spam: bool | None = None,
                      exento: discord.Role | None = None):
        am = dict(self.s.get(interaction.guild_id, "automod"))
        for key, value in (("invites", invitaciones), ("links", enlaces), ("mentions", menciones), ("spam", spam)):
            if value is not None:
                am[key] = value
        self.s.set(interaction.guild_id, "automod", am)  # type: ignore[arg-type]
        if exento:
            self.s.set(interaction.guild_id, "automod_exempt_role", exento.id)  # type: ignore[arg-type]
        await self._done(interaction, "Automod actualizado. Revisa con `/config ver`.")

    @config.command(name="sugerencias", description="Canal donde se publican las sugerencias")
    async def suggestions(self, interaction: discord.Interaction, canal: discord.TextChannel | None = None, desactivar: bool = False):
        self.s.set(interaction.guild_id, "suggestion_channel", 0 if desactivar or not canal else canal.id)  # type: ignore[arg-type]
        await self._done(interaction, f"Sugerencias: {_ch(None if desactivar or not canal else canal.id)}")

    @config.command(name="cumpleanos", description="Canal donde se felicitan los cumpleaños")
    async def birthdays(self, interaction: discord.Interaction, canal: discord.TextChannel | None = None, desactivar: bool = False):
        self.s.set(interaction.guild_id, "birthday_channel", 0 if desactivar or not canal else canal.id)  # type: ignore[arg-type]
        await self._done(interaction, f"Cumpleaños: {_ch(None if desactivar or not canal else canal.id)}")

    @config.command(name="reportes", description="Canal que recibe los mensajes reportados (vacío = logs)")
    async def reports(self, interaction: discord.Interaction, canal: discord.TextChannel | None = None):
        self.s.set(interaction.guild_id, "report_channel", canal.id if canal else None)  # type: ignore[arg-type]
        await self._done(interaction, f"Reportes: {_ch(canal.id) if canal else 'canal de logs'}")

    @config.command(name="reset", description="Vuelve a la configuración por defecto")
    async def reset(self, interaction: discord.Interaction, confirmar: bool):
        if not confirmar:
            await interaction.response.send_message(embed=brand.warn("Marca `confirmar: True` para borrar la configuración.", module="config"), ephemeral=True)
            return
        self.s.reset(interaction.guild_id)  # type: ignore[arg-type]
        await self._done(interaction, "Configuración restablecida.")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Config(bot))
