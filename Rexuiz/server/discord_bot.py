#!/usr/bin/env python3
"""
Rexuiz Live Status & CTS Records Discord Bot.

Features:
  - Live sidebar presence showing Coop & CTS player counts.
  - Auto-updating pinned status embed in #server-status (or first writable text channel).
  - Session alerts when players join an empty server (0 -> 1+) or when a server becomes empty (1+ -> 0).
  - Slash commands: /status, /records <map>, /rank.

Configuration via environment variables (/etc/rexuiz-discord-bot.env):
  DISCORD_BOT_TOKEN   (required)
  DISCORD_CHANNEL_ID  (optional; auto-discovers #server-status / #status / first text channel)
  REXUIZ_HOST         (default: 127.0.0.1)
  CTS_RECORDS_DB      (default: /home/ubuntu/rexuiz-cts/records.sqlite)
"""

import asyncio
import datetime
import json
import os
import re
import socket
import sqlite3
from typing import Optional

import discord
from discord import app_commands
from discord.ext import tasks

HOST = os.environ.get("REXUIZ_HOST", "127.0.0.1")
CTS_DB = os.environ.get("CTS_RECORDS_DB", "/home/ubuntu/rexuiz-cts/records.sqlite")
STATE_FILE = os.environ.get("BOT_STATE_FILE", "/home/ubuntu/rexuiz-bot/state.json")
BANNER_FILE = os.environ.get("BOT_BANNER_FILE", "/home/ubuntu/rexuiz-bot/discord_banner.png")
EXPLICIT_CHANNEL_ID = os.environ.get("DISCORD_CHANNEL_ID", "").strip()

SERVERS = [
    ("coop", "Coop", 26000),
    ("cts", "CTS", 26001),
]

COLOR_RE = re.compile(r"\^x[0-9a-fA-F]{3}|\^[0-9]")


def strip_colors(text: str) -> str:
    return COLOR_RE.sub("", text)


def query_server(host: str, port: int, timeout: float = 2.0) -> dict:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(b"\xff\xff\xff\xffgetstatus\n", (host, port))
        raw, _ = sock.recvfrom(8192)
    except OSError as e:
        return {"online": False, "error": str(e), "map": None, "max_players": 0, "players": []}
    finally:
        sock.close()

    lines = raw.decode("latin1", "ignore").splitlines()
    if len(lines) < 2:
        return {"online": False, "error": "malformed response", "map": None, "max_players": 0, "players": []}

    kv_parts = lines[1].lstrip("\\").split("\\")
    info = dict(zip(kv_parts[0::2], kv_parts[1::2]))

    players = []
    for line in lines[2:]:
        line = line.strip()
        if not line:
            continue
        m = re.match(r'^(-?\d+)\s+(-?\d+)\s+"(.*)"$', line)
        if m:
            players.append({
                "score": int(m.group(1)),
                "ping": int(m.group(2)),
                "name": strip_colors(m.group(3)),
            })
        else:
            players.append({"score": 0, "ping": 0, "name": strip_colors(line)})

    return {
        "online": True,
        "hostname": strip_colors(info.get("hostname", "")),
        "map": info.get("mapname", "unknown"),
        "max_players": int(info.get("sv_maxclients", 0) or 0),
        "players": players,
    }


def fmt_time(secs: float) -> str:
    if secs < 60:
        return f"{secs:.2f}s"
    m = int(secs // 60)
    s = secs - m * 60
    return f"{m}:{s:05.2f}"


def build_status_embed(statuses: dict) -> discord.Embed:
    total = sum(len(s["players"]) for s in statuses.values() if s["online"])
    color = discord.Color.green() if total > 0 else discord.Color.blurple()
    embed = discord.Embed(
        title="Rexuiz Server Status",
        color=color,
        timestamp=datetime.datetime.now(datetime.timezone.utc),
    )
    for key, label, port in SERVERS:
        s = statuses[key]
        if not s["online"]:
            embed.add_field(name=f"🔴 {label} (:{port})", value="Offline / unreachable", inline=False)
            continue
        cnt = len(s["players"])
        maxp = s["max_players"] or 16
        icon = "🟢" if cnt > 0 else "⚪"
        if cnt == 0:
            body = f"**Map:** `{s['map']}`\n*No players online*"
        else:
            plist = "\n".join(f"• **{p['name']}** — {p['score']} pts ({p['ping']}ms)" for p in s["players"])
            body = f"**Map:** `{s['map']}`\n{plist}"
        embed.add_field(name=f"{icon} {label} ({cnt}/{maxp})", value=body, inline=False)

    embed.set_footer(text="140.238.76.40 • Updates every 30s")
    if os.path.exists(BANNER_FILE):
        embed.set_image(url="attachment://discord_banner.png")
    return embed


class RexuizBot(discord.Client):
    def __init__(self):
        intents = discord.Intents.default()
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)
        self.state = self._load_state()
        self.prev_counts: dict[str, Optional[int]] = {"coop": None, "cts": None}

    def _load_state(self) -> dict:
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _save_state(self) -> None:
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=2)

    def _pick_status_channel(self) -> Optional[discord.TextChannel]:
        if EXPLICIT_CHANNEL_ID.isdigit():
            ch = self.get_channel(int(EXPLICIT_CHANNEL_ID))
            if isinstance(ch, discord.TextChannel):
                return ch
        if self.state.get("channel_id"):
            ch = self.get_channel(int(self.state["channel_id"]))
            if isinstance(ch, discord.TextChannel):
                return ch
        for guild in self.guilds:
            me = guild.me
            text_channels = [
                c for c in guild.text_channels
                if c.permissions_for(me).send_messages and c.permissions_for(me).embed_links
            ]
            for pref in ("server-status", "status", "rexuiz"):
                for c in text_channels:
                    if pref in c.name.lower():
                        return c
            if text_channels:
                return text_channels[0]
        return None

    async def setup_hook(self) -> None:
        self.poll_servers.start()

    async def on_ready(self) -> None:
        print(f"[bot] Logged in as {self.user} (guilds: {len(self.guilds)})", flush=True)
        for g in self.guilds:
            try:
                self.tree.copy_global_to(guild=g)
                await self.tree.sync(guild=g)
                print(f"[bot] Synced slash commands to {g.name} ({g.id})", flush=True)
            except Exception as e:
                print(f"[bot] Slash sync error for {g.name}: {e}", flush=True)

    async def on_guild_join(self, guild: discord.Guild) -> None:
        print(f"[bot] Joined guild: {guild.name} ({guild.id})", flush=True)
        try:
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        except Exception as e:
            print(f"[bot] Slash sync error on join: {e}", flush=True)

    @tasks.loop(seconds=30)
    async def poll_servers(self) -> None:
        await self.wait_until_ready()
        statuses = {
            key: await asyncio.to_thread(query_server, HOST, port)
            for key, _, port in SERVERS
        }

        # 1. Update bot sidebar presence
        coop_n = len(statuses["coop"]["players"]) if statuses["coop"]["online"] else "?"
        cts_n = len(statuses["cts"]["players"]) if statuses["cts"]["online"] else "?"
        presence_text = f"Coop: {coop_n} | CTS: {cts_n}"
        try:
            await self.change_presence(
                activity=discord.Activity(type=discord.ActivityType.watching, name=presence_text)
            )
        except Exception as e:
            print(f"[bot] Presence update failed: {e}", flush=True)

        # 2. Update live status embed in channel
        ch = self._pick_status_channel()
        if not ch:
            return

        embed = build_status_embed(statuses)
        msg_id = self.state.get("status_message_id")
        edited = False
        if msg_id and self.state.get("channel_id") == ch.id:
            try:
                msg = await ch.fetch_message(int(msg_id))
                await msg.edit(embed=embed)
                edited = True
            except Exception:
                edited = False

        if not edited:
            try:
                if os.path.exists(BANNER_FILE):
                    msg = await ch.send(embed=embed, file=discord.File(BANNER_FILE, filename="discord_banner.png"))
                else:
                    msg = await ch.send(embed=embed)
                self.state["channel_id"] = ch.id
                self.state["status_message_id"] = msg.id
                self._save_state()
            except Exception as e:
                print(f"[bot] Failed to post status embed: {e}", flush=True)

        # 3. Post lightweight session start / server-now-empty alerts
        for key, label, _ in SERVERS:
            s = statuses[key]
            if not s["online"]:
                continue
            cnt = len(s["players"])
            prev = self.prev_counts[key]
            if prev is not None:
                if prev == 0 and cnt > 0:
                    names = ", ".join(p["name"] for p in s["players"])
                    await ch.send(f"🟢 **{label}** is now active on `{s['map']}`: {names}")
                elif prev > 0 and cnt == 0:
                    await ch.send(f"⚪ **{label}** is now empty (safe to restart/update).")
            self.prev_counts[key] = cnt


bot = RexuizBot()


@bot.tree.command(name="status", description="Show live Coop and CTS server status")
async def cmd_status(interaction: discord.Interaction):
    await interaction.response.defer()
    statuses = {
        key: await asyncio.to_thread(query_server, HOST, port)
        for key, _, port in SERVERS
    }
    embed = build_status_embed(statuses)
    if os.path.exists(BANNER_FILE):
        await interaction.followup.send(embed=embed, file=discord.File(BANNER_FILE, filename="discord_banner.png"))
    else:
        await interaction.followup.send(embed=embed)


@bot.tree.command(name="records", description="Show top 10 CTS records for a map")
@app_commands.describe(map_name="Map name (exact or partial match)")
async def cmd_records(interaction: discord.Interaction, map_name: str):
    if not os.path.exists(CTS_DB):
        await interaction.response.send_message("CTS records database not found.", ephemeral=True)
        return
    conn = sqlite3.connect(f"file:{CTS_DB}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT map_name, position, time_val, nick FROM records "
            "WHERE lower(map_name) = lower(?) ORDER BY position ASC LIMIT 10",
            (map_name,),
        ).fetchall()
        if not rows:
            rows = conn.execute(
                "SELECT map_name, position, time_val, nick FROM records "
                "WHERE lower(map_name) LIKE lower(?) ORDER BY map_name, position ASC LIMIT 10",
                (f"%{map_name}%",),
            ).fetchall()
    finally:
        conn.close()

    if not rows:
        await interaction.response.send_message(f"No CTS records found for `{map_name}`.", ephemeral=True)
        return

    matched_map = rows[0][0]
    lines = [
        f"`#{pos:>2}` **{fmt_time(t)}** — {strip_colors(nick)}"
        for m, pos, t, nick in rows
        if m == matched_map
    ]
    embed = discord.Embed(
        title=f"CTS Records: {matched_map}",
        description="\n".join(lines),
        color=discord.Color.gold(),
    )
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="rank", description="Show top 10 CTS players by ranking points (10..1)")
async def cmd_rank(interaction: discord.Interaction):
    if not os.path.exists(CTS_DB):
        await interaction.response.send_message("CTS records database not found.", ephemeral=True)
        return
    conn = sqlite3.connect(f"file:{CTS_DB}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            """
            SELECT nick,
                   SUM(CASE WHEN position BETWEEN 1 AND 10 THEN 11 - position ELSE 0 END) AS pts,
                   SUM(CASE WHEN position = 1 THEN 1 ELSE 0 END) AS firsts,
                   COUNT(*) AS total
            FROM records
            GROUP BY player_key
            ORDER BY pts DESC, firsts DESC
            LIMIT 10
            """
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        await interaction.response.send_message("No CTS records yet.", ephemeral=True)
        return

    lines = [
        f"`#{i:>2}` **{strip_colors(nick)}** — **{pts}** pts ({firsts} 1st, {total} recs)"
        for i, (nick, pts, firsts, total) in enumerate(rows, 1)
    ]
    embed = discord.Embed(
        title="CTS Overall Leaderboard",
        description="\n".join(lines),
        color=discord.Color.blue(),
    )
    await interaction.response.send_message(embed=embed)


def main() -> None:
    token = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("DISCORD_BOT_TOKEN is not set.")
    bot.run(token)


if __name__ == "__main__":
    main()
