"""Entry point: creates the bot, handles the errors and loads the cogs."""
import argparse
import asyncio
import logging
import os
import typing

import discord
from discord.ext import commands
from dotenv import load_dotenv

from storage import remove_stale_temp_files

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

logger = logging.getLogger()

# Disable debug logs from urllib3 and requests
logging.getLogger('urllib3').setLevel(logging.WARNING)
logging.getLogger('requests').setLevel(logging.WARNING)

load_dotenv()

parser = argparse.ArgumentParser(
    prog='Le p\'tit bot',
    description='Shitty bot',
    epilog='💥💥💥')
parser.add_argument('-d', '--dev',
                    action='store_true')
args = parser.parse_args()

intents = discord.Intents.all()
intents.members = True
bot = commands.Bot(command_prefix="--",
                   description="Le p'tit bot !",
                   case_insensitive=True,
                   help_command=None,  # replaced by the one of cogs/outils.py
                   intents=intents,
                   # Never let user-provided text ping @everyone/@here or roles
                   allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True,
                                                            replied_user=True))

# Leftovers of writes interrupted by a crash
for folder in ("txt", "data"):
    remove_stale_temp_files(folder)


# On ready message
@bot.event
async def on_ready():
    logger.info("Logged in as")
    if bot.user:
        logger.info(bot.user.name)
        logger.info(bot.user.id)

    if args.dev:
        logger.info("Synchronizing slash commands for guilds :")
        for guild in bot.guilds:
            try:
                # Without this copy, the guild would receive an empty list of commands
                bot.tree.copy_global_to(guild=guild)
                await bot.tree.sync(guild=guild)
                logger.info(f"\t- {guild.name}")
            except Exception as e:
                logger.info(f"\t- Failed for {guild.name}, reason : {e}")
    else:
        logger.info("Synchronizing slash commands...")
        try:
            await bot.tree.sync()
        except Exception as e:
            logger.warning(f"Failed syncing, reason : {e}")
    logger.info("------")


# Error handler for command cooldowns
@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandOnCooldown):
        remaining = int(error.retry_after)
        await ctx.send(f"⏳ Cette commande est en cooldown. Réessaie dans {remaining} seconde{'s' if remaining > 1 else ''}.")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"❌ Argument manquant : `{error.param.name}`")
    elif isinstance(error, commands.BadArgument):
        await ctx.send(f"❌ Argument invalide. Vérifie la syntaxe de la commande.")
    elif isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ Tu n'as pas les droits pour utiliser cette commande.")
    elif isinstance(error, commands.BotMissingPermissions):
        await ctx.send(f"❌ Il me manque des permissions : {', '.join(error.missing_permissions)}")
    elif isinstance(error, commands.NoPrivateMessage):
        await ctx.send("❌ Cette commande ne fonctionne que dans un serveur.")
    else:
        # Log other errors without sending to user
        logger.error(f"Command error: {error}")


# Error handler for slash commands
@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: discord.app_commands.AppCommandError):
    if isinstance(error, discord.app_commands.CommandOnCooldown):
        remaining = int(error.retry_after) + 1
        await interaction.response.send_message(
            f"⏳ Cette commande est en cooldown. Réessaie dans {remaining} seconde{'s' if remaining > 1 else ''}.",
            ephemeral=True)
    elif isinstance(error, discord.app_commands.BotMissingPermissions):
        await interaction.response.send_message(
            f"❌ Il me manque des permissions : {', '.join(error.missing_permissions)}", ephemeral=True)
    else:
        logger.error(f"Slash command error: {error}", exc_info=error)


if args.dev:
    os.environ["RUN_MODE"] = "DEV"
else:
    os.environ["RUN_MODE"] = "PROD"

logger.info(
    "\n############\nDEV MODE\n############\n" if os.getenv(
        "RUN_MODE") == "DEV" else "\n############\n/!\\ PRODUCTION MODE /!\\\n############\n")
TOKEN = os.getenv('DEVELOPMENT_TOKEN') if os.getenv("RUN_MODE") == "DEV" else os.getenv('PRODUCTION_TOKEN')
if not TOKEN:
    raise ValueError("TOKEN non défini dans les variables d'environnement")


EXTENSIONS = (
    "cogs.reactions",
    "cogs.moderation",
    "cogs.outils",
    "cogs.fun",
    "cogs.puissance4",
    "cogs.quidenous",
    "cogs.amitie",
    "cogs.pokemon_starter",
    "cogs.pokedex",
    "cogs.echange",
    "cogs.profil",
    "cogs.meteo",
    "cogs.rappels",
    "cogs.anniversaire",
)


async def main():
    async with bot:
        for extension in EXTENSIONS:
            await bot.load_extension(extension)
        await bot.start(typing.cast(str, TOKEN))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        # Ctrl+C: the bot is already disconnected here, by "async with bot"
        logger.info("Arrêt du bot, à plus 👋")
