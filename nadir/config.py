# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Carga y valida la configuración desde el entorno (.env)."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _int(name: str, *, required: bool = False) -> int | None:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        if required:
            sys.exit(f"[config] Falta la variable obligatoria {name} en .env")
        return None
    try:
        return int(raw)
    except ValueError:
        sys.exit(f"[config] {name} debe ser un número (ID de Discord), recibido: {raw!r}")


def _bool(name: str, default: bool = False) -> bool:
    raw = (os.getenv(name) or "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "si", "sí", "on"}


@dataclass(frozen=True)
class Config:
    token: str
    owner_id: int
    guild_id: int | None

    ai_channel_id: int | None
    groq_api_key: str | None
    groq_model: str

    welcome_channel_id: int | None
    log_channel_id: int | None
    autorole_id: int | None

    brand_icon_url: str | None
    brand_banner_url: str | None
    website_url: str

    presences: bool
    port: int | None


def load() -> Config:
    token = (os.getenv("TOKEN") or "").strip()
    if not token:
        sys.exit("[config] Falta TOKEN en .env. Copia .env.example a .env y rellénalo.")

    port = _int("PORT")
    return Config(
        token=token,
        owner_id=_int("OWNER_ID", required=True),  # type: ignore[arg-type]
        guild_id=_int("GUILD_ID"),
        ai_channel_id=_int("AI_CANAL_ID"),
        groq_api_key=(os.getenv("GROQ_API_KEY") or "").strip() or None,
        groq_model=(os.getenv("GROQ_MODEL") or "llama-3.3-70b-versatile").strip(),
        welcome_channel_id=_int("WELCOME_CHANNEL_ID"),
        log_channel_id=_int("LOG_CHANNEL_ID"),
        autorole_id=_int("AUTOROLE_ID"),
        brand_icon_url=(os.getenv("BRAND_ICON_URL") or "").strip() or None,
        brand_banner_url=(os.getenv("BRAND_BANNER_URL") or "").strip() or None,
        website_url=(os.getenv("WEBSITE_URL") or "https://lucxifvr-dev.github.io/").strip(),
        presences=_bool("ENABLE_PRESENCES", default=False),
        port=port,
    )
