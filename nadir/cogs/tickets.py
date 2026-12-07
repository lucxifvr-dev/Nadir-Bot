# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tickets de soporte: un botón abre un canal privado con el staff."""
from __future__ import annotations

import asyncio
import io

import discord
from discord import app_commands
from discord.ext import commands

from .. import brand

TOPIC_PREFIX = "ticket:"


def ticket_owner(channel: discord.abc.GuildChannel) -> int | None:
    topic = getattr(channel, "topic", None) or ""
    if topic.startswith(TOPIC_PREFIX):
        try:
            return int(topic[len(TOPIC_PREFIX):].split()[0])
        except (ValueError, IndexError):
            return None
    return None


async def transcript(channel: discord.TextChannel) -> discord.File:
    lines = [f"Transcripción de #{channel.name} · {channel.guild.name}", ""]
    async for m in channel.history(limit=1000, oldest_first=True):
        stamp = m.created_at.strftime("%Y-%m-%d %H:%M")
        body = m.content or ""
        if m.embeds:
            body += " " + " ".join(f"[embed: {e.title or e.description or ''}]"[:200] for e in m.embeds)
        if m.attachments:
            body += " " + " ".join(a.url for a in m.attachments)
        lines.append(f"[{stamp}] {m.author} : {body.strip()}")
    data = io.BytesIO("\n".join(lines).encode("utf-8"))
    return discord.File(data, filename=f"{channel.name}.txt")


class OpenView(discord.ui.View):
    def __init__(self, cog: "Tickets"):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Abrir ticket", style=discord.ButtonStyle.success, custom_id="ticket:open")
    async def open(self, interaction: discord.Interaction, _button: discord.ui.Button):
        await self.cog.open_ticket(interaction)


class CloseView(discord.ui.View):
    def __init__(self, cog: "Tickets"):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(label="Cerrar", style=discord.ButtonStyle.danger, custom_id="ticket:close")
    async def close(self, interaction: discord.Interaction, _button: discord.ui.Button):
        await self.cog.close_ticket(interaction)


class Tickets(commands.Cog):
    ticket = app_commands.Group(name="ticket", description="Sistema de tickets", guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.s = bot.settings  # type: ignore[attr-defined]
        self.opening: set[int] = set()

    async def cog_load(self) -> None:
        self.bot.add_view(OpenView(self))
        self.bot.add_view(CloseView(self))

    def _is_staff(self, member: discord.Member) -> bool:
        staff = self.s.get(member.guild.id, "ticket_staff_role")
        return member.guild_permissions.manage_channels or any(r.id == staff for r in member.roles)

    async def open_ticket(self, interaction: discord.Interaction):
        guild, user = interaction.guild, interaction.user
        assert guild is not None and isinstance(user, discord.Member)
        existing = next((c for c in guild.text_channels if ticket_owner(c) == user.id), None)
        if existing:
            await interaction.response.send_message(embed=brand.warn(f"Ya tienes un ticket abierto: {existing.mention}", module="tickets"), ephemeral=True)
            return
        if user.id in self.opening:
            await interaction.response.send_message(embed=brand.warn("Ya estoy abriendo tu ticket.", module="tickets"), ephemeral=True)
            return
        self.opening.add(user.id)
        try:
            await interaction.response.defer(ephemeral=True, thinking=True)
            category_id = self.s.get(guild.id, "ticket_category")
            category = guild.get_channel(category_id) if category_id else None
            staff_id = self.s.get(guild.id, "ticket_staff_role")
            staff = guild.get_role(staff_id) if staff_id else None

            overwrites: dict = {
                guild.default_role: discord.PermissionOverwrite(view_channel=False),
                user: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True, read_message_history=True),
                guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True, read_message_history=True),
            }
            if staff:
                overwrites[staff] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)

            number = sum(1 for c in guild.text_channels if ticket_owner(c)) + 1
            channel = await guild.create_text_channel(
                name=f"ticket-{user.name}"[:90],
                category=category if isinstance(category, discord.CategoryChannel) else None,
                overwrites=overwrites,
                topic=f"{TOPIC_PREFIX}{user.id} · #{number}",
                reason=f"Ticket de {user}",
            )
            e = brand.embed(
                title=f"Ticket #{number}",
                description=(
                    f"{user.mention}, cuéntanos qué necesitas con todo el detalle que puedas.\n"
                    "El staff te responderá aquí. Cuando esté resuelto, pulsa **Cerrar**."
                ),
                module="tickets",
            )
            ping = f"{user.mention} {staff.mention}" if staff else user.mention
            await channel.send(content=ping, embed=e, view=CloseView(self),
                               allowed_mentions=discord.AllowedMentions(users=True, roles=True))
            await interaction.followup.send(embed=brand.ok(f"Ticket creado: {channel.mention}", module="tickets"), ephemeral=True)
        except discord.Forbidden:
            await interaction.followup.send(embed=brand.error("No tengo permiso para crear canales.", module="tickets"), ephemeral=True)
        finally:
            self.opening.discard(user.id)

    async def close_ticket(self, interaction: discord.Interaction):
        channel = interaction.channel
        if not isinstance(channel, discord.TextChannel) or ticket_owner(channel) is None:
            await interaction.response.send_message(embed=brand.error("Esto no es un ticket.", module="tickets"), ephemeral=True)
            return
        member = interaction.user
        assert isinstance(member, discord.Member)
        if member.id != ticket_owner(channel) and not self._is_staff(member):
            await interaction.response.send_message(embed=brand.error("Solo el autor o el staff pueden cerrarlo.", module="tickets"), ephemeral=True)
            return

        await interaction.response.send_message(embed=brand.warn("Cerrando en 5 segundos…", module="tickets"))
        file = await transcript(channel)
        log_id = self.s.get(channel.guild.id, "log_channel")
        log_ch = channel.guild.get_channel(log_id) if log_id else None
        if isinstance(log_ch, discord.TextChannel):
            e = brand.embed(title="Ticket cerrado", module="tickets", timestamp=True)
            e.add_field(name="Canal", value=f"#{channel.name}", inline=True)
            e.add_field(name="Autor", value=f"<@{ticket_owner(channel)}>", inline=True)
            e.add_field(name="Cerrado por", value=member.mention, inline=True)
            await log_ch.send(embed=e, file=file)
        await asyncio.sleep(5)
        await channel.delete(reason=f"Ticket cerrado por {member}")

    @ticket.command(name="panel", description="Publica el panel para abrir tickets")
    @app_commands.default_permissions(manage_guild=True)
    async def panel(self, interaction: discord.Interaction, canal: discord.TextChannel | None = None,
                    titulo: str = "Soporte", descripcion: str = "¿Necesitas ayuda del staff? Abre un ticket y te atendemos en privado."):
        target = canal or interaction.channel
        await target.send(embed=brand.embed(titulo, descripcion, module="tickets"), view=OpenView(self))  # type: ignore[union-attr]
        await interaction.response.send_message(embed=brand.ok("Panel publicado.", module="tickets"), ephemeral=True)

    @ticket.command(name="cerrar", description="Cierra el ticket actual")
    async def close_cmd(self, interaction: discord.Interaction):
        await self.close_ticket(interaction)

    @ticket.command(name="add", description="Añade a alguien al ticket")
    async def add(self, interaction: discord.Interaction, miembro: discord.Member):
        await self._set_access(interaction, miembro, True)

    @ticket.command(name="remove", description="Quita a alguien del ticket")
    async def remove(self, interaction: discord.Interaction, miembro: discord.Member):
        await self._set_access(interaction, miembro, False)

    async def _set_access(self, interaction: discord.Interaction, member: discord.Member, allow: bool):
        channel = interaction.channel
        if not isinstance(channel, discord.TextChannel) or ticket_owner(channel) is None:
            await interaction.response.send_message(embed=brand.error("Usa esto dentro de un ticket.", module="tickets"), ephemeral=True)
            return
        if not self._is_staff(interaction.user):  # type: ignore[arg-type]
            await interaction.response.send_message(embed=brand.error("Solo el staff puede hacerlo.", module="tickets"), ephemeral=True)
            return
        await channel.set_permissions(member, view_channel=allow or None, send_messages=allow or None)
        verb = "añadido al" if allow else "quitado del"
        await interaction.response.send_message(embed=brand.ok(f"{member.mention} {verb} ticket.", module="tickets"))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Tickets(bot))
