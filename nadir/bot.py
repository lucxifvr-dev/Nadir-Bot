# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Clase principal del bot."""
from __future__ import annotations

import datetime as dt
import logging

import discord
from discord.ext import commands

from . import brand, keepalive
from .config import Config
from .settings import Settings

log = logging.getLogger("nadir")

EXTENSIONS = (
    "nadir.cogs.errors",
    "nadir.cogs.info",
    "nadir.cogs.ai",
    "nadir.cogs.embeds",
    "nadir.cogs.roles",
    "nadir.cogs.moderation",
    "nadir.cogs.welcome",
    "nadir.cogs.logs",
    "nadir.cogs.utility",
    "nadir.cogs.fun",
    "nadir.cogs.config_cmd",
    "nadir.cogs.tickets",
    "nadir.cogs.levels",
    "nadir.cogs.automod",
    "nadir.cogs.giveaways",
    "nadir.cogs.starboard",
    "nadir.cogs.system",
    "nadir.cogs.economy",
    "nadir.cogs.social",
    "nadir.cogs.suggestions",
    "nadir.cogs.tools",
    "nadir.cogs.owner",
)


class NadirBot(commands.Bot):
    def __init__(self, config: Config):
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        intents.presences = config.presences

        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            help_command=None,
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False),
            activity=discord.Activity(type=discord.ActivityType.watching, name="Underworld/Sky · /help"),
        )
        self.config = config
        self.settings = Settings(config)
        self.started_at = dt.datetime.now(dt.timezone.utc)
        self._synced = False
        self._web = None
        brand.configure(config.brand_icon_url, config.brand_banner_url)

    async def setup_hook(self) -> None:
        for ext in EXTENSIONS:
            await self.load_extension(ext)
            log.info("módulo cargado: %s", ext.rsplit(".", 1)[-1])

        if self.config.guild_id:
            guild = discord.Object(id=self.config.guild_id)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            # Limpia los comandos globales viejos para que no salgan duplicados.
            self.tree.clear_commands(guild=None)
            await self.tree.sync()
        else:
            synced = await self.tree.sync()
        log.info("%d comandos sincronizados", len(synced))

        if self.config.port:
            self._web = await keepalive.start(self, self.config.port)

    async def on_ready(self) -> None:
        if not brand.icon_url() and self.user and self.user.display_avatar:
            brand.configure(self.user.display_avatar.url, brand.banner_url())
        log.info("conectado como %s (%s) en %d servidor(es)", self.user, self.user.id, len(self.guilds))

    async def close(self) -> None:
        if self._web:
            await self._web.cleanup()
        await super().close()
