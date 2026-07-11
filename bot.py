import asyncio
import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import discord
from aiohttp import web
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

from schedule import SCHEDULE
from embeds import build_reminder_embed, build_error_embed

# Windows-specific event loop fix — avoids noisy aiohttp/proactor warnings
# on shutdown. Harmless no-op on Linux/Mac.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")

# ============================================
# 🔧 EDIT HERE: Which servers Tanex serves
# Comma-separated list of guild (server) IDs in .env, e.g.:
#   GUILD_IDS=111111111111111111,222222222222222222
# Slash commands are registered ONLY in these servers — this is both
# the deploy config and a safety boundary: Tanex's commands simply do
# not appear anywhere else, even if someone invites the bot elsewhere.
# Leave GUILD_IDS blank to fall back to a global sync instead (commands
# appear everywhere Tanex is invited, may take up to ~1 hour to update).
# Restart the bot after changing this.
# ============================================
_raw_guild_ids = os.getenv("GUILD_IDS", "")
GUILD_IDS: list[int] = []
for _piece in _raw_guild_ids.split(","):
    _piece = _piece.strip()
    if not _piece:
        continue
    if not _piece.isdigit():
        print(f"[Tanex] Ignoring invalid entry in GUILD_IDS (not a number): {_piece!r}")
        continue
    GUILD_IDS.append(int(_piece))

IST = ZoneInfo("Asia/Kolkata")

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)

# ============================================
# Per-server runtime state (RAM only, resets on restart)
# Structure: { guild_id: { channel_id, role_id,
#              reminders_enabled, sent_today, current_day } }
# ============================================
server_state: dict[int, dict] = {}

_scheduler_started = False
_web_server_started = False

# ============================================
# Health check server — required for free hosting platforms (e.g. Koyeb)
# whose free tier only supports Web Services and puts the instance to
# sleep after ~1 hour without any inbound HTTP traffic. This endpoint
# gives an external uptime pinger (e.g. UptimeRobot, cron-job.org) or the
# platform's own health check something to hit. It exposes no bot data —
# just a static status reply. Not needed for VPS-style hosting.
# ============================================
async def health(_request):
    return web.json_response({
        "status": "ok",
        "bot_ready": bot.is_ready(),
    })


async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", 8000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"[Tanex] Health check server listening on port {port}")


def ensure_web_server_running():
    global _web_server_started
    if not _web_server_started:
        bot.loop.create_task(start_web_server())
        _web_server_started = True


def is_authorized(interaction: discord.Interaction) -> bool:
    if interaction.guild is None:
        return False
    if interaction.user.id == interaction.guild.owner_id:
        return True
    if interaction.user.guild_permissions.administrator:
        return True
    return False


async def log_or_send(guild_id: int, embed: discord.Embed):
    state = server_state.get(guild_id)
    channel = bot.get_channel(state["channel_id"]) if state else None
    if channel is not None:
        try:
            await channel.send(embed=embed)
            return
        except Exception:
            pass
    print(f"[Tanex LOG][guild={guild_id}] {embed.description}")


async def send_reminder(guild_id: int, state: dict, reward: int):
    channel = bot.get_channel(state["channel_id"])
    role_id = state["role_id"]
    if channel is None:
        await log_or_send(guild_id, build_error_embed(
            "Configured channel or role no longer exists. Run /startreminder again."))
        return
    try:
        await channel.send(f"<@&{role_id}>")
        await channel.send(embed=build_reminder_embed(reward))
    except discord.Forbidden:
        await log_or_send(guild_id, build_error_embed(
            "Missing permission to send/mention in the configured channel."))
    except discord.NotFound:
        await log_or_send(guild_id, build_error_embed(
            "Configured channel or role no longer exists. Run /startreminder again."))
    except Exception as e:
        await log_or_send(guild_id, build_error_embed(
            f"Unexpected error while sending reminder: {e}"))


async def scheduler_loop():
    await bot.wait_until_ready()
    while not bot.is_closed():
        now = datetime.now(IST)
        today = now.date()
        current_hhmm = now.strftime("%H:%M")

        for guild_id, state in list(server_state.items()):
            # Each guild is isolated in its own try/except — a problem in
            # one server's state can never stop reminders firing for others.
            try:
                # Midnight rollover — reset this guild's tracking
                if state["current_day"] != today:
                    state["sent_today"].clear()
                    state["current_day"] = today

                if not state["reminders_enabled"]:
                    continue

                for slot_time, reward in SCHEDULE:
                    if slot_time == current_hhmm and slot_time not in state["sent_today"]:
                        state["sent_today"].add(slot_time)  # mark before await — no double-fire
                        await send_reminder(guild_id, state, reward)
            except Exception as e:
                print(f"[Tanex] Scheduler error for guild {guild_id}: {e}")

        await asyncio.sleep(10)


def ensure_scheduler_running():
    global _scheduler_started
    if not _scheduler_started:
        bot.loop.create_task(scheduler_loop())
        _scheduler_started = True


@bot.event
async def on_ready():
    ensure_scheduler_running()
    ensure_web_server_running()

    if GUILD_IDS:
        for gid in GUILD_IDS:
            try:
                guild_obj = discord.Object(id=gid)
                bot.tree.copy_global_to(guild=guild_obj)
                synced = await bot.tree.sync(guild=guild_obj)
                print(f"[Tanex] Synced {len(synced)} command(s) to guild {gid}.")
            except discord.Forbidden:
                print(f"[Tanex] Cannot sync to guild {gid} — Tanex may not be a member of that server.")
            except Exception as e:
                print(f"[Tanex] Failed to sync commands to guild {gid}: {e}")
    else:
        try:
            synced = await bot.tree.sync()
            print(f"[Tanex] Synced {len(synced)} command(s) globally (may take up to ~1 hour to appear).")
        except Exception as e:
            print(f"[Tanex] Global command sync failed: {e}")

    print(f"[Tanex] Online as {bot.user} — idling until /startreminder is run per server.")


@bot.tree.command(name="startreminder", description="Start Ghosty ?date reminders in this server.")
@app_commands.describe(channel="Channel to send reminders in", role="Role to ping for reminders")
async def startreminder(interaction: discord.Interaction, channel: discord.TextChannel, role: discord.Role):
    if interaction.guild is None:
        await interaction.response.send_message("❌ This command can only be used in a server.", ephemeral=True)
        return

    if not is_authorized(interaction):
        await interaction.response.send_message(
            "❌ Only the server owner or an Administrator can use this command.", ephemeral=True)
        return

    guild_id = interaction.guild_id
    existing = server_state.get(guild_id)
    if existing and existing["reminders_enabled"]:
        current_channel = bot.get_channel(existing["channel_id"])
        name = current_channel.mention if current_channel else "an unknown channel"
        await interaction.response.send_message(f"⚠️ Reminders are already active in {name}.", ephemeral=True)
        return

    now = datetime.now(IST)
    now_hhmm = now.strftime("%H:%M")

    # Pre-mark any slot that has already passed today — only future slots fire
    sent_today = {slot_time for slot_time, _ in SCHEDULE if slot_time <= now_hhmm}

    server_state[guild_id] = {
        "channel_id": channel.id,
        "role_id": role.id,
        "reminders_enabled": True,
        "sent_today": sent_today,
        "current_day": now.date(),
    }

    ensure_scheduler_running()

    await interaction.response.send_message(
        "✅ Ghosty reminders started.\n"
        f"Channel: {channel.mention}\n"
        f"Role: {role.mention}\n"
        "Timezone: Asia/Kolkata (IST)"
    )


@bot.tree.command(name="stopreminder", description="Stop Ghosty ?date reminders in this server.")
async def stopreminder(interaction: discord.Interaction):
    if interaction.guild is None:
        await interaction.response.send_message("❌ This command can only be used in a server.", ephemeral=True)
        return

    if not is_authorized(interaction):
        await interaction.response.send_message(
            "❌ Only the server owner or an Administrator can use this command.", ephemeral=True)
        return

    state = server_state.get(interaction.guild_id)
    if not state or not state["reminders_enabled"]:
        await interaction.response.send_message("ℹ️ Reminders are already disabled.", ephemeral=True)
        return

    state["reminders_enabled"] = False
    await interaction.response.send_message("🛑 Ghosty reminders stopped.")


@bot.tree.command(name="nextdate", description="Show the next Ghosty ?date reward window.")
async def nextdate(interaction: discord.Interaction):
    now = datetime.now(IST)
    current_hhmm = now.strftime("%H:%M")

    upcoming = next(((t, r) for t, r in SCHEDULE if t > current_hhmm), None)
    if upcoming is None:
        slot_time, reward = SCHEDULE[0]
        target_date = now.date() + timedelta(days=1)
    else:
        slot_time, reward = upcoming
        target_date = now.date()

    hour, minute = map(int, slot_time.split(":"))
    target_dt = datetime(target_date.year, target_date.month, target_date.day, hour, minute, tzinfo=IST)
    total_minutes = int((target_dt - now).total_seconds() // 60)
    hours, minutes = divmod(total_minutes, 60)

    display_hour = hour % 12 or 12
    am_pm = "AM" if hour < 12 else "PM"

    embed = discord.Embed(
        title="📅 Next Ghosty Date",
        description=(
            f"🕒 Time: {display_hour}:{minute:02d} {am_pm} IST\n"
            f"💰 Reward: {reward} Goos\n"
            f"⏳ Remaining: {hours} hours {minutes} minutes"
        ),
        color=discord.Color.blurple()
    )
    await interaction.response.send_message(embed=embed)


if __name__ == "__main__":
    if not DISCORD_TOKEN:
        raise RuntimeError("DISCORD_TOKEN not found in .env")
    if not GUILD_IDS:
        print("[Tanex] WARNING: GUILD_IDS is empty — falling back to GLOBAL command sync.")
    bot.run(DISCORD_TOKEN)
