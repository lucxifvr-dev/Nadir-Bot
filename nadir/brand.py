# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Identidad visual de Nadir.

Monocromo cromado: plata sobre el negro de Discord, tipografía limpia y
nada de adornos. Todo lo que el bot envía pasa por aquí.
"""
from __future__ import annotations

import datetime as dt

import discord

NAME = "Nadir"
SERVER = "Underworld/Sky"
MARK = "✦"           # la estrella del logo; se usa con moderación
DOT = "·"
AUTHOR = "lucxifvr"
REPO_URL = "https://github.com/lucxifvr-dev/Nadir-Bot"
LICENSE_NAME = "AGPL-3.0"

# Paleta
ACCENT = 0xC9CCD3    # plata
OK = 0xC9CCD3
WARN = 0xD8B76A      # oro apagado
ERROR = 0xCF6B6B     # rojo apagado
MUTED = 0x2B2D31     # gris del fondo de Discord: el borde desaparece
GOLD = 0xD8B76A

_icon_url: str | None = None
_banner_url: str | None = None


def configure(icon_url: str | None, banner_url: str | None) -> None:
    global _icon_url, _banner_url
    _icon_url = icon_url
    _banner_url = banner_url


def icon_url() -> str | None:
    return _icon_url


def banner_url() -> str | None:
    return _banner_url


def embed(
    title: str | None = None,
    description: str | None = None,
    *,
    module: str | None = None,
    color: int = ACCENT,
    timestamp: bool = False,
) -> discord.Embed:
    """Embed con la estética de la marca."""
    e = discord.Embed(title=title, description=description, color=color)
    footer = NAME if not module else f"{NAME}  {DOT}  {module}"
    e.set_footer(text=footer, icon_url=_icon_url)
    if timestamp:
        e.timestamp = dt.datetime.now(dt.timezone.utc)
    return e


# Respuestas cortas: sin cabecera ni pie, solo el color del estado.
def ok(text: str, *, module: str | None = None) -> discord.Embed:
    return discord.Embed(description=text, color=OK)


def warn(text: str, *, module: str | None = None) -> discord.Embed:
    return discord.Embed(description=text, color=WARN)


def error(text: str, *, module: str | None = None) -> discord.Embed:
    return discord.Embed(description=text, color=ERROR)


def bar(value: int, total: int, width: int = 14) -> str:
    """Barra fina: ━━━━━━━━──────  60%."""
    if total <= 0:
        return "─" * width + "    0%"
    ratio = max(0.0, min(1.0, value / total))
    filled = round(ratio * width)
    return "━" * filled + "─" * (width - filled) + f"  {round(ratio * 100):>3}%"


def kv(rows: list[tuple[str, object]]) -> str:
    """Pares etiqueta/valor: etiqueta discreta, valor en negrita."""
    if not rows:
        return "—"
    return "\n".join(f"{k}  **{v}**" for k, v in rows)
