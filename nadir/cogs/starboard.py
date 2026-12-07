# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Starboard: los mensajes con suficientes ⭐ se copian a un canal de destacados."""
from __future__ import annotations

import asyncio

import discord
from discord.ext import commands

from .. import brand
from ..storage import JsonStore

STAR = "⭐"


class Starboard(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.s = bot.settings  # type: ignore[attr-defined]
        self.store = JsonStore("starboard.json", {})  # {mensaje_original: mensaje_en_starboard}
        self.lock = asyncio.Lock()

    def _build(self, message: discord.Message, stars: int) -> discord.Embed:
        e = brand.embed(description=message.content[:3500] or None, module="starboard", color=brand.GOLD)
        e.set_author(name=message.author.display_name, icon_url=message.author.display_avatar.url)
        e.add_field(name="Origen", value=f"[ir al mensaje]({message.jump_url}) · {message.channel.mention}", inline=False)  # type: ignore[union-attr]
        image = next((a.url for a in message.attachments if a.content_type and a.content_type.startswith("image/")), None)
        if image:
            e.set_image(url=image)
        e.timestamp = message.created_at
        e.set_footer(text=f"{STAR} {stars}")
        return e

    async def _update(self, payload: discord.RawReactionActionEvent) -> None:
        if str(payload.emoji) != STAR or not payload.guild_id:
            return
        cid = self.s.get(payload.guild_id, "starboard_channel")
        if not cid or payload.channel_id == cid:
            return
        board = self.bot.get_channel(cid)
        source = self.bot.get_channel(payload.channel_id)
        if not isinstance(board, discord.TextChannel) or not isinstance(source, (discord.TextChannel, discord.Thread)):
            return
        if getattr(source, "nsfw", False) and not board.nsfw:
            return

        async with self.lock:
            try:
                message = await source.fetch_message(payload.message_id)
            except discord.HTTPException:
                return
            reaction = discord.utils.get(message.reactions, emoji=STAR)
            stars = reaction.count if reaction else 0
            # las estrellas que se pone el propio autor no cuentan
            if reaction:
                async for user in reaction.users():
                    if user.id == message.author.id:
                        stars -= 1
                        break
            threshold = self.s.get(payload.guild_id, "starboard_threshold")
            key = str(message.id)
            existing = self.store.data.get(key)

            try:
                if existing:
                    board_msg = board.get_partial_message(existing)
                    if stars < threshold:
                        await board_msg.delete()
                        self.store.data.pop(key)
                    else:
                        await board_msg.edit(embed=self._build(message, stars))
                elif stars >= threshold and not message.author.bot:
                    sent = await board.send(embed=self._build(message, stars))
                    self.store.data[key] = sent.id
            except discord.NotFound:
                self.store.data.pop(key, None)
            except discord.HTTPException:
                return
            self.store.save()

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        await self._update(payload)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent):
        await self._update(payload)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Starboard(bot))
