# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ejecuta TODOS los comandos contra un Discord simulado.

Para cada slash command y menú contextual:
  1. genera argumentos válidos según el tipo de cada opción,
  2. llama al comando con una interacción falsa,
  3. comprueba que respondió (mensaje, defer, modal o edición) sin lanzar errores,
  4. valida cada embed contra los límites reales de Discord.

Uso:  python tests/smoke.py            (incluye llamadas a GitHub/PyPI/npm)
      SMOKE_OFFLINE=1 python tests/smoke.py   (sin red)
"""
from __future__ import annotations

import asyncio
import datetime as dt
import os
import sys
import tempfile
import traceback
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["TOKEN"] = "smoke"
os.environ["OWNER_ID"] = "1001"
os.environ["GROQ_API_KEY"] = ""

# Datos en una carpeta temporal para no tocar data/
import nadir.storage as storage  # noqa: E402

storage.DATA_DIR = Path(tempfile.mkdtemp(prefix="nadir-smoke-"))

import discord  # noqa: E402
from discord import app_commands  # noqa: E402
from discord.enums import AppCommandOptionType as T  # noqa: E402
from discord.ext import tasks  # noqa: E402

from nadir import config  # noqa: E402
from nadir.bot import EXTENSIONS, NadirBot  # noqa: E402

OFFLINE = bool(os.getenv("SMOKE_OFFLINE"))
VERBOSE = bool(os.getenv("SMOKE_VERBOSE"))
NETWORK = {"github user", "github repo", "pypi", "npm", "emoji"}
NOW = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=400)


# ── objetos falsos ─────────────────────────────────────────────
def role(rid: int, name: str, position: int) -> MagicMock:
    r = MagicMock(spec=discord.Role)
    r.id, r.name, r.position = rid, name, position
    r.mention = f"<@&{rid}>"
    r.managed = False
    r.mentionable = r.hoist = False
    r.color = r.colour = discord.Colour(0xC9CCD3)
    r.permissions = discord.Permissions.none()
    r.members = []
    r.created_at = NOW
    r.display_icon = None
    r.is_default.return_value = name == "@everyone"
    r.__lt__ = lambda self, o: self.position < o.position
    r.__le__ = lambda self, o: self.position <= o.position
    r.__gt__ = lambda self, o: self.position > o.position
    r.__ge__ = lambda self, o: self.position >= o.position
    return r


EVERYONE = role(1, "@everyone", 0)
LOW = role(10, "Miembro", 1)
HIGH = role(20, "Nadir", 50)


def member(uid: int, name: str, top: MagicMock, bot: bool = False) -> MagicMock:
    m = MagicMock(spec=discord.Member)
    m.id, m.name, m.display_name, m.global_name = uid, name, name.title(), name
    m.mention = f"<@{uid}>"
    m.bot = bot
    m.roles = [EVERYONE, top]
    m.top_role = top
    m.color = m.colour = discord.Colour(0)
    m.guild_permissions = discord.Permissions.all()
    m.display_avatar = MagicMock(url=f"https://cdn.discordapp.com/embed/avatars/{uid % 5}.png")
    m.display_avatar.with_size.return_value = m.display_avatar
    m.avatar = m.display_avatar
    m.banner = None
    m.created_at, m.joined_at, m.premium_since = NOW, NOW, None
    m.status = discord.Status.online
    for meth in ("add_roles", "remove_roles", "timeout", "kick", "ban", "edit", "send"):
        setattr(m, meth, AsyncMock())
    return m


OWNER = member(1001, "lucxifvr", HIGH)
OTHER = member(1002, "invitado", LOW)
BOTM = member(1003, "nadir", HIGH, bot=True)
BOTM.top_role = role(30, "Nadir bot", 100)


def text_channel(cid: int, name: str) -> MagicMock:
    c = MagicMock(spec=discord.TextChannel)
    c.id, c.name, c.mention = cid, name, f"<#{cid}>"
    c.type = discord.ChannelType.text
    c.topic, c.nsfw, c.slowmode_delay = None, False, 0
    c.category = None
    c.created_at = NOW
    c.jump_url = f"https://discord.com/channels/1/{cid}"
    sent = MagicMock(spec=discord.Message)
    sent.id, sent.jump_url = 9999, "https://discord.com/channels/1/2/9999"
    sent.create_thread = AsyncMock()
    c.send = AsyncMock(return_value=sent)
    c.edit = AsyncMock()
    c.set_permissions = AsyncMock()
    c.purge = AsyncMock(return_value=[1, 2, 3])
    c.overwrites_for.return_value = discord.PermissionOverwrite()

    old = MagicMock(spec=discord.Message)
    old.id, old.content, old.author = 555, "primer mensaje", OWNER
    old.created_at, old.attachments, old.embeds = NOW, [], []
    old.jump_url = "https://discord.com/channels/1/2/555"
    old.edit = AsyncMock()
    old.add_reaction = AsyncMock()

    async def history(**_kw):
        yield old

    c.history = history
    c.fetch_message = AsyncMock(return_value=old)
    c.get_partial_message.return_value = old
    return c


CHANNEL = text_channel(2, "general")
LOGS = text_channel(3, "logs")
CATEGORY = MagicMock(spec=discord.CategoryChannel)
CATEGORY.id, CATEGORY.name, CATEGORY.mention = 4, "Soporte", "<#4>"

GUILD = MagicMock(spec=discord.Guild)
GUILD.id, GUILD.name, GUILD.description = 1, "Underworld/Sky", None
GUILD.member_count = 3
GUILD.members = [OWNER, OTHER, BOTM]
GUILD.text_channels = [CHANNEL, LOGS]
GUILD.voice_channels = []
GUILD.roles = [EVERYONE, LOW, HIGH]
GUILD.me, GUILD.owner, GUILD.default_role = BOTM, OWNER, EVERYONE
GUILD.icon = GUILD.banner = None
GUILD.premium_subscription_count, GUILD.premium_tier = 2, 1
GUILD.created_at = NOW
GUILD.get_role.side_effect = lambda rid: {r.id: r for r in GUILD.roles}.get(rid)
GUILD.get_channel.side_effect = lambda cid: {2: CHANNEL, 3: LOGS, 4: CATEGORY}.get(cid)
GUILD.get_member.side_effect = lambda uid: {m.id: m for m in GUILD.members}.get(uid)
GUILD.create_text_channel = AsyncMock(return_value=text_channel(50, "ticket-invitado"))
GUILD.unban = AsyncMock()
GUILD.create_custom_emoji = AsyncMock(return_value="<:copia:1>")
for m in GUILD.members:
    m.guild = GUILD
CHANNEL.guild = LOGS.guild = GUILD

# El ticket simulado tiene topic de ticket para probar /ticket cerrar·add·remove
TICKET = text_channel(60, "ticket-invitado")
TICKET.topic = "ticket:1002 · #1"
TICKET.guild = TICKET_GUILD = GUILD
TICKET.delete = AsyncMock()

SAMPLES = {
    "duracion": "2h", "en": "10m", "fecha": "2026-12-31", "hora": "21:30", "expresion": "2^10 + sqrt(16)",
    "dados": "2d6+1", "hex": "#c9ccd3", "color": "c9ccd3", "opciones": "Python | Rust | Go",
    "emoji": "<:wave:1234567890>", "repositorio": "python/cpython", "usuario_id": "1002",
    "mensaje_id": "555", "modulo": "fun", "lado": "cara", "pregunta": "¿Funciona?",
    "idea": "Añadir un canal de proyectos destacados", "premio": "Nitro", "contenido": "https://github.com",
    "mensaje": "Hola\\nmundo", "texto": "hola mundo", "cosa": "Python", "motivo": "prueba",
}
PACKAGES = {"pypi": "requests", "npm": "react", "github user": "torvalds"}


def value_for(cmd: app_commands.Command, p: app_commands.Parameter, annotation: object):
    if p.choices:
        return p.choices[0] if "Choice" in str(annotation) else p.choices[0].value
    if p.type is T.string:
        if cmd.qualified_name in PACKAGES and p.name in ("paquete", "usuario"):
            return PACKAGES[cmd.qualified_name]
        return SAMPLES.get(p.name, "prueba de texto")
    if p.type in (T.integer, T.number):
        lo = p.min_value if p.min_value is not None else 1
        hi = p.max_value if p.max_value is not None else 100
        return int(min(max(lo, 3), hi))
    if p.type is T.boolean:
        return False
    if p.type is T.user:
        return OTHER
    if p.type is T.role:
        return LOW
    if p.type is T.channel:
        if discord.ChannelType.category in (p.channel_types or []):
            return CATEGORY
        return CHANNEL
    return None


def interaction(bot: NadirBot, channel: MagicMock = CHANNEL) -> MagicMock:
    itx = MagicMock(spec=discord.Interaction)
    itx.client = bot
    itx.user = OWNER
    itx.guild, itx.guild_id = GUILD, GUILD.id
    itx.channel, itx.channel_id = channel, channel.id
    itx.message = MagicMock(id=9999)
    done = {"v": False}

    def mark(*_a, **_kw):
        done["v"] = True

    resp = MagicMock()
    for name in ("send_message", "defer", "send_modal", "edit_message"):
        setattr(resp, name, AsyncMock(side_effect=mark))
    resp.is_done.side_effect = lambda: done["v"]
    itx.response = resp
    itx.followup = MagicMock(send=AsyncMock())
    return itx


# ── validación de lo enviado ──────────────────────────────────
def check_embed(e: discord.Embed) -> list[str]:
    errs = []
    if e.title and len(e.title) > 256:
        errs.append("título > 256")
    if e.description and len(e.description) > 4096:
        errs.append("descripción > 4096")
    if len(e.fields) > 25:
        errs.append("más de 25 campos")
    for f in e.fields:
        if not f.name or not str(f.name).strip():
            errs.append("campo sin nombre")
        if not f.value or not str(f.value).strip():
            errs.append(f"campo '{f.name}' vacío")
        if f.value and len(f.value) > 1024:
            errs.append(f"campo '{f.name}' > 1024")
    if len(e) > 6000:
        errs.append("embed > 6000 caracteres")
    if not (e.title or e.description or e.fields or e.image or e.author):
        errs.append("embed vacío")
    e.to_dict()
    return errs


def describe(call) -> str:
    args, kwargs = call
    e = kwargs.get("embed") or next((a for a in args if isinstance(a, discord.Embed)), None)
    if e:
        text = e.title or e.description or (e.fields[0].name if e.fields else "")
        return f"[{e.colour}] {text}"
    for k in ("modal", "poll"):
        if kwargs.get(k) is not None or any(type(a).__name__.endswith(k.title()) for a in args):
            return k
    return str(kwargs.get("content") or (args[0] if args else "defer"))


def collect(itx: MagicMock, *channels: MagicMock) -> tuple[bool, list[str]]:
    sent: list = []
    answered = False
    for name in ("send_message", "defer", "send_modal", "edit_message"):
        mock = getattr(itx.response, name)
        if mock.await_count:
            answered = True
            sent += mock.await_args_list
    if itx.followup.send.await_count:
        answered = True
        sent += itx.followup.send.await_args_list
    for ch in channels:
        sent += ch.send.await_args_list
        ch.send.reset_mock()
    if VERBOSE and sent:
        print("   ", describe(sent[-1]).replace(chr(10), " ")[:110])
    errs = []
    for call in sent:
        args, kwargs = call
        embeds = list(kwargs.get("embeds") or []) + ([kwargs["embed"]] if kwargs.get("embed") else [])
        embeds += [a for a in args if isinstance(a, discord.Embed)]
        for e in embeds:
            errs += check_embed(e)
        for a in list(args) + list(kwargs.values()):
            if isinstance(a, discord.ui.Modal) and len(a.children) > 5:
                errs.append("modal con más de 5 campos")
            if isinstance(a, discord.ui.View) and len(a.children) > 25:
                errs.append("vista con más de 25 componentes")
        content = kwargs.get("content") or next((a for a in args if isinstance(a, str)), None)
        if content and len(content) > 2000:
            errs.append("mensaje > 2000")
    return answered, errs


async def main() -> int:
    NadirBot.latency = property(lambda _s: 0.042)  # sin gateway la latencia es NaN
    bot = NadirBot(config.load())
    bot._connection.user = BOTM  # type: ignore[assignment]
    bot.fetch_user = AsyncMock(return_value=OTHER)  # type: ignore[method-assign]
    bot.change_presence = AsyncMock()  # type: ignore[method-assign]
    bot.tree.sync = AsyncMock(return_value=[])  # type: ignore[method-assign]
    bot.get_channel = lambda cid: {2: CHANNEL, 3: LOGS}.get(cid)  # type: ignore[method-assign]
    bot.settings.set(1, "log_channel", 3)
    bot.settings.set(1, "suggestion_channel", 2)
    for ext in EXTENSIONS:
        await bot.load_extension(ext)
    for cog in bot.cogs.values():
        for name in dir(cog):
            attr = getattr(cog, name, None)
            if isinstance(attr, tasks.Loop):
                attr.cancel()

    # algo de saldo para que /pay, /bet y /buy recorran el camino feliz
    eco = bot.get_cog("Economy")
    eco.add(1, OWNER.id, 10_000)  # type: ignore[attr-defined]

    commands_ = sorted((c for c in bot.tree.walk_commands() if isinstance(c, app_commands.Command)),
                       key=lambda c: c.qualified_name)
    menus = [m for m in bot.tree.get_commands() if isinstance(m, app_commands.ContextMenu)]
    ok, failed, skipped = 0, [], []

    # segunda pasada: comandos que dependen de lo creado en la primera
    SECOND = {"giveaway terminar", "giveaway reroll", "suggestion aprobar", "suggestion rechazar",
              "buy", "birthday list", "leaderboard", "reactionroles lista", "snipe", "warnings"}
    plan = [(1, c) for c in commands_] + [(2, c) for c in commands_ if c.qualified_name in SECOND]
    for pass_, cmd in plan:
        name = cmd.qualified_name
        if pass_ == 2:
            SAMPLES["mensaje_id"] = "9999"
            if name == "suggestion rechazar":  # aprobar ya la cerró; reabrimos
                bot.get_cog("Suggestions").store.data["9999"]["status"] = "open"  # type: ignore[union-attr]
            if name == "leaderboard":
                bot.get_cog("Levels")._guild(1)[str(OWNER.id)] = 4200  # type: ignore[union-attr]
            if name == "snipe":
                bot.get_cog("Utility").sniped[2] = CHANNEL.fetch_message.return_value  # type: ignore[union-attr]
            if name == "buy":
                eco.store.data["1"]["shop"][str(LOW.id)] = 500  # type: ignore[attr-defined]
                OWNER.roles = [EVERYONE, HIGH]
        if OFFLINE and name in NETWORK:
            skipped.append(name)
            continue
        if VERBOSE:
            print(f"/{name}" + ("  (2ª pasada)" if pass_ == 2 else ""))
        channel = TICKET if name.startswith("ticket ") and name != "ticket panel" else CHANNEL
        itx = interaction(bot, channel)
        annotations = getattr(cmd.callback, "__annotations__", {})
        try:
            kwargs = {p.name: value_for(cmd, p, annotations.get(p.name)) for p in cmd.parameters}
            if name == "ticket cerrar":
                import nadir.cogs.tickets as tk
                tk.asyncio = MagicMock(sleep=AsyncMock())  # no esperar los 5 s
            await asyncio.wait_for(cmd.callback(cmd.binding, itx, **kwargs), timeout=20)  # type: ignore[arg-type]
            answered, errs = collect(itx, CHANNEL, LOGS, TICKET)
            if not answered:
                errs.append("no respondió a la interacción")
            if errs:
                failed.append((name, "; ".join(sorted(set(errs)))))
            else:
                ok += 1
        except Exception:  # noqa: BLE001
            failed.append((name, traceback.format_exc(limit=-2).strip().splitlines()[-1]))

    for menu in menus:
        target = OTHER if menu.type is discord.AppCommandType.user else CHANNEL.fetch_message.return_value
        itx = interaction(bot)
        try:
            await menu.callback(itx, target)  # type: ignore[call-arg]
            answered, errs = collect(itx, CHANNEL, LOGS)
            if not answered:
                errs.append("no respondió")
            if errs:
                failed.append((f"[menú] {menu.name}", "; ".join(errs)))
            else:
                ok += 1
        except Exception:  # noqa: BLE001
            failed.append((f"[menú] {menu.name}", traceback.format_exc(limit=-2).strip().splitlines()[-1]))

    total = len(plan) + len(menus)
    print(f"\n{ok}/{total - len(skipped)} comandos OK"
          + (f" · {len(skipped)} omitidos sin red" if skipped else ""))
    for name, err in failed:
        print(f"  FALLO  /{name}: {err}")
    await bot.close()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
