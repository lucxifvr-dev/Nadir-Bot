# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Comandos ligeros: dados, moneda, elegir, oráculo, hash, base64, contraseña."""
from __future__ import annotations

import base64
import binascii
import hashlib
import random
import re
import secrets
import string

import discord
from discord import app_commands
from discord.ext import commands

from .. import brand

DICE = re.compile(r"^(\d{0,2})d(\d{1,4})([+-]\d{1,4})?$", re.I)

ORACLE = [
    "Afirmativo.", "Los registros dicen que sí.", "Sin duda.", "Todo apunta a que sí.",
    "Señal débil. Pregunta otra vez.", "Datos insuficientes.", "No puedo predecirlo ahora.",
    "Mejor no te lo digo todavía.",
    "Negativo.", "Mis fuentes dicen que no.", "Muy improbable.", "Ni lo sueñes.",
]


class Fun(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="roll", description="Tira dados: 1d20, 3d6+2…")
    @app_commands.describe(dados="Notación NdM±K (por defecto 1d6)")
    async def roll(self, interaction: discord.Interaction, dados: str = "1d6"):
        m = DICE.match(dados.replace(" ", ""))
        if not m:
            await interaction.response.send_message(embed=brand.error("Usa notación tipo `2d6` o `1d20+3`.", module="roll"), ephemeral=True)
            return
        count, sides, mod = int(m[1] or 1), int(m[2]), int(m[3] or 0)
        if not (1 <= count <= 50 and 2 <= sides <= 1000):
            await interaction.response.send_message(embed=brand.error("Entre 1 y 50 dados de 2 a 1000 caras.", module="roll"), ephemeral=True)
            return
        rolls = [random.randint(1, sides) for _ in range(count)]
        total = sum(rolls) + mod
        detail = " + ".join(map(str, rolls)) + (f" {'+' if mod >= 0 else '-'} {abs(mod)}" if mod else "")
        e = brand.embed(description=f"`{dados}` → **{total}**\n-# {detail}", module="roll")
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="coinflip", description="Cara o cruz")
    async def coinflip(self, interaction: discord.Interaction):
        side = random.choice(("cara", "cruz"))
        await interaction.response.send_message(embed=brand.embed(description=f"`0x{random.getrandbits(16):04x}` → **{side}**", module="coinflip"))

    @app_commands.command(name="choose", description="Elijo por ti entre varias opciones")
    @app_commands.describe(opciones="Separadas por |  (ej: pizza | sushi | tacos)")
    async def choose(self, interaction: discord.Interaction, opciones: str):
        items = [o.strip() for o in opciones.split("|") if o.strip()]
        if len(items) < 2:
            await interaction.response.send_message(embed=brand.error("Dame al menos dos opciones separadas por `|`.", module="choose"), ephemeral=True)
            return
        await interaction.response.send_message(embed=brand.embed(description=f"> {random.choice(items)}", module="choose"))

    @app_commands.command(name="oracle", description="Hazle una pregunta de sí o no al sistema")
    async def oracle(self, interaction: discord.Interaction, pregunta: app_commands.Range[str, 1, 200]):
        e = brand.embed(description=f"**{pregunta}**\n> {random.choice(ORACLE)}", module="oracle")
        await interaction.response.send_message(embed=e)
    @app_commands.command(name="ship", description="Compatibilidad entre dos personas")
    async def ship(self, interaction: discord.Interaction, a: discord.User, b: discord.User | None = None):
        b = b or interaction.user
        # determinista: la misma pareja siempre da el mismo resultado
        score = int(hashlib.sha256(f"{min(a.id, b.id)}:{max(a.id, b.id)}".encode()).hexdigest(), 16) % 101
        verdict = ("Ni en otra galaxia", "Hay trabajo por hacer", "Puede funcionar", "Buena órbita", "Alineación perfecta")[min(score // 21, 4)]
        name = a.display_name[: len(a.display_name) // 2] + b.display_name[len(b.display_name) // 2:]
        e = brand.embed(description=f"{a.mention} {brand.MARK} {b.mention}\n# {score}%\n`{brand.bar(score, 100, 20)}`\n-# {verdict} · *{name}*", module="ship")
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="rate", description="Le pongo nota a lo que sea")
    async def rate(self, interaction: discord.Interaction, cosa: app_commands.Range[str, 1, 100]):
        score = int(hashlib.sha256(cosa.lower().strip().encode()).hexdigest(), 16) % 11
        await interaction.response.send_message(embed=brand.embed(description=f"**{cosa}**\n# {score}/10", module="nota"))

    @app_commands.command(name="reverse", description="Da la vuelta a un texto")
    async def reverse(self, interaction: discord.Interaction, texto: app_commands.Range[str, 1, 1000]):
        await interaction.response.send_message(embed=brand.embed(description=texto[::-1], module="texto"))

    # ── herramientas de dev ──────────────────────────────────────
    tools = app_commands.Group(name="dev", description="Herramientas rápidas para programadores")

    @tools.command(name="hash", description="Calcula el hash de un texto")
    @app_commands.choices(algoritmo=[app_commands.Choice(name=a, value=a) for a in ("md5", "sha1", "sha256", "sha512")])
    async def hash(self, interaction: discord.Interaction, texto: app_commands.Range[str, 1, 1500], algoritmo: str = "sha256"):
        digest = hashlib.new(algoritmo, texto.encode()).hexdigest()
        await interaction.response.send_message(embed=brand.embed(description=f"`{algoritmo}`\n```\n{digest}\n```", module="dev"), ephemeral=True)

    @tools.command(name="base64", description="Codifica o decodifica base64")
    @app_commands.choices(modo=[app_commands.Choice(name="codificar", value="enc"), app_commands.Choice(name="decodificar", value="dec")])
    async def b64(self, interaction: discord.Interaction, modo: str, texto: app_commands.Range[str, 1, 1500]):
        try:
            out = base64.b64encode(texto.encode()).decode() if modo == "enc" else base64.b64decode(texto, validate=True).decode()
        except (binascii.Error, UnicodeDecodeError):
            await interaction.response.send_message(embed=brand.error("Eso no es base64 válido.", module="dev"), ephemeral=True)
            return
        await interaction.response.send_message(embed=brand.embed(description=f"```\n{out[:1900]}\n```", module="dev"), ephemeral=True)

    @tools.command(name="password", description="Genera una contraseña segura (solo la ves tú)")
    async def password(self, interaction: discord.Interaction, longitud: app_commands.Range[int, 8, 128] = 24,
                       simbolos: bool = True):
        alphabet = string.ascii_letters + string.digits + ("!@#$%^&*-_=+?" if simbolos else "")
        pwd = "".join(secrets.choice(alphabet) for _ in range(longitud))
        await interaction.response.send_message(embed=brand.embed(description=f"```\n{pwd}\n```-# generada con `secrets`, no se guarda", module="dev"), ephemeral=True)

    @tools.command(name="color", description="Previsualiza un color hex")
    async def color(self, interaction: discord.Interaction, hex: str):
        m = re.fullmatch(r"#?([0-9a-fA-F]{6})", hex.strip())
        if not m:
            await interaction.response.send_message(embed=brand.error("Formato `#00ff41`.", module="dev"), ephemeral=True)
            return
        value = int(m[1], 16)
        r, g, b = value >> 16, (value >> 8) & 255, value & 255
        e = brand.embed(description=brand.kv([("hex", f"#{m[1].lower()}"), ("rgb", f"{r}, {g}, {b}"), ("int", value)]),
                        module="dev", color=value)
        e.set_thumbnail(url=f"https://singlecolorimage.com/get/{m[1].lower()}/100x100")
        await interaction.response.send_message(embed=e)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Fun(bot))
