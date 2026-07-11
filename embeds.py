import discord

# ============================================
# 🔧 EDIT HERE: Embed Appearance
# Restart the bot after editing for changes to apply.
# ============================================
def build_reminder_embed(reward: int) -> discord.Embed:
    embed = discord.Embed(
        title="🔔 Ghosty Date!",
        description=(
            "It's time to use `?date`\n\n"
            f"💰 Reward: {reward} Goos\n"
        ),
        color=discord.Color.blurple()
    )
    embed.set_footer(text="Tanex Reminder Bot")
    return embed


def build_error_embed(reason: str) -> discord.Embed:
    embed = discord.Embed(
        title="⚠️ Tanex Reminder Issue",
        description=reason,
        color=discord.Color.red()
    )
    embed.set_footer(text="Tanex Reminder Bot • Log")
    return embed
