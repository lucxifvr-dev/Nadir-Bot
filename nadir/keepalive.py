# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Servidor HTTP mínimo para hostings que piden un puerto abierto (Render, Railway…).

Corre dentro del mismo event loop que el bot; no hace falta Flask ni hilos.
"""
from __future__ import annotations

from aiohttp import web


async def start(bot, port: int) -> web.AppRunner:
    async def index(_request: web.Request) -> web.Response:
        return web.json_response(
            {
                "status": "online" if bot.is_ready() else "starting",
                "latency_ms": round(bot.latency * 1000) if bot.is_ready() else None,
                "guilds": len(bot.guilds),
            }
        )

    app = web.Application()
    app.router.add_get("/", index)
    app.router.add_get("/health", index)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", port).start()
    print(f"[keepalive] escuchando en :{port}")
    return runner
