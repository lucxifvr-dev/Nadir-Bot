# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Creación de embeds y mensajes del bot."""
from __future__ import annotations

import re

import discord
from discord import app_commands
from discord.ext import commands

from .. import brand
from ..checks import owner_only

HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


def _url(value: str) -> str | None:
    value = value.strip()
    return value if value.startswith(("http://", "https://")) else None


class EmbedModal(discord.ui.Modal, title="Nuevo embed"):
    titulo = discord.ui.TextInput(label="Título", required=False, max_length=256)
    descripcion = discord.ui.TextInput(
        label="Descripción", style=discord.TextStyle.paragraph, required=False, max_length=4000,
        placeholder="Admite markdown de Discord: **negrita**, > citas, `código`…",
    )
    miniatura = discord.ui.TextInput(label="URL de miniatura", required=False, placeholder="https://…")
    imagen = discord.ui.TextInput(label="URL de imagen grande", required=False, placeholder="https://…")
    footer = discord.ui.TextInput(label="Pie de página", required=False, max_length=2048)

    def __init__(self, channel: discord.abc.Messageable, color: int, branded: bool, edit: discord.Message | None = None):
        super().__init__()
        self.channel = channel
        self.color = color
        self.branded = branded
        self.edit = edit
        if edit and edit.embeds:
            old = edit.embeds[0]
            self.titulo.default = old.title
            self.descripcion.default = old.description
            self.miniatura.default = old.thumbnail.url if old.thumbnail else None
            self.imagen.default = old.image.url if old.image else None
            self.footer.default = old.footer.text if old.footer and not branded else None

    async def on_submit(self, interaction: discord.Interaction):
        if not any(f.value.strip() for f in (self.titulo, self.descripcion, self.imagen)):
            await interaction.response.send_message(
                embed=brand.error("Pon al menos un título, descripción o imagen.", module="embed"), ephemeral=True)
            return

        if self.branded:
            e = brand.embed(self.titulo.value or None, self.descripcion.value or None, module="announce", color=self.color)
        else:
            e = discord.Embed(title=self.titulo.value or None, description=self.descripcion.value or None, color=self.color)
        if self.footer.value:
            e.set_footer(text=self.footer.value, icon_url=brand.icon_url() if self.branded else None)

        bad = []
        for field, setter in ((self.miniatura, e.set_thumbnail), (self.imagen, e.set_image)):
            if field.value.strip():
                if url := _url(field.value):
                    setter(url=url)
                else:
                    bad.append(field.label)

        try:
            if self.edit:
                await self.edit.edit(embed=e)
            else:
                await self.channel.send(embed=e)
        except discord.HTTPException as exc:
            await interaction.response.send_message(
                embed=brand.error(f"Discord rechazó el embed: `{exc.text}`", module="embed"), ephemeral=True)
            return

        note = "Embed actualizado." if self.edit else "Embed publicado."
        if bad:
            note += f" Ignoré {', '.join(bad)}: la URL debe empezar por http(s)."
        await interaction.response.send_message(embed=brand.ok(note, module="embed"), ephemeral=True)


class Embeds(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @staticmethod
    def _parse_color(color: str | None) -> int | None:
        if not color:
            return brand.ACCENT
        m = HEX.match(color.strip())
        return int(m.group(1), 16) if m else None

    @app_commands.command(name="embed", description="Crea un embed con un formulario")
    @app_commands.describe(
        canal="Dónde publicarlo (por defecto aquí)",
        color="Color hex, ej. 00ff41",
        marca="Añadir cabecera y pie de Underworld/Sky",
    )
    @app_commands.default_permissions(manage_messages=True)
    @owner_only()
    async def embed(self, interaction: discord.Interaction, canal: discord.TextChannel | None = None,
                    color: str | None = None, marca: bool = True):
        value = self._parse_color(color)
        if value is None:
            await interaction.response.send_message(embed=brand.error("Color inválido. Usa formato `00ff41`.", module="embed"), ephemeral=True)
            return
        await interaction.response.send_modal(EmbedModal(canal or interaction.channel, value, marca))  # type: ignore[arg-type]

    @app_commands.command(name="editembed", description="Edita un embed que haya enviado el bot")
    @app_commands.describe(canal="Canal del mensaje", mensaje_id="ID del mensaje", color="Nuevo color hex")
    @app_commands.default_permissions(manage_messages=True)
    @owner_only()
    async def editembed(self, interaction: discord.Interaction, canal: discord.TextChannel, mensaje_id: str,
                        color: str | None = None, marca: bool = True):
        try:
            msg = await canal.fetch_message(int(mensaje_id))
        except (ValueError, discord.NotFound):
            await interaction.response.send_message(embed=brand.error("No encontré ese mensaje.", module="embed"), ephemeral=True)
            return
        if msg.author.id != self.bot.user.id:  # type: ignore[union-attr]
            await interaction.response.send_message(embed=brand.error("Solo puedo editar mis propios mensajes.", module="embed"), ephemeral=True)
            return
        value = self._parse_color(color) if color else (msg.embeds[0].color.value if msg.embeds and msg.embeds[0].color else brand.ACCENT)
        if value is None:
            await interaction.response.send_message(embed=brand.error("Color inválido.", module="embed"), ephemeral=True)
            return
        await interaction.response.send_modal(EmbedModal(canal, value, marca, edit=msg))

    @app_commands.command(name="say", description="El bot envía un mensaje de texto")
    @app_commands.describe(mensaje="Usa \\n para saltos de línea", canal="Dónde enviarlo")
    @app_commands.default_permissions(manage_messages=True)
    @owner_only()
    async def say(self, interaction: discord.Interaction, mensaje: app_commands.Range[str, 1, 2000],
                  canal: discord.TextChannel | None = None):
        target = canal or interaction.channel
        await target.send(mensaje.replace("\\n", "\n"), allowed_mentions=discord.AllowedMentions(users=True))  # type: ignore[union-attr]
        await interaction.response.send_message(embed=brand.ok("Enviado.", module="say"), ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Embeds(bot))
