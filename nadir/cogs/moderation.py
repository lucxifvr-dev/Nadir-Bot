# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Moderación básica."""
from __future__ import annotations

import datetime as dt

import discord
from discord import app_commands
from discord.ext import commands

from .. import brand
from ..storage import JsonStore

DURATIONS = {
    "60 segundos": 60, "5 minutos": 300, "10 minutos": 600, "1 hora": 3600,
    "1 día": 86400, "1 semana": 604800,
}


def _can_act(actor: discord.Member, target: discord.Member) -> str | None:
    if target == actor:
        return "No puedes usarlo contigo."
    if target == target.guild.owner:
        return "No se puede actuar sobre el dueño del servidor."
    if actor != actor.guild.owner and target.top_role >= actor.top_role:
        return "Ese miembro tiene un rol igual o superior al tuyo."
    if target.top_role >= target.guild.me.top_role:
        return "Ese miembro está por encima de mi rol."
    return None


class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.warns = JsonStore("warnings.json", {})
        self.report_menu = app_commands.ContextMenu(name="Reportar mensaje", callback=self._report)
        self.context_menus = [self.report_menu]

    async def cog_load(self) -> None:
        self.bot.tree.add_command(self.report_menu)

    async def cog_unload(self) -> None:
        self.bot.tree.remove_command(self.report_menu.name, type=self.report_menu.type)

    async def _modlog(self, guild: discord.Guild, embed: discord.Embed) -> None:
        cid = self.bot.settings.get(guild.id, "log_channel")  # type: ignore[attr-defined]
        channel = guild.get_channel(cid) if cid else None
        if isinstance(channel, discord.TextChannel):
            try:
                await channel.send(embed=embed)
            except discord.HTTPException:
                pass

    def _case(self, action: str, actor: discord.abc.User, target: discord.abc.User, reason: str | None) -> discord.Embed:
        e = brand.embed(title=action, module="mod", color=brand.WARN, timestamp=True)
        e.add_field(name="Miembro", value=f"{target.mention}\n`{target.id}`", inline=True)
        e.add_field(name="Staff", value=actor.mention, inline=True)
        e.add_field(name="Motivo", value=reason or "sin especificar", inline=False)
        return e

    @app_commands.command(name="clear", description="Borra mensajes recientes del canal")
    @app_commands.describe(cantidad="Cuántos (1-100)", usuario="Solo los de este usuario")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.bot_has_permissions(manage_messages=True, read_message_history=True)
    @app_commands.guild_only()
    async def clear(self, interaction: discord.Interaction, cantidad: app_commands.Range[int, 1, 100],
                    usuario: discord.User | None = None):
        await interaction.response.defer(ephemeral=True)
        check = (lambda m: m.author.id == usuario.id) if usuario else (lambda m: True)
        deleted = await interaction.channel.purge(limit=cantidad, check=check, reason=f"/clear por {interaction.user}")  # type: ignore[union-attr]
        await interaction.followup.send(embed=brand.ok(f"{len(deleted)} mensaje(s) eliminados.", module="mod"), ephemeral=True)

    @app_commands.command(name="timeout", description="Silencia temporalmente a un miembro")
    @app_commands.choices(duracion=[app_commands.Choice(name=k, value=v) for k, v in DURATIONS.items()])
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.bot_has_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def timeout(self, interaction: discord.Interaction, miembro: discord.Member,
                      duracion: app_commands.Choice[int], motivo: str | None = None):
        if err := _can_act(interaction.user, miembro):  # type: ignore[arg-type]
            await interaction.response.send_message(embed=brand.error(err, module="mod"), ephemeral=True)
            return
        await miembro.timeout(dt.timedelta(seconds=duracion.value), reason=motivo)
        e = self._case(f"Timeout · {duracion.name}", interaction.user, miembro, motivo)
        await interaction.response.send_message(embed=e)
        await self._modlog(interaction.guild, e)  # type: ignore[arg-type]

    @app_commands.command(name="untimeout", description="Quita el silencio a un miembro")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def untimeout(self, interaction: discord.Interaction, miembro: discord.Member):
        await miembro.timeout(None)
        await interaction.response.send_message(embed=brand.ok(f"{miembro.mention} puede hablar de nuevo.", module="mod"))

    @app_commands.command(name="kick", description="Expulsa a un miembro")
    @app_commands.default_permissions(kick_members=True)
    @app_commands.checks.bot_has_permissions(kick_members=True)
    @app_commands.guild_only()
    async def kick(self, interaction: discord.Interaction, miembro: discord.Member, motivo: str | None = None):
        if err := _can_act(interaction.user, miembro):  # type: ignore[arg-type]
            await interaction.response.send_message(embed=brand.error(err, module="mod"), ephemeral=True)
            return
        await miembro.kick(reason=motivo)
        e = self._case("Kick", interaction.user, miembro, motivo)
        await interaction.response.send_message(embed=e)
        await self._modlog(interaction.guild, e)  # type: ignore[arg-type]

    @app_commands.command(name="ban", description="Banea a un miembro")
    @app_commands.describe(borrar_dias="Borrar sus mensajes de los últimos N días (0-7)")
    @app_commands.default_permissions(ban_members=True)
    @app_commands.checks.bot_has_permissions(ban_members=True)
    @app_commands.guild_only()
    async def ban(self, interaction: discord.Interaction, miembro: discord.Member, motivo: str | None = None,
                  borrar_dias: app_commands.Range[int, 0, 7] = 0):
        if err := _can_act(interaction.user, miembro):  # type: ignore[arg-type]
            await interaction.response.send_message(embed=brand.error(err, module="mod"), ephemeral=True)
            return
        await miembro.ban(reason=motivo, delete_message_seconds=borrar_dias * 86400)
        e = self._case("Ban", interaction.user, miembro, motivo)
        await interaction.response.send_message(embed=e)
        await self._modlog(interaction.guild, e)  # type: ignore[arg-type]

    # ── advertencias ─────────────────────────────────────────────
    @app_commands.command(name="warn", description="Advierte a un miembro (queda registrado)")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def warn(self, interaction: discord.Interaction, miembro: discord.Member, motivo: app_commands.Range[str, 1, 300]):
        if miembro.bot:
            await interaction.response.send_message(embed=brand.error("No se puede advertir a un bot.", module="mod"), ephemeral=True)
            return
        key = f"{interaction.guild_id}:{miembro.id}"
        entries = self.warns.data.setdefault(key, [])
        entries.append({"by": interaction.user.id, "reason": motivo, "at": int(dt.datetime.now(dt.timezone.utc).timestamp())})
        self.warns.save()
        e = self._case(f"Advertencia #{len(entries)}", interaction.user, miembro, motivo)
        await interaction.response.send_message(embed=e)
        await self._modlog(interaction.guild, e)  # type: ignore[arg-type]
        try:
            await miembro.send(embed=brand.embed(
                description=f"Has recibido una advertencia en **{interaction.guild.name}**.\n> {motivo}",  # type: ignore[union-attr]
                module="mod", color=brand.WARN))
        except discord.HTTPException:
            pass

    @app_commands.command(name="warnings", description="Historial de advertencias de un miembro")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    async def warnings(self, interaction: discord.Interaction, miembro: discord.Member):
        entries = self.warns.data.get(f"{interaction.guild_id}:{miembro.id}", [])
        if not entries:
            await interaction.response.send_message(embed=brand.ok(f"{miembro.mention} no tiene advertencias.", module="mod"), ephemeral=True)
            return
        lines = [f"`{i}` <t:{w['at']}:d> · <@{w['by']}> — {w['reason']}" for i, w in enumerate(entries[-15:], start=max(1, len(entries) - 14))]
        e = brand.embed(title=f"Advertencias · {miembro.display_name}", description="\n".join(lines), module="mod", color=brand.WARN)
        e.set_footer(text=f"{brand.NAME}  ·  {len(entries)} en total")
        await interaction.response.send_message(embed=e, ephemeral=True)

    @app_commands.command(name="clearwarns", description="Borra las advertencias de un miembro")
    @app_commands.default_permissions(administrator=True)
    @app_commands.guild_only()
    async def clearwarns(self, interaction: discord.Interaction, miembro: discord.Member):
        removed = self.warns.data.pop(f"{interaction.guild_id}:{miembro.id}", [])
        self.warns.save()
        await interaction.response.send_message(embed=brand.ok(f"{len(removed)} advertencia(s) eliminadas de {miembro.mention}.", module="mod"), ephemeral=True)

    @app_commands.command(name="slowmode", description="Ajusta el modo lento del canal")
    @app_commands.describe(segundos="0 para desactivar")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.guild_only()
    async def slowmode(self, interaction: discord.Interaction, segundos: app_commands.Range[int, 0, 21600]):
        await interaction.channel.edit(slowmode_delay=segundos)  # type: ignore[union-attr]
        text = "Modo lento desactivado." if segundos == 0 else f"Modo lento: `{segundos}s`."
        await interaction.response.send_message(embed=brand.ok(text, module="mod"))

    async def _set_lock(self, interaction: discord.Interaction, locked: bool):
        channel = interaction.channel
        assert isinstance(channel, discord.TextChannel)
        everyone = channel.guild.default_role
        overwrite = channel.overwrites_for(everyone)
        overwrite.send_messages = False if locked else None
        await channel.set_permissions(everyone, overwrite=overwrite, reason=f"/{'lock' if locked else 'unlock'} por {interaction.user}")
        text = "Canal bloqueado. Solo el staff puede escribir." if locked else "Canal desbloqueado."
        await interaction.response.send_message(embed=brand.embed(description=f"{text}",
                                                                  module="mod", color=brand.WARN if locked else brand.OK))

    @app_commands.command(name="lock", description="Bloquea el canal para @everyone")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.guild_only()
    async def lock(self, interaction: discord.Interaction):
        await self._set_lock(interaction, True)

    @app_commands.command(name="unlock", description="Desbloquea el canal")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.guild_only()
    async def unlock(self, interaction: discord.Interaction):
        await self._set_lock(interaction, False)

    # ── más herramientas ─────────────────────────────────────────
    role = app_commands.Group(name="role", description="Dar o quitar roles",
                              default_permissions=discord.Permissions(manage_roles=True), guild_only=True)

    @role.command(name="dar", description="Da un rol a un miembro")
    async def role_give(self, interaction: discord.Interaction, miembro: discord.Member, rol: discord.Role):
        if rol >= interaction.guild.me.top_role or rol.managed:  # type: ignore[union-attr]
            await interaction.response.send_message(embed=brand.error("Ese rol está por encima del mío."), ephemeral=True)
            return
        if interaction.user != interaction.guild.owner and rol >= interaction.user.top_role:  # type: ignore[union-attr]
            await interaction.response.send_message(embed=brand.error("No puedes dar un rol igual o superior al tuyo."), ephemeral=True)
            return
        await miembro.add_roles(rol, reason=f"/role dar por {interaction.user}")
        await interaction.response.send_message(embed=brand.ok(f"{rol.mention} añadido a {miembro.mention}."))

    @role.command(name="quitar", description="Quita un rol a un miembro")
    async def role_take(self, interaction: discord.Interaction, miembro: discord.Member, rol: discord.Role):
        if rol >= interaction.guild.me.top_role or rol.managed:  # type: ignore[union-attr]
            await interaction.response.send_message(embed=brand.error("Ese rol está por encima del mío."), ephemeral=True)
            return
        if interaction.user != interaction.guild.owner and rol >= interaction.user.top_role:  # type: ignore[union-attr]
            await interaction.response.send_message(embed=brand.error("No puedes quitar un rol igual o superior al tuyo."), ephemeral=True)
            return
        await miembro.remove_roles(rol, reason=f"/role quitar por {interaction.user}")
        await interaction.response.send_message(embed=brand.ok(f"{rol.mention} retirado a {miembro.mention}."))

    @app_commands.command(name="unban", description="Levanta el baneo de un usuario")
    @app_commands.describe(usuario_id="ID del usuario baneado")
    @app_commands.default_permissions(ban_members=True)
    @app_commands.checks.bot_has_permissions(ban_members=True)
    @app_commands.guild_only()
    async def unban(self, interaction: discord.Interaction, usuario_id: str, motivo: str | None = None):
        try:
            user = await self.bot.fetch_user(int(usuario_id))
            await interaction.guild.unban(user, reason=motivo)  # type: ignore[union-attr]
        except (ValueError, discord.NotFound):
            await interaction.response.send_message(embed=brand.error("Ese usuario no está baneado."), ephemeral=True)
            return
        e = self._case("Desbaneo", interaction.user, user, motivo)
        await interaction.response.send_message(embed=e)
        await self._modlog(interaction.guild, e)  # type: ignore[arg-type]

    @app_commands.command(name="nick", description="Cambia el apodo de un miembro (vacío para quitarlo)")
    @app_commands.default_permissions(manage_nicknames=True)
    @app_commands.checks.bot_has_permissions(manage_nicknames=True)
    @app_commands.guild_only()
    async def nick(self, interaction: discord.Interaction, miembro: discord.Member, apodo: app_commands.Range[str, 1, 32] | None = None):
        if miembro.top_role >= interaction.guild.me.top_role:  # type: ignore[union-attr]
            await interaction.response.send_message(embed=brand.error("Ese miembro está por encima de mi rol."), ephemeral=True)
            return
        await miembro.edit(nick=apodo, reason=f"/nick por {interaction.user}")
        await interaction.response.send_message(embed=brand.ok(f"Apodo de {miembro.mention}: **{apodo or miembro.name}**."), ephemeral=True)

    @app_commands.command(name="purgebots", description="Borra los mensajes de bots recientes")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.bot_has_permissions(manage_messages=True, read_message_history=True)
    @app_commands.guild_only()
    async def purgebots(self, interaction: discord.Interaction, revisar: app_commands.Range[int, 1, 200] = 100):
        await interaction.response.defer(ephemeral=True)
        deleted = await interaction.channel.purge(limit=revisar, check=lambda m: m.author.bot)  # type: ignore[union-attr]
        await interaction.followup.send(embed=brand.ok(f"{len(deleted)} mensaje(s) de bots eliminados."), ephemeral=True)

    async def _set_visible(self, interaction: discord.Interaction, visible: bool):
        channel = interaction.channel
        assert isinstance(channel, discord.TextChannel)
        everyone = channel.guild.default_role
        ow = channel.overwrites_for(everyone)
        ow.view_channel = None if visible else False
        await channel.set_permissions(everyone, overwrite=ow, reason=f"/{'unhide' if visible else 'hide'} por {interaction.user}")
        await interaction.response.send_message(embed=brand.ok("Canal visible para todos." if visible else "Canal oculto para @everyone."), ephemeral=True)

    @app_commands.command(name="hide", description="Oculta el canal a @everyone")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.guild_only()
    async def hide(self, interaction: discord.Interaction):
        await self._set_visible(interaction, False)

    @app_commands.command(name="unhide", description="Vuelve a mostrar el canal")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.guild_only()
    async def unhide(self, interaction: discord.Interaction):
        await self._set_visible(interaction, True)

    async def _report(self, interaction: discord.Interaction, message: discord.Message):
        s = self.bot.settings  # type: ignore[attr-defined]
        cid = s.get(interaction.guild_id, "report_channel") or s.get(interaction.guild_id, "log_channel")
        channel = interaction.guild.get_channel(cid) if cid and interaction.guild else None
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message(embed=brand.warn("Este servidor no tiene canal de reportes."), ephemeral=True)
            return
        e = brand.embed(title="Mensaje reportado", description=(message.content or "-# sin texto")[:3000],
                        module="reportes", color=brand.WARN, timestamp=True)
        e.add_field(name="Autor", value=f"{message.author.mention} `{message.author.id}`", inline=True)
        e.add_field(name="Reportado por", value=interaction.user.mention, inline=True)
        e.add_field(name="Mensaje", value=f"[Ir al mensaje]({message.jump_url})", inline=True)
        await channel.send(embed=e)
        await interaction.response.send_message(embed=brand.ok("Gracias. El staff revisará el mensaje."), ephemeral=True)

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Moderation(bot))
