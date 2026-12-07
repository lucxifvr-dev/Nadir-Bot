# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ajustes por servidor, editables con /config.

Si un servidor no ha configurado algo, se usa el valor del .env (útil para
quien solo tiene un servidor y prefiere no tocar nada desde Discord).
"""
from __future__ import annotations

from typing import Any

from .config import Config
from .storage import JsonStore

DEFAULTS: dict[str, Any] = {
    "welcome_channel": None,
    "welcome_message": "Bienvenido a **{server}**, {user}. Lee las normas, elige tus roles y preséntate.",
    "log_channel": None,
    "autorole": None,
    "ai_channel": None,
    "levels_enabled": True,
    "level_channel": None,       # None = el mismo canal donde subió
    "level_roles": {},           # {"5": role_id}
    "starboard_channel": None,
    "starboard_threshold": 3,
    "ticket_category": None,
    "ticket_staff_role": None,
    "automod": {"invites": False, "links": False, "mentions": 0, "spam": False},
    "automod_exempt_role": None,
    "birthday_channel": None,
    "suggestion_channel": None,
    "report_channel": None,
}

ENV_FALLBACK = {
    "welcome_channel": "welcome_channel_id",
    "log_channel": "log_channel_id",
    "autorole": "autorole_id",
    "ai_channel": "ai_channel_id",
}


class Settings:
    def __init__(self, config: Config):
        self.config = config
        self.store = JsonStore("guilds.json", {})

    def _guild(self, guild_id: int) -> dict:
        return self.store.data.setdefault(str(guild_id), {})

    def get(self, guild_id: int | None, key: str) -> Any:
        if guild_id is not None:
            value = self.store.data.get(str(guild_id), {}).get(key)
            if value is not None:
                return value
        if key in ENV_FALLBACK:
            return getattr(self.config, ENV_FALLBACK[key])
        default = DEFAULTS[key]
        return default.copy() if isinstance(default, dict) else default

    def set(self, guild_id: int, key: str, value: Any) -> None:
        if value is None:
            self._guild(guild_id).pop(key, None)
        else:
            self._guild(guild_id)[key] = value
        self.store.save()

    def reset(self, guild_id: int) -> None:
        self.store.data.pop(str(guild_id), None)
        self.store.save()
