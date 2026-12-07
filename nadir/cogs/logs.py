# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Registro de mensajes editados y borrados en el canal de logs."""
from __future__ import annotations

import discord
from discord.ext import commands

from .. import brand


def _clip(text: str, limit: int = 1000) -> str:
    text = text or "*(sin texto)*"
    return text if len(text) <= limit else text[: limit - 1] + "…"


class Logs(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def _channel(self, guild: discord.Guild | None) -> discord.TextChannel | None:
        cid = self.bot.settings.get(guild.id, "log_channel") if guild else None  # type: ignore[attr-defined]
        if not guild or not cid:
            return None
        ch = guild.get_channel(cid)
        return ch if isinstance(ch, discord.TextChannel) else None

    def _skip(self, message: discord.Message) -> bool:
        return message.author.bot or message.channel.id == (self.bot.settings.get(message.guild.id, "log_channel") if message.guild else None)  # type: ignore[attr-defined]

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        ch = self._channel(message.guild)
        if not ch or self._skip(message):
            return
        e = brand.embed(title="Mensaje eliminado", module="logs", color=brand.ERROR, timestamp=True)
        e.add_field(name="Autor", value=f"{message.author.mention} `{message.author.id}`", inline=True)
        e.add_field(name="Canal", value=message.channel.mention, inline=True)  # type: ignore[union-attr]
        e.add_field(name="Contenido", value=_clip(message.content), inline=False)
        if message.attachments:
            e.add_field(name="Adjuntos", value="\n".join(a.filename for a in message.attachments)[:1000], inline=False)
        await ch.send(embed=e)

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        ch = self._channel(before.guild)
        if not ch or self._skip(before) or before.content == after.content:
            return
        e = brand.embed(title="Mensaje editado", module="logs", color=brand.WARN, timestamp=True)
        e.add_field(name="Autor", value=f"{before.author.mention} · [ir al mensaje]({after.jump_url})", inline=False)
        e.add_field(name="Antes", value=_clip(before.content), inline=False)
        e.add_field(name="Después", value=_clip(after.content), inline=False)
        await ch.send(embed=e)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Logs(bot))
