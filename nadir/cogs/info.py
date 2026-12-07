# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Comandos informativos: /help, /info, /server, /user, /avatar, /ping."""
from __future__ import annotations

import datetime as dt
import platform

import discord
from discord import app_commands
from discord.ext import commands

from .. import brand

# Orden y nombre visible de cada módulo en /help
MODULES: list[tuple[str, str, str]] = [
    ("Info", "General", "Información del servidor, miembros y el bot"),
    ("AI", "Inteligencia", "Habla con Nadir"),
    ("Economy", "Economía", "Monedas, trabajo y tienda"),
    ("Social", "Social", "Perfiles, reputación y cumpleaños"),
    ("Levels", "Niveles", "Experiencia por actividad"),
    ("Utility", "Utilidad", "Encuestas, recordatorios y herramientas"),
    ("Tools", "Herramientas", "Cálculo, tiempo, QR y más"),
    ("Fun", "Diversión", "Azar y herramientas de programador"),
    ("Suggestions", "Sugerencias", "Propuestas con votación"),
    ("Tickets", "Tickets", "Soporte privado con el staff"),
    ("Giveaways", "Sorteos", "Sorteos con botón"),
    ("Roles", "Roles", "Autoroles por botón o reacción"),
    ("Embeds", "Anuncios", "Embeds y mensajes del bot"),
    ("Moderation", "Moderación", "Herramientas del staff"),
    ("Config", "Ajustes", "Configuración del servidor"),
    ("Welcome", "Bienvenida", "Entradas y salidas"),
    ("System", "Sistema", "Estado y estadísticas"),
    ("Owner", "Dueño", "Mantenimiento del bot"),
]


def _ts(when: dt.datetime | None, style: str = "R") -> str:
    return discord.utils.format_dt(when, style) if when else "—"


def _uptime(since: dt.datetime) -> str:
    delta = dt.datetime.now(dt.timezone.utc) - since
    days, rem = divmod(int(delta.total_seconds()), 86400)
    hours, rem = divmod(rem, 3600)
    return f"{days}d {hours}h {rem // 60}m"


def _module_commands(bot: commands.Bot, cog_name: str) -> list[tuple[str, str]]:
    cog = bot.get_cog(cog_name)
    if not cog:
        return []
    out: list[tuple[str, str]] = []
    for cmd in cog.walk_app_commands():
        if isinstance(cmd, app_commands.Command):
            out.append((f"/{cmd.qualified_name}", cmd.description))
    for menu in getattr(cog, "context_menus", []):
        out.append((f"{menu.name}", "menú contextual (clic derecho)"))
    return out


class HelpSelect(discord.ui.Select):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        options = [
            discord.SelectOption(label=label, value=cog, description=desc[:100])
            for cog, label, desc in MODULES if _module_commands(bot, cog)
        ]
        super().__init__(placeholder="Elige un módulo", options=options[:25])

    async def callback(self, interaction: discord.Interaction):
        cog = self.values[0]
        label = next(lbl for c, lbl, _ in MODULES if c == cog)
        rows = _module_commands(self.bot, cog)
        body = "\n".join(f"`{name}`\n-# {desc}" for name, desc in rows)
        e = brand.embed(title=label, description=body[:4000], module="ayuda")
        await interaction.response.edit_message(embed=e, view=self.view)


class HelpView(discord.ui.View):
    def __init__(self, bot: commands.Bot, author_id: int):
        super().__init__(timeout=180)
        self.author_id = author_id
        self.add_item(HelpSelect(bot))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.author_id


class Info(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="help", description="Todos los comandos, por módulo")
    async def help(self, interaction: discord.Interaction):
        total = len([c for c in self.bot.tree.walk_commands() if isinstance(c, app_commands.Command)])
        lines = []
        for cog, label, desc in MODULES:
            n = len(_module_commands(self.bot, cog))
            if n:
                lines.append(f"**{label}**  {brand.DOT}  {n}\n-# {desc}")
        e = brand.embed(
            title=f"{brand.MARK}  {brand.NAME}",
            description=f"{total} comandos repartidos en {len(lines)} módulos. Elige uno en el menú.\n\n" + "\n".join(lines),
            module="ayuda",
        )
        if brand.icon_url():
            e.set_thumbnail(url=brand.icon_url())
        await interaction.response.send_message(embed=e, view=HelpView(self.bot, interaction.user.id), ephemeral=True)

    @app_commands.command(name="info", description="Sobre Nadir, el servidor y su creador")
    async def info(self, interaction: discord.Interaction):
        cfg = self.bot.config  # type: ignore[attr-defined]
        owner = self.bot.get_user(cfg.owner_id)
        e = brand.embed(
            title=f"{brand.MARK}  {brand.NAME}",
            description=(
                "El punto más bajo del cielo, justo bajo tus pies.\n"
                f"Nadir es el asistente de **{brand.SERVER}**: modera, organiza, recuerda y conversa."
            ),
            module="info",
        )
        e.add_field(name="Creador", value=(
            f"{owner.mention if owner else brand.AUTHOR}\n[{brand.AUTHOR}]({cfg.website_url})"
        ), inline=True)
        e.add_field(name="Servidor", value=(
            f"Comunidad y proyectos personales.\n[Ver la web]({cfg.website_url})"
        ), inline=True)
        e.add_field(name="Estado", value=brand.kv([
            ("en línea", _uptime(self.bot.started_at)),  # type: ignore[attr-defined]
            ("comandos", len(list(self.bot.tree.walk_commands()))),
            ("latencia", f"{round(self.bot.latency * 1000)} ms"),
        ]), inline=False)
        e.add_field(name="Código", value=(
            f"Código abierto bajo [{brand.LICENSE_NAME}]({brand.REPO_URL}/blob/main/LICENSE). "
            f"Nombre y logo © {brand.AUTHOR}."
        ), inline=False)
        if brand.icon_url():
            e.set_thumbnail(url=brand.icon_url())
        if brand.banner_url():
            e.set_image(url=brand.banner_url())
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="Web", url=cfg.website_url))
        view.add_item(discord.ui.Button(label="Código fuente", url=brand.REPO_URL))
        await interaction.response.send_message(embed=e, view=view)

    @app_commands.command(name="server", description="Estado actual del servidor")
    @app_commands.guild_only()
    async def server(self, interaction: discord.Interaction):
        g = interaction.guild
        assert g is not None
        humans = [m for m in g.members if not m.bot]
        total = g.member_count or len(g.members)

        e = brand.embed(title=g.name, description=g.description or None, module="servidor", timestamp=True)
        e.add_field(name="Miembros", value=brand.kv([("total", total), ("personas", len(humans)), ("bots", total - len(humans))]), inline=True)
        e.add_field(name="Estructura", value=brand.kv([
            ("texto", len(g.text_channels)), ("voz", len(g.voice_channels)), ("roles", len(g.roles) - 1),
        ]), inline=True)
        e.add_field(name="Mejoras", value=brand.kv([("boosts", g.premium_subscription_count), ("nivel", g.premium_tier)]), inline=True)

        if self.bot.intents.presences:  # type: ignore[attr-defined]
            active = sum(1 for m in humans if m.status != discord.Status.offline)
            e.add_field(name="Actividad", value=f"`{brand.bar(active, len(humans), 18)}`\n-# {active} conectados ahora", inline=False)

        e.add_field(name="Registro", value=f"Creado {_ts(g.created_at, 'D')} {brand.DOT} dueño {g.owner.mention if g.owner else '—'}", inline=False)
        if g.icon:
            e.set_thumbnail(url=g.icon.url)
        banner = (g.banner.url if g.banner else None) or brand.banner_url()
        if banner:
            e.set_image(url=banner)
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="user", description="Ficha de un miembro")
    @app_commands.describe(miembro="A quién consultar (por defecto tú)")
    @app_commands.guild_only()
    async def user(self, interaction: discord.Interaction, miembro: discord.Member | None = None):
        m = miembro or interaction.user
        assert isinstance(m, discord.Member)
        roles = [r.mention for r in reversed(m.roles) if not r.is_default()]
        roles_txt = " ".join(roles[:15]) + (f"  +{len(roles) - 15}" if len(roles) > 15 else "")
        e = brand.embed(title=m.display_name, description=f"{m.mention} {brand.DOT} `{m.id}`", module="usuario",
                        color=m.color.value or brand.ACCENT)
        e.add_field(name="Cuenta creada", value=_ts(m.created_at), inline=True)
        e.add_field(name="Se unió", value=_ts(m.joined_at), inline=True)
        if m.premium_since:
            e.add_field(name="Booster desde", value=_ts(m.premium_since), inline=True)
        e.add_field(name=f"Roles · {len(roles)}", value=roles_txt or "—", inline=False)
        e.set_thumbnail(url=m.display_avatar.url)
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="avatar", description="Avatar de alguien en tamaño completo")
    async def avatar(self, interaction: discord.Interaction, usuario: discord.User | None = None):
        u = usuario or interaction.user
        e = brand.embed(title=u.display_name, module="avatar")
        e.set_image(url=u.display_avatar.with_size(1024).url)
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="Abrir original", url=u.display_avatar.url))
        await interaction.response.send_message(embed=e, view=view)

    @app_commands.command(name="banner", description="Banner de perfil de alguien")
    async def banner(self, interaction: discord.Interaction, usuario: discord.User | None = None):
        u = await self.bot.fetch_user((usuario or interaction.user).id)
        if not u.banner:
            await interaction.response.send_message(embed=brand.warn(f"{u.display_name} no tiene banner."), ephemeral=True)
            return
        e = brand.embed(title=u.display_name, module="banner")
        e.set_image(url=u.banner.with_size(1024).url)
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="servericon", description="Icono del servidor en grande")
    @app_commands.guild_only()
    async def servericon(self, interaction: discord.Interaction):
        g = interaction.guild
        if not g or not g.icon:
            await interaction.response.send_message(embed=brand.warn("Este servidor no tiene icono."), ephemeral=True)
            return
        e = brand.embed(title=g.name, module="icono")
        e.set_image(url=g.icon.with_size(1024).url)
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="membercount", description="Cuántos somos")
    @app_commands.guild_only()
    async def membercount(self, interaction: discord.Interaction):
        g = interaction.guild
        assert g is not None
        humans = sum(1 for m in g.members if not m.bot)
        e = brand.embed(description=f"# {g.member_count}\n-# {humans} personas {brand.DOT} {(g.member_count or 0) - humans} bots", module="miembros")
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="ping", description="Latencia y estado del bot")
    async def ping(self, interaction: discord.Interaction):
        e = brand.embed(description=brand.kv([
            ("latencia", f"{round(self.bot.latency * 1000)} ms"),
            ("en línea", _uptime(self.bot.started_at)),  # type: ignore[attr-defined]
            ("servidores", len(self.bot.guilds)),
            ("python", platform.python_version()),
            ("discord.py", discord.__version__),
        ]), module="ping")
        await interaction.response.send_message(embed=e, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Info(bot))
