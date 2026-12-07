# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Utilidades: encuestas, recordatorios, AFK, snipe, info de roles/canales, emojis."""
from __future__ import annotations

import datetime as dt
import re
import time

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks

from .. import brand
from ..storage import JsonStore

DURATION = re.compile(r"(\d+)\s*([smhdw])", re.I)
UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
CUSTOM_EMOJI = re.compile(r"<(a?):(\w{2,32}):(\d+)>")


def parse_duration(text: str) -> int | None:
    """'1h30m' -> 5400. Devuelve None si no entiende nada."""
    parts = DURATION.findall(text.replace(" ", ""))
    if not parts or "".join(n + u for n, u in parts).lower() != text.replace(" ", "").lower():
        return None
    return sum(int(n) * UNITS[u.lower()] for n, u in parts)


class Utility(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.reminders = JsonStore("reminders.json", [])
        self.afk = JsonStore("afk.json", {})
        self.sniped: dict[int, discord.Message] = {}

    async def cog_load(self) -> None:
        self.reminder_loop.start()

    async def cog_unload(self) -> None:
        self.reminder_loop.cancel()

    # ── encuestas ────────────────────────────────────────────────
    @app_commands.command(name="poll", description="Crea una encuesta nativa de Discord")
    @app_commands.describe(
        pregunta="La pregunta",
        opciones="Separadas por | (máx. 10). Ej: Python | Rust | Go",
        horas="Duración en horas (1-168)",
        multiple="Permitir varias respuestas",
    )
    @app_commands.guild_only()
    async def poll(self, interaction: discord.Interaction, pregunta: app_commands.Range[str, 1, 300],
                   opciones: str, horas: app_commands.Range[int, 1, 168] = 24, multiple: bool = False):
        answers = [o.strip()[:55] for o in opciones.split("|") if o.strip()]
        if not 2 <= len(answers) <= 10:
            await interaction.response.send_message(
                embed=brand.error("Necesito entre 2 y 10 opciones separadas por `|`.", module="poll"), ephemeral=True)
            return
        poll = discord.Poll(question=pregunta, duration=dt.timedelta(hours=horas), multiple=multiple)
        for a in answers:
            poll.add_answer(text=a)
        await interaction.response.send_message(poll=poll)

    # ── recordatorios ────────────────────────────────────────────
    remind = app_commands.Group(name="remind", description="Recordatorios")

    @remind.command(name="crear", description="Te aviso dentro de un rato")
    @app_commands.describe(en="Cuándo: 10m, 2h, 1d12h…", texto="Qué recordarte")
    async def remind_create(self, interaction: discord.Interaction, en: str, texto: app_commands.Range[str, 1, 500]):
        seconds = parse_duration(en)
        if not seconds or seconds > 60 * 86400:
            await interaction.response.send_message(
                embed=brand.error("Formato no válido. Usa algo como `30m`, `2h` o `1d6h` (máx. 60 días).", module="remind"),
                ephemeral=True)
            return
        due = time.time() + seconds
        mine = [r for r in self.reminders.data if r["user"] == interaction.user.id]
        if len(mine) >= 25:
            await interaction.response.send_message(embed=brand.error("Tienes 25 recordatorios pendientes; borra alguno.", module="remind"), ephemeral=True)
            return
        self.reminders.data.append({
            "id": int(time.time() * 1000) % 10**8, "user": interaction.user.id,
            "channel": interaction.channel_id, "due": due, "text": texto,
        })
        self.reminders.save()
        when = discord.utils.format_dt(dt.datetime.fromtimestamp(due, dt.timezone.utc), "R")
        await interaction.response.send_message(embed=brand.ok(f"Te lo recuerdo {when}.", module="remind"), ephemeral=True)

    @remind.command(name="lista", description="Tus recordatorios pendientes")
    async def remind_list(self, interaction: discord.Interaction):
        mine = sorted((r for r in self.reminders.data if r["user"] == interaction.user.id), key=lambda r: r["due"])
        if not mine:
            await interaction.response.send_message(embed=brand.warn("No tienes recordatorios.", module="remind"), ephemeral=True)
            return
        lines = [
            f"`{r['id']}` {discord.utils.format_dt(dt.datetime.fromtimestamp(r['due'], dt.timezone.utc), 'R')} — {r['text'][:80]}"
            for r in mine
        ]
        await interaction.response.send_message(embed=brand.embed("Recordatorios", "\n".join(lines), module="remind"), ephemeral=True)

    @remind.command(name="borrar", description="Cancela un recordatorio")
    @app_commands.describe(id="El número que aparece en /remind lista")
    async def remind_delete(self, interaction: discord.Interaction, id: int):
        before = len(self.reminders.data)
        self.reminders.data = [r for r in self.reminders.data if not (r["id"] == id and r["user"] == interaction.user.id)]
        if len(self.reminders.data) == before:
            await interaction.response.send_message(embed=brand.error("No encontré ese recordatorio.", module="remind"), ephemeral=True)
            return
        self.reminders.save()
        await interaction.response.send_message(embed=brand.ok("Recordatorio cancelado.", module="remind"), ephemeral=True)

    @tasks.loop(seconds=20)
    async def reminder_loop(self):
        now = time.time()
        due = [r for r in self.reminders.data if r["due"] <= now]
        if not due:
            return
        self.reminders.data = [r for r in self.reminders.data if r["due"] > now]
        self.reminders.save()
        for r in due:
            e = brand.embed("Recordatorio", r["text"], module="remind", timestamp=True)
            channel = self.bot.get_channel(r["channel"])
            try:
                if isinstance(channel, discord.abc.Messageable):
                    await channel.send(content=f"<@{r['user']}>", embed=e,
                                       allowed_mentions=discord.AllowedMentions(users=True))
                else:
                    user = await self.bot.fetch_user(r["user"])
                    await user.send(embed=e)
            except discord.HTTPException:
                pass

    @reminder_loop.before_loop
    async def _wait_ready(self):
        await self.bot.wait_until_ready()

    # ── AFK ──────────────────────────────────────────────────────
    @app_commands.command(name="afk", description="Marca que estás ausente; aviso a quien te mencione")
    async def afk_cmd(self, interaction: discord.Interaction, motivo: app_commands.Range[str, 1, 200] = "ausente"):
        self.afk.data[str(interaction.user.id)] = {"reason": motivo, "since": time.time()}
        self.afk.save()
        await interaction.response.send_message(embed=brand.ok(f"Modo AFK activo: *{motivo}*", module="afk"), ephemeral=True)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        key = str(message.author.id)
        if key in self.afk.data:
            self.afk.data.pop(key)
            self.afk.save()
            await message.channel.send(embed=brand.embed(description=f"{message.author.mention} ha vuelto.", module="afk"),
                                       delete_after=8)
        notes = []
        for user in message.mentions[:5]:
            info = self.afk.data.get(str(user.id))
            if info:
                since = discord.utils.format_dt(dt.datetime.fromtimestamp(info["since"], dt.timezone.utc), "R")
                notes.append(f"{user.display_name} está AFK desde {since}: *{info['reason']}*")
        if notes:
            await message.reply(embed=brand.embed(description="\n".join(notes), module="afk"),
                                mention_author=False, delete_after=15)

    # ── snipe ────────────────────────────────────────────────────
    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        if not message.author.bot and (message.content or message.attachments):
            self.sniped[message.channel.id] = message

    @app_commands.command(name="snipe", description="Muestra el último mensaje borrado del canal")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.guild_only()
    async def snipe(self, interaction: discord.Interaction):
        msg = self.sniped.get(interaction.channel_id)  # type: ignore[arg-type]
        if not msg:
            await interaction.response.send_message(embed=brand.warn("Nada que recuperar aquí.", module="snipe"), ephemeral=True)
            return
        e = brand.embed(description=msg.content or "*(solo adjuntos)*", module="snipe")
        e.set_author(name=msg.author.display_name, icon_url=msg.author.display_avatar.url)
        e.timestamp = msg.created_at
        await interaction.response.send_message(embed=e)

    # ── info ─────────────────────────────────────────────────────
    @app_commands.command(name="roleinfo", description="Información de un rol")
    @app_commands.guild_only()
    async def roleinfo(self, interaction: discord.Interaction, rol: discord.Role):
        key_perms = [p.replace("_", " ") for p, v in rol.permissions if v and p in {
            "administrator", "manage_guild", "manage_roles", "manage_channels", "manage_messages",
            "ban_members", "kick_members", "moderate_members", "mention_everyone"}]
        e = brand.embed(title=rol.name, module="roleinfo", color=rol.color.value or brand.ACCENT)
        e.description = brand.kv([
            ("id", rol.id),
            ("color", str(rol.color)),
            ("miembros", len(rol.members)),
            ("posición", rol.position),
            ("mencionable", "sí" if rol.mentionable else "no"),
            ("separado", "sí" if rol.hoist else "no"),
        ])
        e.add_field(name="Permisos clave", value=", ".join(key_perms) or "ninguno", inline=False)
        e.add_field(name="Creado", value=discord.utils.format_dt(rol.created_at, "D"), inline=False)
        if rol.display_icon and isinstance(rol.display_icon, discord.Asset):
            e.set_thumbnail(url=rol.display_icon.url)
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="channelinfo", description="Información de un canal")
    @app_commands.guild_only()
    async def channelinfo(self, interaction: discord.Interaction,
                          canal: discord.TextChannel | discord.VoiceChannel | None = None):
        ch = canal or interaction.channel
        rows: list[tuple[str, object]] = [("id", ch.id), ("tipo", str(ch.type))]  # type: ignore[union-attr]
        if isinstance(ch, discord.TextChannel):
            rows += [("slowmode", f"{ch.slowmode_delay}s"), ("nsfw", "sí" if ch.nsfw else "no")]
        if isinstance(ch, discord.VoiceChannel):
            rows += [("conectados", len(ch.members)), ("límite", ch.user_limit or "∞"), ("bitrate", f"{ch.bitrate // 1000}kbps")]
        category = getattr(ch, "category", None)
        rows.append(("categoría", category.name if category else "—"))
        e = brand.embed(title=f"#{ch.name}", description=brand.kv(rows), module="channelinfo")  # type: ignore[union-attr]
        topic = getattr(ch, "topic", None)
        if topic:
            e.add_field(name="Tema", value=topic[:1024], inline=False)
        e.add_field(name="Creado", value=discord.utils.format_dt(ch.created_at, "D"), inline=False)  # type: ignore[union-attr]
        await interaction.response.send_message(embed=e)

    # ── emojis ───────────────────────────────────────────────────
    @app_commands.command(name="emoji", description="Copia un emoji personalizado a este servidor")
    @app_commands.describe(emoji="Pega el emoji (de cualquier servidor)", nombre="Nombre nuevo (opcional)")
    @app_commands.default_permissions(manage_expressions=True)
    @app_commands.checks.bot_has_permissions(manage_expressions=True)
    @app_commands.guild_only()
    async def emoji(self, interaction: discord.Interaction, emoji: str, nombre: str | None = None):
        m = CUSTOM_EMOJI.search(emoji)
        if not m:
            await interaction.response.send_message(embed=brand.error("Eso no es un emoji personalizado.", module="emoji"), ephemeral=True)
            return
        animated, name, eid = m.groups()
        url = f"https://cdn.discordapp.com/emojis/{eid}.{'gif' if animated else 'png'}"
        await interaction.response.defer(ephemeral=True)
        async with aiohttp.ClientSession() as s, s.get(url) as resp:
            if resp.status != 200:
                await interaction.followup.send(embed=brand.error("No pude descargar el emoji.", module="emoji"))
                return
            data = await resp.read()
        new = await interaction.guild.create_custom_emoji(  # type: ignore[union-attr]
            name=re.sub(r"\W", "", nombre or name)[:32] or "emoji", image=data, reason=f"/emoji por {interaction.user}")
        await interaction.followup.send(embed=brand.ok(f"Añadido {new}", module="emoji"))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Utility(bot))
