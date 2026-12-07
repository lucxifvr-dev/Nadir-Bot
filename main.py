# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Punto de entrada: python main.py"""
from __future__ import annotations

import logging

import discord

from nadir import config
from nadir.bot import NadirBot


def main() -> None:
    cfg = config.load()
    bot = NadirBot(cfg)
    try:
        bot.run(cfg.token, log_level=logging.INFO, root_logger=True)
    except discord.LoginFailure:
        raise SystemExit("[nadir] TOKEN inválido. Genera uno nuevo en el Developer Portal.")
    except discord.PrivilegedIntentsRequired:
        raise SystemExit(
            "[nadir] Faltan intents privilegiados. En el Developer Portal > Bot activa "
            "SERVER MEMBERS INTENT y MESSAGE CONTENT INTENT "
            "(y PRESENCE INTENT si pusiste ENABLE_PRESENCES=true)."
        )


if __name__ == "__main__":
    main()
