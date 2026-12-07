# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Automod: invitaciones, enlaces, menciones masivas y spam."""
from __future__ import annotations

import datetime as dt
import re
import time
from collections import defaultdict, deque

import discord
from discord.ext import commands

from .. import brand

INVITE = re.compile(r"(discord\.gg|discord(?:app)?\.com/invite)/[\w-]+", re.I)
LINK = re.compile(r"https?://\S+", re.I)
SPAM_COUNT, SPAM_WINDOW = 6, 5.0  # 6 mensajes en 5 segundos
SPAM_TIMEOUT = dt.timedelta(minutes=5)


class Automod(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.s = bot.settings  # type: ignore[attr-defined]
        self.recent: dict[tuple[int, int], deque[float]] = defaultdict(lambda: deque(maxlen=SPAM_COUNT))

    def _exempt(self, member: discord.Member) -> bool:
        if member.guild_permissions.manage_messages or member.bot:
            return True
        exempt = self.s.get(member.guild.id, "automod_exempt_role")
        return bool(exempt) and any(r.id == exempt for r in member.roles)

    async def _log(self, member: discord.Member, rule: str, content: str) -> None:
        cid = self.s.get(member.guild.id, "log_channel")
        ch = member.guild.get_channel(cid) if cid else None
        if isinstance(ch, discord.TextChannel):
            e = brand.embed(title=f"Automod · {rule}", module="automod", color=brand.WARN, timestamp=True)
            e.add_field(name="Miembro", value=f"{member.mention} `{member.id}`", inline=False)
            e.add_field(name="Contenido", value=(content or "—")[:1000], inline=False)
            try:
                await ch.send(embed=e)
            except discord.HTTPException:
                pass

    async def _punish(self, message: discord.Message, rule: str, notice: str) -> None:
        try:
            await message.delete()
        except discord.HTTPException:
            pass
        try:
            await message.channel.send(embed=brand.warn(f"{message.author.mention} {notice}", module="automod"), delete_after=6)
        except discord.HTTPException:
            pass
        await self._log(message.author, rule, message.content)  # type: ignore[arg-type]

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not message.guild or not isinstance(message.author, discord.Member) or self._exempt(message.author):
            return
        rules = self.s.get(message.guild.id, "automod")
        content = message.content

        if rules.get("invites") and INVITE.search(content):
            await self._punish(message, "invitación", "no se permiten invitaciones a otros servidores.")
            return
        if rules.get("links") and LINK.search(content):
            await self._punish(message, "enlace", "no se permiten enlaces en este servidor.")
            return
        limit = rules.get("mentions") or 0
        if limit and len(message.raw_mentions) + len(message.raw_role_mentions) > limit:
            await self._punish(message, "menciones", f"demasiadas menciones (máx. {limit}).")
            return
        if rules.get("spam"):
            key = (message.guild.id, message.author.id)
            stamps = self.recent[key]
            stamps.append(time.monotonic())
            if len(stamps) == SPAM_COUNT and stamps[-1] - stamps[0] < SPAM_WINDOW:
                stamps.clear()
                try:
                    await message.author.timeout(SPAM_TIMEOUT, reason="Automod: spam")
                except discord.HTTPException:
                    pass
                await self._punish(message, "spam", "silenciado 5 minutos por spam.")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Automod(bot))
