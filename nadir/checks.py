# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Comprobaciones de permisos reutilizables para slash commands."""
from __future__ import annotations

import discord
from discord import app_commands


class NotOwner(app_commands.CheckFailure):
    pass


def owner_only():
    async def predicate(interaction: discord.Interaction) -> bool:
        if interaction.user.id != interaction.client.config.owner_id:  # type: ignore[attr-defined]
            raise NotOwner()
        return True

    return app_commands.check(predicate)
