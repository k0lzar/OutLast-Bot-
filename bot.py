import discord
from discord.ext import commands
from discord import app_commands
import json
import os
import datetime
import threading
from flask import Flask

# --- FAKE WEBSITE ---
app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is online!"

def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

threading.Thread(target=run_web).start()
# --- END FAKE WEBSITE ---

intents = discord.Intents.all()
bot = commands.Bot(command_prefix="!", intents=intents)

# --- SETTINGS ---
LOG_CHANNEL_ID = 0
TICKET_CATEGORY_ID = 0

try:
    with open("warns.json", "r") as f:
        warns = json.load(f)
except:
    warns = {}

def save_warns():
    with open("warns.json", "w") as f:
        json.dump(warns, f, indent=4)

async def send_log(guild, embed):
    if LOG_CHANNEL_ID == 0:
        return
    ch = guild.get_channel(LOG_CHANNEL_ID)
    if ch:
        await ch.send(embed=embed)

def log_embed(title, color, mod, target, reason):
    e = discord.Embed(title=title, color=color, timestamp=datetime.datetime.now())
    e.add_field(name="User", value=f"{target} ({target.id})", inline=False)
    e.add_field(name="Moderator", value=f"{mod}", inline=False)
    e.add_field(name="Reason", value=reason, inline=False)
    e.set_footer(text="Mod Log System")
    return e

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")
    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} slash commands")
    except Exception as e:
        print(e)

# --- NORMAL MESSAGE ---
@bot.tree.command(name="say", description="Send a normal message as bot")
async def say(interaction: discord.Interaction, message: str):
    await interaction.response.send_message(message)

# --- EMBED ---
@bot.tree.command(name="embed", description="Send an embed message")
@app_commands.describe(title="Embed title", description="Embed description", color="Color like: red, blue, green, gold")
async def embed_cmd(interaction: discord.Interaction, title: str, description: str, color: str = "blue"):
    colors = {"red": 0xED4245, "blue": 0x5865F2, "green": 0x57F287, "gold": 0xFEE75C, "black": 0x2b2d31, "purple": 0xEB459E}
    c = colors.get(color.lower(), 0x5865F2)
    e = discord.Embed(title=title, description=description, color=c, timestamp=datetime.datetime.now())
    e.set_footer(text=f"By {interaction.user}", icon_url=interaction.user.avatar.url if interaction.user.avatar else None)
    await interaction.response.send_message(embed=e)

# --- KICK ---
@bot.tree.command(name="kick", description="Kick a member")
@app_commands.default_permissions(kick_members=True)
async def kick(interaction: discord.Interaction, member: discord.Member, reason: str = "No reason"):
    await member.kick(reason=reason)
    await interaction.response.send_message(f"✅ {member.mention} was kicked. Reason: {reason}")
    await send_log(interaction.guild, log_embed("🦶 KICK", 0xFEE75C, interaction.user, member, reason))

# --- BAN ---
@bot.tree.command(name="ban", description="Ban a member")
@app_commands.default_permissions(ban_members=True)
async def ban(interaction: discord.Interaction, member: discord.Member, reason: str = "No reason"):
    await member.ban(reason=reason)
    await interaction.response.send_message(f"✅ {member.mention} was banned. Reason: {reason}")
    await send_log(interaction.guild, log_embed("🔨 BAN", 0xED4245, interaction.user, member, reason))

# --- TIMEOUT ---
@bot.tree.command(name="timeout", description="Timeout a member")
@app_commands.default_permissions(moderate_members=True)
async def timeout(interaction: discord.Interaction, member: discord.Member, minutes: int, reason: str = "No reason"):
    until = discord.utils.utcnow() + datetime.timedelta(minutes=minutes)
    await member.timeout(until, reason=reason)
    await interaction.response.send_message(f"⏰ {member.mention} timed out for {minutes} min.")
    await send_log(interaction.guild, log_embed("⏰ TIMEOUT", 0xE67E22, interaction.user, member, f"{minutes} min | {reason}"))

@bot.tree.command(name="untimeout", description="Remove timeout")
@app_commands.default_permissions(moderate_members=True)
async def untimeout(interaction: discord.Interaction, member: discord.Member):
    await member.timeout(None)
    await interaction.response.send_message(f"✅ {member.mention} timeout removed.")

# --- WARN ---
@bot.tree.command(name="warn", description="Warn a member")
@app_commands.default_permissions(moderate_members=True)
async def warn(interaction: discord.Interaction, member: discord.Member, reason: str = "No reason"):
    uid = str(member.id)
    if uid not in warns:
        warns[uid] = []
    warns[uid].append(reason)
    save_warns()
    await interaction.response.send_message(f"⚠️ {member.mention} warned. Total: {len(warns[uid])} | {reason}")
    await send_log(interaction.guild, log_embed("⚠️ WARN", 0xFEE75C, interaction.user, member, reason))

@bot.tree.command(name="warnings", description="Check warnings of a member")
async def warnings(interaction: discord.Interaction, member: discord.Member):
    user_warns = warns.get(str(member.id), [])
    if not user_warns:
        return await interaction.response.send_message(f"{member.mention} has no warns.")
    msg = "\n".join([f"{i+1}. {w}" for i, w in enumerate(user_warns)])
    await interaction.response.send_message(f"Warns for {member.mention}:\n{msg}")

@bot.tree.command(name="clearwarns", description="Clear warnings")
@app_commands.default_permissions(administrator=True)
async def clearwarns(interaction: discord.Interaction, member: discord.Member):
    warns[str(member.id)] = []
    save_warns()
    await interaction.response.send_message(f"✅ Cleared warns for {member.mention}")

# --- TICKET SYSTEM ---
class TicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🎫 Create Ticket", style=discord.ButtonStyle.blurple, custom_id="create_ticket")
    async def create_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True)
        }
        staff = discord.utils.get(guild.roles, name="Staff")
        if staff:
            overwrites[staff] = discord.PermissionOverwrite(view_channel=True, send_messages=True)
        channel = await guild.create_text_channel(f"ticket-{interaction.user.name}", overwrites=overwrites)
        await channel.send(f"Hello {interaction.user.mention}! Staff will assist you soon.\nUse `/close` to close.")
        await interaction.response.send_message(f"Ticket created: {channel.mention}", ephemeral=True)
        await send_log(guild, log_embed("🎫 TICKET CREATED", 0x5865F2, interaction.user, interaction.user, f"Channel: {channel.name}"))

@bot.tree.command(name="ticket", description="Send ticket panel")
@app_commands.default_permissions(administrator=True)
async def ticket(interaction: discord.Interaction):
    e = discord.Embed(title="🎫 Support Ticket", description="Click the button below to open a ticket.\nOur staff will help you ASAP.", color=0x5865F2)
    await interaction.response.send_message(embed=e, view=TicketView())

@bot.tree.command(name="close", description="Close this ticket")
async def close(interaction: discord.Interaction):
    if interaction.channel.name.startswith("ticket-"):
        await interaction.response.send_message("Closing ticket in 3 seconds...")
        await discord.utils.sleep_until(discord.utils.utcnow() + datetime.timedelta(seconds=3))
        await interaction.channel.delete()
    else:
        await interaction.response.send_message("This is not a ticket channel.", ephemeral=True)

bot.run(os.getenv("DISCORD_TOKEN"))
