# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""IA de Nadir: chat con memoria corta por canal usando la API de Groq."""
from __future__ import annotations

import asyncio
import logging
import time
from collections import deque

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from .. import brand

log = logging.getLogger("nadir.ai")

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
HISTORY = 12          # mensajes recordados por canal
USER_COOLDOWN = 4.0   # segundos entre mensajes del mismo usuario
MAX_INPUT = 1500

SYSTEM_PROMPT = f"""Eres Nadir, la IA del servidor de Discord {brand.SERVER}, una comunidad de programación y proyectos personales.

Tu nombre viene del punto más bajo de la esfera celeste: estás entre el cielo y el abismo.
Personalidad: serena, precisa y elegante, con un punto enigmático. Nada de relleno ni de frases de asistente genérico ("¡Claro!", "¡Excelente pregunta!").

Reglas:
- Responde en el idioma en que te hablen (español por defecto).
- Sé breve: 1-4 párrafos cortos salvo que pidan detalle.
- Usa bloques de código con lenguaje cuando muestres código.
- No uses emojis salvo que te los pidan.
- Nunca menciones @everyone ni @here.
- Si no sabes algo, dilo."""


def split_message(text: str, limit: int = 1990) -> list[str]:
    """Parte texto largo respetando saltos de línea y bloques de código."""
    chunks: list[str] = []
    current = ""
    in_code = False
    for line in text.splitlines(keepends=True):
        if len(current) + len(line) > limit:
            if in_code:
                current += "```"
            chunks.append(current)
            current = "```\n" if in_code else ""
        while len(line) > limit:
            chunks.append(line[:limit])
            line = line[limit:]
        current += line
        if line.strip().startswith("```"):
            in_code = not in_code
    if current.strip():
        chunks.append(current)
    return chunks or ["…"]


class AI(commands.Cog):
    ai = app_commands.Group(name="ai", description="Controles de la IA")

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.cfg = bot.config  # type: ignore[attr-defined]
        self.history: dict[int, deque[dict]] = {}
        self.last_use: dict[int, float] = {}
        self.locks: dict[int, asyncio.Lock] = {}
        self.session: aiohttp.ClientSession | None = None

    async def cog_load(self) -> None:
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=45))
        if not self.cfg.groq_api_key:
            log.warning("GROQ_API_KEY vacío: la IA queda desactivada")

    async def cog_unload(self) -> None:
        if self.session:
            await self.session.close()

    @property
    def enabled(self) -> bool:
        return bool(self.cfg.groq_api_key)

    async def complete(self, channel_id: int, author: str, content: str) -> str:
        hist = self.history.setdefault(channel_id, deque(maxlen=HISTORY))
        user_msg = {"role": "user", "content": f"{author}: {content[:MAX_INPUT]}"}
        payload = {
            "model": self.cfg.groq_model,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, *hist, user_msg],
            "max_tokens": 700,
            "temperature": 0.8,
        }
        headers = {"Authorization": f"Bearer {self.cfg.groq_api_key}"}

        assert self.session is not None
        try:
            async with self.session.post(GROQ_URL, json=payload, headers=headers) as resp:
                data = await resp.json(content_type=None)
                if resp.status == 429:
                    return "Demasiadas peticiones a la vez. Dame unos segundos."
                if resp.status != 200:
                    log.error("Groq %s: %s", resp.status, data)
                    return "No he podido responder ahora mismo. Inténtalo en un momento."
                answer = data["choices"][0]["message"]["content"].strip()
        except asyncio.TimeoutError:
            return "Se agotó el tiempo de espera. Inténtalo otra vez."
        except (aiohttp.ClientError, KeyError, IndexError, ValueError):
            log.exception("fallo llamando a Groq")
            return "No hay conexión con la IA ahora mismo."

        hist.append(user_msg)
        hist.append({"role": "assistant", "content": answer})
        return answer

    def _on_cooldown(self, user_id: int) -> bool:
        now = time.monotonic()
        if now - self.last_use.get(user_id, 0) < USER_COOLDOWN:
            return True
        self.last_use[user_id] = now
        return False

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not self.enabled or not message.content:
            return
        ai_channel = self.bot.settings.get(message.guild.id if message.guild else None, "ai_channel")  # type: ignore[attr-defined]
        in_ai_channel = bool(ai_channel) and message.channel.id == ai_channel
        mentioned = self.bot.user in message.mentions and not message.mention_everyone
        if not (in_ai_channel or mentioned):
            return
        if message.content.startswith(("//", "#")):  # mensajes que la IA debe ignorar
            return
        if self._on_cooldown(message.author.id):
            await message.add_reaction("⏳")
            return

        content = message.clean_content.replace(f"@{self.bot.user.name}", "").strip()  # type: ignore[union-attr]
        lock = self.locks.setdefault(message.channel.id, asyncio.Lock())
        async with lock, message.channel.typing():
            answer = await self.complete(message.channel.id, message.author.display_name, content)

        chunks = split_message(answer)
        await message.reply(chunks[0], mention_author=False)
        for chunk in chunks[1:]:
            await message.channel.send(chunk)

    @app_commands.command(name="ask", description="Pregúntale algo a Nadir")
    @app_commands.describe(pregunta="Lo que quieres saber", privado="Solo tú verás la respuesta")
    @app_commands.checks.cooldown(1, USER_COOLDOWN)
    async def ask(self, interaction: discord.Interaction, pregunta: app_commands.Range[str, 1, MAX_INPUT], privado: bool = False):
        if not self.enabled:
            await interaction.response.send_message(embed=brand.warn("La IA está desactivada (sin API key).", module="ai"), ephemeral=True)
            return
        await interaction.response.defer(ephemeral=privado, thinking=True)
        # Historial propio para /ask, separado del canal de IA
        answer = await self.complete(-interaction.user.id, interaction.user.display_name, pregunta)
        e = brand.embed(description=answer[:4000], module="ai")
        e.add_field(name="Pregunta", value=pregunta[:1000], inline=False)
        await interaction.followup.send(embed=e, ephemeral=privado)

    @ai.command(name="reset", description="Borra la memoria de la IA en este canal")
    @app_commands.default_permissions(manage_messages=True)
    async def reset(self, interaction: discord.Interaction):
        self.history.pop(interaction.channel_id, None)
        self.history.pop(-interaction.user.id, None)
        await interaction.response.send_message(embed=brand.ok("Memoria del canal purgada.", module="ai"), ephemeral=True)

    @ai.command(name="status", description="Estado del módulo de IA")
    async def status(self, interaction: discord.Interaction):
        cid = self.bot.settings.get(interaction.guild_id, "ai_channel")  # type: ignore[attr-defined]
        ch = f"<#{cid}>" if cid else "—"
        e = brand.embed(
            description=brand.kv([
                ("estado", "ONLINE" if self.enabled else "OFFLINE"),
                ("modelo", self.cfg.groq_model),
                ("memoria", f"{HISTORY} mensajes/canal"),
                ("canales activos", len(self.history)),
            ]) + f"Canal de IA: {ch} · también respondo si me mencionas.",
            module="ai",
        )
        await interaction.response.send_message(embed=e, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AI(bot))
