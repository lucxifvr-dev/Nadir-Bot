# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Herramientas: marcas de tiempo, calculadora, QR, primer mensaje, GitHub, PyPI, npm y citas."""
from __future__ import annotations

import ast
import datetime as dt
import math
import operator
import urllib.parse

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from .. import brand

# ── calculadora segura (sin eval) ─────────────────────────────
_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
    ast.USub: operator.neg, ast.UAdd: operator.pos,
}
_FUNCS = {
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan, "log": math.log,
    "log10": math.log10, "abs": abs, "round": round, "floor": math.floor, "ceil": math.ceil,
}
_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau}


def safe_eval(expr: str) -> float:
    def ev(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.Name) and node.id in _CONSTS:
            return _CONSTS[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 1000 or abs(left) > 1e6):
                raise ValueError("número demasiado grande")
            return _OPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.operand))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS and len(node.args) <= 2:
            return _FUNCS[node.func.id](*[ev(a) for a in node.args])
        raise ValueError("expresión no permitida")

    expr = expr.replace("^", "**").replace("×", "*").replace("÷", "/").replace(",", ".")
    if len(expr) > 200:
        raise ValueError("expresión demasiado larga")
    return ev(ast.parse(expr, mode="eval"))


def _num(n: float) -> str:
    if isinstance(n, float) and n.is_integer() and abs(n) < 1e15:
        n = int(n)
    return f"{n:,}".replace(",", " ") if isinstance(n, int) else f"{n:.10g}"


class Tools(commands.Cog):
    github = app_commands.Group(name="github", description="Consultar GitHub")

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.session: aiohttp.ClientSession | None = None
        self.quote_menu = app_commands.ContextMenu(name="Citar mensaje", callback=self._quote)
        self.context_menus = [self.quote_menu]

    async def cog_load(self) -> None:
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15),
                                             headers={"User-Agent": "nadir-discord-bot"})
        self.bot.tree.add_command(self.quote_menu)

    async def cog_unload(self) -> None:
        self.bot.tree.remove_command(self.quote_menu.name, type=self.quote_menu.type)
        if self.session:
            await self.session.close()

    async def _get_json(self, url: str) -> dict | None:
        assert self.session is not None
        try:
            async with self.session.get(url) as r:
                return await r.json() if r.status == 200 else None
        except (aiohttp.ClientError, TimeoutError, ValueError):
            return None

    # ── comandos ────────────────────────────────────────────────
    @app_commands.command(name="calc", description="Calculadora: 2^10, sqrt(2)*pi, (3+4)/7…")
    async def calc(self, interaction: discord.Interaction, expresion: app_commands.Range[str, 1, 200]):
        try:
            result = safe_eval(expresion)
        except ZeroDivisionError:
            await interaction.response.send_message(embed=brand.error("División entre cero."), ephemeral=True)
            return
        except (ValueError, SyntaxError, TypeError, OverflowError) as exc:
            await interaction.response.send_message(embed=brand.error(f"No puedo calcular eso: {exc}."), ephemeral=True)
            return
        await interaction.response.send_message(embed=brand.embed(description=f"-# {expresion}\n# {_num(result)}", module="calc"))

    @app_commands.command(name="timestamp", description="Genera una marca de tiempo que cada uno ve en su zona horaria")
    @app_commands.describe(fecha="AAAA-MM-DD", hora="HH:MM", utc="Tu desfase respecto a UTC, p. ej. -5 o 1")
    async def timestamp(self, interaction: discord.Interaction, fecha: str, hora: str = "00:00",
                        utc: app_commands.Range[int, -12, 14] = 0):
        try:
            naive = dt.datetime.strptime(f"{fecha} {hora}", "%Y-%m-%d %H:%M")
        except ValueError:
            await interaction.response.send_message(embed=brand.error("Formato: fecha `2026-12-31`, hora `21:30`."), ephemeral=True)
            return
        ts = int(naive.replace(tzinfo=dt.timezone(dt.timedelta(hours=utc))).timestamp())
        lines = [f"<t:{ts}:{s}>  `<t:{ts}:{s}>`" for s in ("F", "f", "D", "t", "R")]
        await interaction.response.send_message(embed=brand.embed(title="Marca de tiempo", description="\n".join(lines), module="tiempo"), ephemeral=True)

    @app_commands.command(name="qr", description="Genera un código QR")
    async def qr(self, interaction: discord.Interaction, contenido: app_commands.Range[str, 1, 900]):
        data = urllib.parse.quote(contenido, safe="")
        url = f"https://api.qrserver.com/v1/create-qr-code/?size=480x480&margin=16&color=0-0-0&bgcolor=230-232-236&data={data}"
        e = brand.embed(description=f"-# {discord.utils.escape_markdown(contenido[:200])}", module="qr")
        e.set_image(url=url)
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="firstmessage", description="Enlace al primer mensaje del canal")
    @app_commands.guild_only()
    async def firstmessage(self, interaction: discord.Interaction):
        channel = interaction.channel
        assert isinstance(channel, (discord.TextChannel, discord.Thread, discord.VoiceChannel))
        await interaction.response.defer()
        first = None
        async for m in channel.history(limit=1, oldest_first=True):
            first = m
        if not first:
            await interaction.followup.send(embed=brand.warn("Este canal está vacío."))
            return
        e = brand.embed(description=(first.content[:300] or "-# sin texto") + f"\n\n[Ir al mensaje]({first.jump_url})", module="historia")
        e.set_author(name=first.author.display_name, icon_url=first.author.display_avatar.url)
        e.timestamp = first.created_at
        await interaction.followup.send(embed=e)

    @github.command(name="user", description="Perfil público de GitHub")
    async def gh_user(self, interaction: discord.Interaction, usuario: app_commands.Range[str, 1, 39]):
        await interaction.response.defer()
        u = await self._get_json(f"https://api.github.com/users/{urllib.parse.quote(usuario)}")
        if not u:
            await interaction.followup.send(embed=brand.error("No existe ese usuario."))
            return
        e = brand.embed(title=u.get("name") or u["login"], description=u.get("bio") or None, module="github")
        e.url = u["html_url"]
        e.set_thumbnail(url=u["avatar_url"])
        e.add_field(name="Datos", value=brand.kv([
            ("repos públicos", u["public_repos"]), ("seguidores", u["followers"]), ("siguiendo", u["following"]),
        ]), inline=True)
        extra = [(k, u[f]) for k, f in (("ubicación", "location"), ("empresa", "company"), ("web", "blog")) if u.get(f)]
        if extra:
            e.add_field(name="Más", value=brand.kv(extra), inline=True)
        e.add_field(name="En GitHub desde", value=discord.utils.format_dt(dt.datetime.fromisoformat(u["created_at"].replace("Z", "+00:00")), "D"), inline=False)
        await interaction.followup.send(embed=e)

    @github.command(name="repo", description="Información de un repositorio (usuario/repo)")
    async def gh_repo(self, interaction: discord.Interaction, repositorio: app_commands.Range[str, 3, 140]):
        if repositorio.count("/") != 1:
            await interaction.response.send_message(embed=brand.error("Formato `usuario/repo`."), ephemeral=True)
            return
        await interaction.response.defer()
        r = await self._get_json(f"https://api.github.com/repos/{repositorio.strip()}")
        if not r:
            await interaction.followup.send(embed=brand.error("No encontré ese repositorio."))
            return
        e = brand.embed(title=r["full_name"], description=r.get("description") or None, module="github")
        e.url = r["html_url"]
        e.set_thumbnail(url=r["owner"]["avatar_url"])
        e.add_field(name="Datos", value=brand.kv([
            ("estrellas", r["stargazers_count"]), ("forks", r["forks_count"]), ("issues abiertos", r["open_issues_count"]),
            ("lenguaje", r.get("language") or "—"), ("licencia", (r.get("license") or {}).get("spdx_id") or "—"),
        ]), inline=False)
        e.add_field(name="Último push", value=discord.utils.format_dt(dt.datetime.fromisoformat(r["pushed_at"].replace("Z", "+00:00")), "R"), inline=False)
        await interaction.followup.send(embed=e)

    @app_commands.command(name="pypi", description="Paquete de Python en PyPI")
    async def pypi(self, interaction: discord.Interaction, paquete: app_commands.Range[str, 1, 100]):
        await interaction.response.defer()
        data = await self._get_json(f"https://pypi.org/pypi/{urllib.parse.quote(paquete)}/json")
        if not data:
            await interaction.followup.send(embed=brand.error("No existe ese paquete."))
            return
        info = data["info"]
        e = brand.embed(title=f"{info['name']} {info['version']}", description=info.get("summary") or None, module="pypi")
        e.url = info.get("package_url") or f"https://pypi.org/project/{paquete}/"
        e.add_field(name="Datos", value=brand.kv([
            ("autor", info.get("author") or "—"), ("licencia", (info.get("license") or "—")[:40]),
            ("python", info.get("requires_python") or "—"),
        ]), inline=False)
        e.add_field(name="Instalar", value=f"```\npip install {info['name']}\n```", inline=False)
        await interaction.followup.send(embed=e)

    @app_commands.command(name="npm", description="Paquete de JavaScript en npm")
    async def npm(self, interaction: discord.Interaction, paquete: app_commands.Range[str, 1, 214]):
        await interaction.response.defer()
        data = await self._get_json(f"https://registry.npmjs.org/{urllib.parse.quote(paquete, safe='@')}/latest")
        if not data:
            await interaction.followup.send(embed=brand.error("No existe ese paquete."))
            return
        e = brand.embed(title=f"{data['name']} {data['version']}", description=data.get("description") or None, module="npm")
        e.url = f"https://www.npmjs.com/package/{data['name']}"
        e.add_field(name="Datos", value=brand.kv([
            ("licencia", data.get("license") or "—"),
            ("dependencias", len(data.get("dependencies") or {})),
        ]), inline=False)
        e.add_field(name="Instalar", value=f"```\nnpm i {data['name']}\n```", inline=False)
        await interaction.followup.send(embed=e)

    async def _quote(self, interaction: discord.Interaction, message: discord.Message):
        if not message.content and not message.attachments:
            await interaction.response.send_message(embed=brand.warn("Ese mensaje no tiene texto que citar."), ephemeral=True)
            return
        e = discord.Embed(description=f"*{message.content[:3800]}*" if message.content else None, color=brand.MUTED)
        e.set_author(name=message.author.display_name, icon_url=message.author.display_avatar.url)
        img = next((a.url for a in message.attachments if (a.content_type or "").startswith("image/")), None)
        if img:
            e.set_image(url=img)
        e.add_field(name="​", value=f"-# [{discord.utils.format_dt(message.created_at, 'D')}]({message.jump_url})", inline=False)
        await interaction.response.send_message(embed=e)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Tools(bot))
