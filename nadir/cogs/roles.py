# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Autoroles: botones persistentes y roles por reacción."""
from __future__ import annotations

import logging
import re

import discord
from discord import app_commands
from discord.ext import commands

from .. import brand
from ..checks import owner_only
from ..storage import JsonStore

log = logging.getLogger("nadir.roles")

STYLES = {
    "gris": discord.ButtonStyle.secondary,
    "azul": discord.ButtonStyle.primary,
    "verde": discord.ButtonStyle.success,
    "rojo": discord.ButtonStyle.danger,
}
STYLE_CHOICES = [app_commands.Choice(name=k, value=k) for k in STYLES]


class RoleButton(discord.ui.DynamicItem[discord.ui.Button], template=r"role[_:](?P<id>\d+)"):
    """Botón que alterna un rol. Sobrevive a reinicios: el ID del rol va en el custom_id.

    Acepta tanto el formato nuevo (`role:123`) como el de la versión anterior (`role_123`),
    así los mensajes que ya existen en el servidor siguen funcionando.
    """

    def __init__(self, role_id: int, label: str | None = None,
                 style: discord.ButtonStyle = discord.ButtonStyle.secondary,
                 emoji: str | None = None):
        super().__init__(discord.ui.Button(label=label, style=style, emoji=emoji, custom_id=f"role:{role_id}"))
        self.role_id = role_id

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match: re.Match[str]):
        return cls(int(match["id"]))

    async def callback(self, interaction: discord.Interaction):
        member = interaction.user
        role = interaction.guild.get_role(self.role_id) if interaction.guild else None
        if not role or not isinstance(member, discord.Member):
            await interaction.response.send_message(embed=brand.error("Ese rol ya no existe.", module="roles"), ephemeral=True)
            return
        try:
            if role in member.roles:
                await member.remove_roles(role, reason="Autorol (botón)")
                text = f"Acceso revocado: {role.mention}"
            else:
                await member.add_roles(role, reason="Autorol (botón)")
                text = f"Acceso concedido: {role.mention}"
        except discord.Forbidden:
            await interaction.response.send_message(
                embed=brand.error("No puedo gestionar ese rol. Avisa al staff.", module="roles"), ephemeral=True)
            return
        await interaction.response.send_message(embed=brand.ok(text, module="roles"), ephemeral=True)


def _migrate(data: dict) -> dict:
    """Convierte el formato antiguo {msg: {emoji: rol}} al nuevo con opciones."""
    out = {}
    for msg_id, value in data.items():
        if isinstance(value, dict) and "roles" in value:
            out[msg_id] = value
        else:
            out[msg_id] = {"exclusive": True, "roles": value}
    return out


class Roles(commands.Cog):
    rr = app_commands.Group(
        name="reactionroles",
        description="Roles por reacción",
        default_permissions=discord.Permissions(manage_roles=True),
        guild_only=True,
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.store = JsonStore("reaction_roles.json", {})
        self.store.data = _migrate(self.store.data)
        self.store.save()

    async def cog_load(self) -> None:
        self.bot.add_dynamic_items(RoleButton)

    @staticmethod
    def _manageable(guild: discord.Guild, role: discord.Role) -> bool:
        return role < guild.me.top_role and not role.managed and not role.is_default()

    # ── botones ──────────────────────────────────────────────────
    @app_commands.command(name="roles", description="Añade botones de autorol (hasta 5)")
    @app_commands.describe(
        canal="Canal del mensaje",
        mensaje_id="Mensaje del bot al que añadir botones. Vacío = crea uno nuevo",
        titulo="Título del panel nuevo (si no das mensaje_id)",
        rol1="Rol 1", nombre1="Texto del botón 1", color1="Color del botón 1",
        rol2="Rol 2", nombre2="Texto del botón 2", color2="Color del botón 2",
        rol3="Rol 3", nombre3="Texto del botón 3", color3="Color del botón 3",
        rol4="Rol 4", nombre4="Texto del botón 4", color4="Color del botón 4",
        rol5="Rol 5", nombre5="Texto del botón 5", color5="Color del botón 5",
    )
    @app_commands.choices(color1=STYLE_CHOICES, color2=STYLE_CHOICES, color3=STYLE_CHOICES,
                          color4=STYLE_CHOICES, color5=STYLE_CHOICES)
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.guild_only()
    @owner_only()
    async def roles(
        self, interaction: discord.Interaction, canal: discord.TextChannel, rol1: discord.Role,
        mensaje_id: str | None = None, titulo: str | None = None,
        nombre1: str | None = None, color1: str = "gris",
        rol2: discord.Role | None = None, nombre2: str | None = None, color2: str = "gris",
        rol3: discord.Role | None = None, nombre3: str | None = None, color3: str = "gris",
        rol4: discord.Role | None = None, nombre4: str | None = None, color4: str = "gris",
        rol5: discord.Role | None = None, nombre5: str | None = None, color5: str = "gris",
    ):
        guild = interaction.guild
        assert guild is not None
        pairs = [(rol1, nombre1, color1), (rol2, nombre2, color2), (rol3, nombre3, color3),
                 (rol4, nombre4, color4), (rol5, nombre5, color5)]
        pairs = [(r, n or r.name, c) for r, n, c in pairs if r]

        blocked = [r.mention for r, _, _ in pairs if not self._manageable(guild, r)]
        if blocked:
            await interaction.response.send_message(embed=brand.error(
                "No puedo asignar " + ", ".join(blocked) + ". Sube mi rol por encima de ellos.", module="roles"),
                ephemeral=True)
            return

        view = discord.ui.View(timeout=None)
        for role, label, color in pairs:
            view.add_item(RoleButton(role.id, label=label[:80], style=STYLES.get(color, discord.ButtonStyle.secondary)))

        if mensaje_id:
            try:
                msg = await canal.fetch_message(int(mensaje_id))
            except (ValueError, discord.NotFound):
                await interaction.response.send_message(embed=brand.error("No encontré ese mensaje.", module="roles"), ephemeral=True)
                return
            if msg.author.id != self.bot.user.id:  # type: ignore[union-attr]
                await interaction.response.send_message(embed=brand.error(
                    "Solo puedo añadir botones a mis propios mensajes. Crea uno con `/embed` o deja `mensaje_id` vacío.",
                    module="roles"), ephemeral=True)
                return
            await msg.edit(view=view)
        else:
            lines = "\n".join(f"{r.mention}" for r, _, _ in pairs)
            e = brand.embed(titulo or "Elige tus roles", f"Pulsa un botón para activarlo o quitártelo.\n\n{lines}", module="roles")
            await canal.send(embed=e, view=view)

        await interaction.response.send_message(embed=brand.ok(f"{len(pairs)} botón(es) listos en {canal.mention}.", module="roles"), ephemeral=True)

    # ── reaction roles ───────────────────────────────────────────
    @rr.command(name="crear", description="Configura roles por reacción en un mensaje")
    @app_commands.describe(canal="Canal del mensaje", mensaje_id="ID del mensaje",
                           exclusivo="Solo un rol del grupo a la vez")
    @owner_only()
    async def rr_create(self, interaction: discord.Interaction, canal: discord.TextChannel, mensaje_id: str, exclusivo: bool = True):
        try:
            msg = await canal.fetch_message(int(mensaje_id))
        except (ValueError, discord.NotFound):
            await interaction.response.send_message(embed=brand.error("No encontré ese mensaje.", module="roles"), ephemeral=True)
            return
        await interaction.response.send_modal(ReactionRolesModal(self, msg, exclusivo))

    @rr.command(name="quitar", description="Elimina los roles por reacción de un mensaje")
    @owner_only()
    async def rr_remove(self, interaction: discord.Interaction, mensaje_id: str):
        if self.store.data.pop(mensaje_id.strip(), None) is None:
            await interaction.response.send_message(embed=brand.warn("Ese mensaje no tenía roles por reacción.", module="roles"), ephemeral=True)
            return
        self.store.save()
        await interaction.response.send_message(embed=brand.ok("Configuración eliminada.", module="roles"), ephemeral=True)

    @rr.command(name="lista", description="Muestra los mensajes con roles por reacción")
    async def rr_list(self, interaction: discord.Interaction):
        if not self.store.data:
            await interaction.response.send_message(embed=brand.warn("No hay nada configurado.", module="roles"), ephemeral=True)
            return
        e = brand.embed(title="Roles por reacción", module="roles")
        for msg_id, cfg in list(self.store.data.items())[:20]:
            pairs = " ".join(f"{emo}<@&{rid}>" for emo, rid in cfg["roles"].items())
            mode = "exclusivo" if cfg.get("exclusive") else "múltiple"
            e.add_field(name=f"── {msg_id} · {mode}", value=pairs[:1024] or "—", inline=False)
        await interaction.response.send_message(embed=e, ephemeral=True)

    def _entry(self, message_id: int) -> dict | None:
        return self.store.data.get(str(message_id))

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        entry = self._entry(payload.message_id)
        if not entry or not payload.guild_id or payload.user_id == self.bot.user.id:  # type: ignore[union-attr]
            return
        emoji = str(payload.emoji)
        role_id = entry["roles"].get(emoji)
        guild = self.bot.get_guild(payload.guild_id)
        member = payload.member
        if not role_id or not guild or not member or member.bot:
            return

        role = guild.get_role(role_id)
        if not role:
            return
        try:
            if entry.get("exclusive"):
                others = [r for r in member.roles if r.id in entry["roles"].values() and r.id != role_id]
                if others:
                    await member.remove_roles(*others, reason="Reaction role exclusivo")
                    channel = guild.get_channel(payload.channel_id)
                    if isinstance(channel, discord.TextChannel):
                        msg = channel.get_partial_message(payload.message_id)
                        for e, rid in entry["roles"].items():
                            if rid != role_id:
                                try:
                                    await msg.remove_reaction(e, member)
                                except discord.HTTPException:
                                    pass
            await member.add_roles(role, reason="Reaction role")
        except discord.Forbidden:
            log.warning("sin permisos para dar %s en %s", role, guild)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent):
        entry = self._entry(payload.message_id)
        if not entry or not payload.guild_id:
            return
        role_id = entry["roles"].get(str(payload.emoji))
        guild = self.bot.get_guild(payload.guild_id)
        if not role_id or not guild:
            return
        member = guild.get_member(payload.user_id)
        if member is None:
            try:
                member = await guild.fetch_member(payload.user_id)
            except discord.HTTPException:
                return
        role = guild.get_role(role_id)
        if role and role in member.roles:
            try:
                await member.remove_roles(role, reason="Reaction role")
            except discord.Forbidden:
                log.warning("sin permisos para quitar %s en %s", role, guild)

    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent):
        if self.store.data.pop(str(payload.message_id), None) is not None:
            self.store.save()


class ReactionRolesModal(discord.ui.Modal, title="Roles por reacción"):
    pairs = discord.ui.TextInput(
        label="Una línea por rol:  emoji | rol",
        style=discord.TextStyle.paragraph,
        placeholder="💜 | Violeta\n💙 | Azul\n<:custom:123> | Nombre o ID del rol",
        max_length=4000,
    )

    def __init__(self, cog: Roles, message: discord.Message, exclusive: bool):
        super().__init__()
        self.cog = cog
        self.message = message
        self.exclusive = exclusive
        current = cog._entry(message.id)
        if current:
            guild = message.guild
            self.pairs.default = "\n".join(
                f"{emo} | {(guild.get_role(rid).name if guild and guild.get_role(rid) else rid)}"
                for emo, rid in current["roles"].items()
            )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        assert guild is not None

        roles: dict[str, int] = {}
        errors: list[str] = []
        for raw in filter(None, (l.strip() for l in self.pairs.value.splitlines())):
            if "|" not in raw:
                errors.append(f"sin `|`: `{raw}`")
                continue
            emoji, name = (p.strip() for p in raw.split("|", 1))
            role = guild.get_role(int(name)) if name.isdigit() else \
                discord.utils.find(lambda r: r.name.lower() == name.lower(), guild.roles)
            if not role:
                errors.append(f"rol no encontrado: `{name}`")
                continue
            if not Roles._manageable(guild, role):
                errors.append(f"no puedo asignar {role.mention}")
                continue
            try:
                await self.message.add_reaction(emoji)
            except discord.HTTPException:
                errors.append(f"emoji inválido: `{emoji}`")
                continue
            roles[emoji] = role.id

        if roles:
            self.cog.store.data[str(self.message.id)] = {"exclusive": self.exclusive, "roles": roles}
            self.cog.store.save()

        text = f"{len(roles)} rol(es) por reacción activos en [este mensaje]({self.message.jump_url})."
        if errors:
            text += "\n\n" + "\n".join(f"· {e}" for e in errors)
        embed = (brand.ok if roles else brand.error)(text, module="roles")
        await interaction.followup.send(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Roles(bot))
