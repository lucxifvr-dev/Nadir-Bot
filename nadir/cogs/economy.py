# Nadir · Copyright (C) 2026 lucxifvr
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Economía: monedas, recompensa diaria, trabajo, transferencias y tienda de roles."""
from __future__ import annotations

import random
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .. import brand
from ..storage import JsonStore

COIN = "✧"
DAILY_BASE = 200
DAILY_STREAK_BONUS = 25      # por día de racha, hasta 10 días
WORK_COOLDOWN = 3600
WORK_RANGE = (60, 180)
JOBS = [
    "revisaste un pull request lleno de conflictos",
    "migraste una base de datos sin perder nada",
    "cazaste un bug que llevaba meses escondido",
    "documentaste una API que nadie entendía",
    "montaste un servidor a las tres de la mañana",
    "optimizaste una consulta que tardaba un minuto",
    "diseñaste un logo para un cliente indeciso",
    "auditaste la seguridad de una web",
    "escribiste tests para código heredado",
    "moderaste el chat durante una tormenta",
]


def fmt(amount: int) -> str:
    return f"{COIN} {amount:,}".replace(",", ".")


class Economy(commands.Cog):
    eco = app_commands.Group(name="eco", description="Administración de la economía",
                             default_permissions=discord.Permissions(manage_guild=True), guild_only=True)

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.store = JsonStore("economy.json", {})
        self.dirty = False

    async def cog_load(self) -> None:
        self.flush.start()

    async def cog_unload(self) -> None:
        self.flush.cancel()
        if self.dirty:
            self.store.save()

    @tasks.loop(seconds=30)
    async def flush(self):
        if self.dirty:
            self.store.save()
            self.dirty = False

    # ── datos ───────────────────────────────────────────────────
    def _guild(self, gid: int) -> dict:
        return self.store.data.setdefault(str(gid), {"users": {}, "shop": {}})

    def account(self, gid: int, uid: int) -> dict:
        return self._guild(gid)["users"].setdefault(str(uid), {"bal": 0, "daily": 0, "streak": 0, "work": 0})

    def add(self, gid: int, uid: int, amount: int) -> int:
        acc = self.account(gid, uid)
        acc["bal"] = max(0, acc["bal"] + amount)
        self.dirty = True
        return acc["bal"]

    # ── comandos ────────────────────────────────────────────────
    @app_commands.command(name="balance", description="Tu saldo de monedas")
    @app_commands.guild_only()
    async def balance(self, interaction: discord.Interaction, miembro: discord.Member | None = None):
        m = miembro or interaction.user
        acc = self.account(interaction.guild_id, m.id)  # type: ignore[arg-type]
        users = self._guild(interaction.guild_id)["users"]  # type: ignore[arg-type]
        rank = sorted(users, key=lambda u: users[u]["bal"], reverse=True).index(str(m.id)) + 1
        e = brand.embed(description=f"# {fmt(acc['bal'])}\n-# puesto #{rank} {brand.DOT} racha diaria {acc['streak']}", module="economía")
        e.set_author(name=m.display_name, icon_url=m.display_avatar.url)
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="daily", description="Recoge tu recompensa diaria")
    @app_commands.guild_only()
    async def daily(self, interaction: discord.Interaction):
        acc = self.account(interaction.guild_id, interaction.user.id)  # type: ignore[arg-type]
        now = time.time()
        elapsed = now - acc["daily"]
        if elapsed < 86400:
            ready = int(acc["daily"] + 86400)
            await interaction.response.send_message(embed=brand.warn(f"Ya la recogiste. Vuelve <t:{ready}:R>."), ephemeral=True)
            return
        acc["streak"] = acc["streak"] + 1 if elapsed < 2 * 86400 else 1
        reward = DAILY_BASE + DAILY_STREAK_BONUS * min(acc["streak"] - 1, 10)
        acc["daily"] = now
        bal = self.add(interaction.guild_id, interaction.user.id, reward)  # type: ignore[arg-type]
        e = brand.embed(description=f"Recibes **{fmt(reward)}**.\n-# racha de {acc['streak']} día(s) {brand.DOT} saldo {fmt(bal)}", module="economía")
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="work", description="Trabaja para ganar monedas (cada hora)")
    @app_commands.guild_only()
    async def work(self, interaction: discord.Interaction):
        acc = self.account(interaction.guild_id, interaction.user.id)  # type: ignore[arg-type]
        now = time.time()
        if now - acc["work"] < WORK_COOLDOWN:
            await interaction.response.send_message(embed=brand.warn(f"Descansa un poco. Vuelve <t:{int(acc['work'] + WORK_COOLDOWN)}:R>."), ephemeral=True)
            return
        acc["work"] = now
        pay = random.randint(*WORK_RANGE)
        bal = self.add(interaction.guild_id, interaction.user.id, pay)  # type: ignore[arg-type]
        e = brand.embed(description=f"{random.choice(JOBS).capitalize()} y cobras **{fmt(pay)}**.\n-# saldo {fmt(bal)}", module="economía")
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="pay", description="Envía monedas a otro miembro")
    @app_commands.guild_only()
    async def pay(self, interaction: discord.Interaction, miembro: discord.Member, cantidad: app_commands.Range[int, 1, 1_000_000]):
        if miembro.bot or miembro.id == interaction.user.id:
            await interaction.response.send_message(embed=brand.error("Elige a otra persona."), ephemeral=True)
            return
        acc = self.account(interaction.guild_id, interaction.user.id)  # type: ignore[arg-type]
        if acc["bal"] < cantidad:
            await interaction.response.send_message(embed=brand.error(f"No te alcanza. Tienes {fmt(acc['bal'])}."), ephemeral=True)
            return
        self.add(interaction.guild_id, interaction.user.id, -cantidad)  # type: ignore[arg-type]
        self.add(interaction.guild_id, miembro.id, cantidad)  # type: ignore[arg-type]
        await interaction.response.send_message(embed=brand.embed(description=f"{interaction.user.mention} envía **{fmt(cantidad)}** a {miembro.mention}.", module="economía"))

    @app_commands.command(name="bet", description="Apuesta a cara o cruz: doble o nada")
    @app_commands.choices(lado=[app_commands.Choice(name="cara", value="cara"), app_commands.Choice(name="cruz", value="cruz")])
    @app_commands.checks.cooldown(1, 5)
    @app_commands.guild_only()
    async def bet(self, interaction: discord.Interaction, cantidad: app_commands.Range[int, 10, 50_000], lado: str):
        acc = self.account(interaction.guild_id, interaction.user.id)  # type: ignore[arg-type]
        if acc["bal"] < cantidad:
            await interaction.response.send_message(embed=brand.error(f"No te alcanza. Tienes {fmt(acc['bal'])}."), ephemeral=True)
            return
        result = random.choice(("cara", "cruz"))
        won = result == lado
        bal = self.add(interaction.guild_id, interaction.user.id, cantidad if won else -cantidad)  # type: ignore[arg-type]
        text = f"Sale **{result}**. {'Ganas' if won else 'Pierdes'} {fmt(cantidad)}.\n-# saldo {fmt(bal)}"
        await interaction.response.send_message(embed=brand.embed(description=text, module="economía", color=brand.ACCENT if won else brand.MUTED))

    @app_commands.command(name="richest", description="Los más ricos del servidor")
    @app_commands.guild_only()
    async def richest(self, interaction: discord.Interaction):
        users = self._guild(interaction.guild_id)["users"]  # type: ignore[arg-type]
        top = sorted(users.items(), key=lambda kv: kv[1]["bal"], reverse=True)[:10]
        top = [(u, a) for u, a in top if a["bal"] > 0]
        if not top:
            await interaction.response.send_message(embed=brand.warn("Aún nadie tiene monedas. Prueba `/daily`."), ephemeral=True)
            return
        lines = [f"`{i:>2}`  <@{u}>  {brand.DOT}  {fmt(a['bal'])}" for i, (u, a) in enumerate(top, 1)]
        await interaction.response.send_message(embed=brand.embed(title="Fortunas", description="\n".join(lines), module="economía"))

    @app_commands.command(name="shop", description="Roles a la venta")
    @app_commands.guild_only()
    async def shop(self, interaction: discord.Interaction):
        shop = self._guild(interaction.guild_id)["shop"]  # type: ignore[arg-type]
        if not shop:
            await interaction.response.send_message(embed=brand.warn("La tienda está vacía. El staff la llena con `/eco tienda`."), ephemeral=True)
            return
        lines = [f"<@&{rid}>  {brand.DOT}  {fmt(price)}" for rid, price in sorted(shop.items(), key=lambda kv: kv[1])]
        e = brand.embed(title="Tienda", description="\n".join(lines) + "\n\n-# Compra con /buy", module="economía")
        await interaction.response.send_message(embed=e)

    @app_commands.command(name="buy", description="Compra un rol de la tienda")
    @app_commands.guild_only()
    async def buy(self, interaction: discord.Interaction, rol: discord.Role):
        shop = self._guild(interaction.guild_id)["shop"]  # type: ignore[arg-type]
        price = shop.get(str(rol.id))
        member = interaction.user
        assert isinstance(member, discord.Member)
        if price is None:
            await interaction.response.send_message(embed=brand.error("Ese rol no está a la venta."), ephemeral=True)
            return
        if rol in member.roles:
            await interaction.response.send_message(embed=brand.warn("Ya tienes ese rol."), ephemeral=True)
            return
        acc = self.account(interaction.guild_id, member.id)  # type: ignore[arg-type]
        if acc["bal"] < price:
            await interaction.response.send_message(embed=brand.error(f"Cuesta {fmt(price)} y tienes {fmt(acc['bal'])}."), ephemeral=True)
            return
        await member.add_roles(rol, reason="Compra en la tienda")
        self.add(interaction.guild_id, member.id, -price)  # type: ignore[arg-type]
        await interaction.response.send_message(embed=brand.ok(f"Ahora tienes {rol.mention}."))

    @eco.command(name="dar", description="Suma o resta monedas a un miembro")
    async def give(self, interaction: discord.Interaction, miembro: discord.Member, cantidad: app_commands.Range[int, -10_000_000, 10_000_000]):
        bal = self.add(interaction.guild_id, miembro.id, cantidad)  # type: ignore[arg-type]
        await interaction.response.send_message(embed=brand.ok(f"Saldo de {miembro.mention}: {fmt(bal)}."), ephemeral=True)

    @eco.command(name="tienda", description="Pone un rol a la venta, o lo retira con precio 0")
    async def shop_set(self, interaction: discord.Interaction, rol: discord.Role, precio: app_commands.Range[int, 0, 100_000_000]):
        shop = self._guild(interaction.guild_id)["shop"]  # type: ignore[arg-type]
        if precio == 0:
            shop.pop(str(rol.id), None)
            text = f"{rol.mention} retirado de la tienda."
        else:
            if rol >= interaction.guild.me.top_role or rol.managed:  # type: ignore[union-attr]
                await interaction.response.send_message(embed=brand.error("No puedo dar ese rol: está por encima del mío."), ephemeral=True)
                return
            shop[str(rol.id)] = precio
            text = f"{rol.mention} a la venta por {fmt(precio)}."
        self.dirty = True
        await interaction.response.send_message(embed=brand.ok(text), ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Economy(bot))
