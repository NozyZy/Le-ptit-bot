"""Administration of the bot and of the channels."""
import logging

import discord
from discord import app_commands
from discord.ext import commands

from config import OWNER_ID
from shared import dico
from storage import atomic_write_text

logger = logging.getLogger(__name__)


@commands.command()  # delete 'nombre' messages
@commands.guild_only()
@commands.has_permissions(manage_messages=True)
@commands.bot_has_permissions(manage_messages=True, read_message_history=True)
@commands.cooldown(1, 10, commands.BucketType.user)  # 1 use per 10 seconds per user
async def clear(ctx, nombre: int):
    if nombre <= 0:
        await ctx.send("❌ Le nombre de messages doit être positif.")
        return
    if nombre > 1000:
        await ctx.send("❌ Je ne peux pas supprimer plus de 1000 messages à la fois.")
        return
    logger.info(
        f"{ctx.author.name} - A demandé de clear {nombre} messages dans le channel {ctx.channel.name} du serveur {ctx.guild.name}")
    await ctx.channel.purge(limit=nombre + 1)


@app_commands.command(name="ban", description="Tu veux vraiment bannir mes réactions ??? Enflure...")
async def ban(ctx: discord.Interaction):
    if not ctx.channel or not ctx.guild:
        await ctx.response.send_message("Cette commande ne fonctionne que dans un serveur, m'enfin.")
        return
    channel_name = getattr(ctx.channel, 'name', 'DM')
    logger.info(
        f"{ctx.user.name} - A demandé de me bannir du channel {channel_name} du serveur {ctx.guild.name} : ",
    )
    member = ctx.guild.get_member(ctx.user.id)
    if not member or not member.guild_permissions.administrator:
        await ctx.response.send_message("T'es pas admin, nananananère 😜")
        logger.info("mais n'a pas les droits")
        return
    with open("txt/bans.txt", "r+") as bansFile:
        bansLines = bansFile.readlines()
    chanID = str(ctx.channel.id) + "\n"
    if chanID in bansLines:
        await ctx.response.send_message("Jsuis déjà ban, du calme...")
        logger.info("mais j'étais déjà ban (sad)")
    else:
        with open("txt/bans.txt", "a+") as bansFile:
            bansFile.write(chanID)
        await ctx.response.send_message(
            "D'accord, j'arrete de vous embêter ici... mais les commandes sont toujours dispos"
        )
        logger.info("et je suis ban")


@app_commands.command(name="unban", description="OUI LIBERE-MOI")
async def unban(ctx: discord.Interaction):
    if not ctx.channel or not ctx.guild:
        await ctx.response.send_message("Cette commande ne fonctionne que dans un serveur, m'enfin.")
        return
    channel_name = getattr(ctx.channel, 'name', 'DM')
    logger.info(
        f"{ctx.user.name} - A demandé de me débannir du channel {channel_name} du serveur {ctx.guild.name} : ",
    )
    member = ctx.guild.get_member(ctx.user.id)
    if not member or not member.guild_permissions.administrator:
        await ctx.response.send_message("T'es pas admin, nananananère 😜")
        logger.info("mais n'a pas les droits")
        return
    with open("txt/bans.txt", "r+") as bansFile:
        bansLines = bansFile.readlines()
    chanID = str(ctx.channel.id) + "\n"
    if chanID not in bansLines:
        await ctx.response.send_message("D'accord, mais j'suis pas ban, hehe.")
        logger.info("mais j'étais pas ban")
    else:
        atomic_write_text("txt/bans.txt", "".join(line for line in bansLines if line != chanID))
        await ctx.response.send_message("JE SUIS LIIIIIIBRE")
        logger.info("et je suis libre (oui!)")


@app_commands.command(name="mature", description="Parce que tu veux que channel soit \"mature\" ??")
async def mature(ctx: discord.Interaction):
    if not ctx.channel or not ctx.guild:
        await ctx.response.send_message("Cette commande ne fonctionne que dans un serveur, m'enfin.")
        return
    channel_name = getattr(ctx.channel, 'name', 'DM')
    logger.info(
        f"{ctx.user.name} - A demandé de rendre le channel {channel_name} du serveur {ctx.guild.name} MATURE : ",
    )
    member = ctx.guild.get_member(ctx.user.id)
    if not member or not member.guild_permissions.administrator:
        await ctx.response.send_message("Hop-là t'as pas les droits")
        logger.info("mais n'a pas les droits")
        return
    with open("txt/mature.txt", "r+") as matureFile:
        matureLines = matureFile.readlines()
    chanID = str(ctx.channel.id) + "\n"
    if chanID in matureLines:
        await ctx.response.send_message("Ici on est déjà mature. Enfant va, pfffff")
        logger.info("mais c'était déjà un salon mature ici")
    else:
        with open("txt/mature.txt", "a+") as matureFile:
            matureFile.write(chanID)
        await ctx.response.send_message(
            "D'accord, ici le salon devient un endroit mature. Plus de zizi (\\*/ω＼\\*)"
        )
        logger.info("et plus de zizi")


@app_commands.command(name="immature", description="eh on redevient immature")
async def immature(ctx: discord.Interaction):
    if not ctx.channel or not ctx.guild:
        await ctx.response.send_message("Cette commande ne fonctionne que dans un serveur, m'enfin.")
        return
    channel_name = getattr(ctx.channel, 'name', 'DM')
    logger.info(
        f"{ctx.user.name} - A demandé de passer le channel channel {channel_name} du serveur {ctx.guild.name} en mode IMMATURE : ",
    )
    member = ctx.guild.get_member(ctx.user.id)
    if not member or not member.guild_permissions.administrator:
        await ctx.response.send_message("J'aurais adoré, mais t'as pas les droits...")
        logger.info("mais n'a pas les droits")
        return
    with open("txt/mature.txt", "r+") as matureFile:
        matureLines = matureFile.readlines()
    chanID = str(ctx.channel.id) + "\n"
    if chanID not in matureLines:
        await ctx.response.send_message("D'accord, on était entre gosses, tu sais ça ?")
        logger.info("mais j'étais pas mature")
    else:
        atomic_write_text("txt/mature.txt", "".join(line for line in matureLines if line != chanID))
        await ctx.response.send_message(
            "EH ON REDEVIENT IMMATURE ! Regarde la commande \"bite\" stp d=====(￣▽￣\\*)b")
        logger.info("et je redevnu immature")


@app_commands.command(name="collecte", description="Autorise ou non mon dictionnaire à apprendre les mots de ce serveur")
@app_commands.describe(active="Est-ce que j'ai le droit d'apprendre des mots ici ?")
@app_commands.guild_only()
async def collecte(interaction: discord.Interaction, active: bool):
    if not interaction.permissions.administrator:
        await interaction.response.send_message("T'es pas admin, nananananère 😜", ephemeral=True)
        return
    who = f"{interaction.user.name} - {interaction.guild.name}"
    if dico.collects(interaction.guild_id) == active:
        logger.info(f"{who} - Collecte des mots déjà {'activée' if active else 'désactivée'}")
        await interaction.response.send_message(
            "J'apprends déjà les mots de ce serveur, du calme 📖" if active
            else "C'est déjà désactivé, je n'apprends aucun mot ici 🤐")
        return
    dico.set_collection(interaction.guild_id, active)
    logger.info(f"{who} - Collecte des mots {'activée' if active else 'désactivée'}")
    if active:
        await interaction.response.send_message("Merci, je recommence à apprendre des mots ici 📖")
    else:
        await interaction.response.send_message("Promis, je n'apprends plus aucun mot sur ce serveur 🤐")


@commands.command()
async def sync(ctx):
    logger.info("Sync command")
    if ctx.author.id == OWNER_ID:
        await ctx.bot.tree.sync()
        await ctx.send('Command tree synced.')
    else:
        await ctx.send('You must be the owner to use this command!')


async def setup(bot):
    for command in (clear, sync):
        bot.add_command(command)
    for command in (ban, unban, mature, immature, collecte):
        bot.tree.add_command(command)
