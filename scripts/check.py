# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Comprueba sin conectarse a Discord que todos los módulos cargan y que
cada comando genera un payload válido. Lo usa la CI."""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("TOKEN", "ci")
os.environ.setdefault("OWNER_ID", "1")

from discord.ext import tasks  # noqa: E402

from nadir import config  # noqa: E402
from nadir.bot import EXTENSIONS, NadirBot  # noqa: E402


async def main() -> None:
    bot = NadirBot(config.load())
    for ext in EXTENSIONS:
        await bot.load_extension(ext)
    for cog in bot.cogs.values():  # para los bucles de fondo
        for name in dir(cog):
            attr = getattr(cog, name, None)
            if isinstance(attr, tasks.Loop):
                attr.cancel()
    commands = bot.tree.get_commands()
    for cmd in commands:
        cmd.to_dict(bot.tree)
    total = len(list(bot.tree.walk_commands()))
    print(f"{len(EXTENSIONS)} módulos · {len(commands)} comandos · {total} con subcomandos")
    assert len(commands) <= 100, "Discord admite como máximo 100 comandos de primer nivel"
    await bot.close()


if __name__ == "__main__":
    asyncio.run(main())
