"""Small games, memes and random pictures."""
import asyncio
import logging
import random
import typing
from datetime import date

import discord
import requests
from PIL import Image, ImageDraw, ImageFont
from bs4 import BeautifulSoup
from discord import app_commands
from discord.ext import commands

from fonctions import equal_games
from shared import dico

logger = logging.getLogger(__name__)

@commands.command()  # send a random word from the dico, the first to write it wins
async def game(ctx):
    bot = ctx.bot
    logger.info(f"{ctx.author.name} - ")
    mot = dico.random_word()
    text = f"Le premier à écrire **{mot}** a gagné"
    logger.info(f"A joué au jeu en devinant {mot}, ")
    reponse = await ctx.send(text)

    if ctx.author == bot.user:
        return

    def check(m):
        return m.content == mot and m.channel == ctx.channel

    try:
        msg = await bot.wait_for("message", timeout=60.0, check=check)
    except asyncio.TimeoutError:
        await reponse.add_reaction("☹")
    else:
        user = getattr(msg.author, 'nick', None) or msg.author.name
        text = f"**{user}** a gagné !"
        logger.info(f"{user} a gagné")
        await ctx.send(text)


@commands.command()
@commands.cooldown(1, 10, commands.BucketType.user)  # 1 use per 10 seconds (image generation)
async def master(ctx, *text):
    logger.info(
        f"{ctx.author.name} - A demandé un meme master ")
    text = " ".join(text)
    if not len(text) or text.count(",") != 2:
        text = ["add 3", "f*cking terms", "splited by ,"]
    else:
        text = text.split(",")
        for term in text:
            if len(term) not in range(1, 20):
                text = ["add terms", "between", "1 and 20 chars"]
                break
    img = Image.open("images/master.jpg")

    fonts = [
        ImageFont.truetype("fonts/Impact.ttf", 26),
        ImageFont.truetype("fonts/Impact.ttf", 18),
        ImageFont.truetype("fonts/Impact.ttf", 22),
    ]

    sizes = []

    for i in range(len(fonts)):
        bbox = fonts[i].getbbox(text[i])
        sizes.append(bbox[2] - bbox[0])  # width = right - left

    draw = ImageDraw.Draw(img)

    draw.text(
        xy=(170 - (sizes[0]) / 2, 100),
        text=text[0],
        fill=(255, 255, 255),
        font=fonts[0],
    )
    draw.text(
        xy=(250 - (sizes[1]) / 2, 190),
        text=text[1],
        fill=(255, 255, 255),
        font=fonts[1],
    )
    draw.text(
        xy=(330 - (sizes[2]) / 2, 280),
        text=text[2],
        fill=(255, 255, 255),
        font=fonts[2],
    )
    logger.info(f"avec le texte : {text}")
    img.save("images/mastermeme.jpg")
    await ctx.send(file=discord.File("images/mastermeme.jpg"))


@commands.command()
@commands.cooldown(1, 10, commands.BucketType.user)  # 1 use per 10 seconds (image generation)
async def presentation(ctx, *base):
    logger.info(
        f"{ctx.author.name} - A demandé un meme presentation ",
    )
    base = " ".join(base)
    if not len(base):
        base = "add something dude"
    elif len(base) > 200:
        base = "less text bro, i'm not Word"

    text = [""]
    count = j = 0
    for i in range(len(base)):
        if (j > 20 and base[i] == " ") or j > 30:
            text.append(base[i])
            count += 1
            j = 0
        else:
            j += 1

        text[count] += base[i]
    img = Image.open("images/presentation.png")

    font = ImageFont.truetype("fonts/Impact.ttf", 28)
    count += 1
    draw = ImageDraw.Draw(img)
    for i in range(len(text)):
        bbox = font.getbbox(text[i])
        width = bbox[2] - bbox[0]  # right - left
        height = bbox[3] - bbox[1]  # bottom - top
        draw.text(
            xy=(335 - width / 2, 170 + i * height - 10 * count),
            text=text[i],
            fill=(0, 0, 0),
            font=font,
        )

    img.save("images/presentationmeme.png")
    logger.info(f"avec le texte : {text}")
    await ctx.send(file=discord.File("images/presentationmeme.png"))


@commands.command()
@commands.cooldown(1, 60, commands.BucketType.channel)  # 1 use per 60 seconds per channel (to avoid spam)
async def amongus(ctx):
    bot = ctx.bot
    logger.info(
        f"{ctx.author.name} - A demandé une game Among Us {ctx.guild.name}"
    )

    tour = 0
    while 1:
        tour += 1
        message = "Réagis avec ✅ pour jouer !"
        totalTime = 60
        timeLeft = totalTime
        firstMessage = await ctx.send(
            f"Réagis avec ✅ pour jouer ! Il reste {timeLeft} sec")

        yes = "✅"

        await firstMessage.add_reaction(yes)

        for _ in range(totalTime):
            await asyncio.sleep(1)
            timeLeft -= 1
            await firstMessage.edit(content=message +
                                            f" Il reste {str(timeLeft)} sec")
        await firstMessage.edit(content="Inscriptions fermées !")

        firstMessage = await firstMessage.channel.fetch_message(firstMessage.id
                                                                )
        users = set()
        for reaction in firstMessage.reactions:

            if str(reaction.emoji) == yes:
                async for user in reaction.users():
                    users.add(user)

        ids = []
        bot_id = bot.user.id if bot.user else None
        for user in users:
            if user.id != bot_id:
                ids.append(user.id)
        random.shuffle(ids)
        if len(ids) < 5:
            if len(ids) == 0:
                await firstMessage.add_reaction("😭")
                await firstMessage.add_reaction("💔")
                await firstMessage.add_reaction("😢")
            else:
                await ctx.send("En dessous de 5 joueurs on va avoir du mal...")
        else:
            playersID = equal_games(ids)
            color = [
                0x0000FF,
                0x740001,
                0x458B74,
                0x18EEFF,
                0xEAE4D3,
                0xFF8100,
                0x9098FF,
                0xFF90FA,
                0xFF1443,
                0xFF1414,
                0x7FFFD4,
                0x05FF3C,
                0x05FFA1,
            ]
            text = f"**Partie n°{str(tour)} ---- {len(ids)} joueurs**"
            await ctx.send(text)
            for i in range(len(playersID)):
                y = 0
                embed = discord.Embed(title=f"**Equipe n°{str(i + 1)}**",
                                      color=random.choice(color))
                embed.set_thumbnail(
                    url=
                    "https://tse1.mm.bing.net/th?id=OIP.3WhrRCJd4_GTM2VaWSC4SAAAAA&pid=Api"
                )

                for user in playersID[i]:
                    y += 1
                    embed.add_field(name=f"Joueur {str(y)}",
                                    value=f"<@!{str(user)}>",
                                    inline=True)
                await ctx.send(embed=embed)
            await ctx.send("**NEXT** pour relancer\n**END** poure terminer")

        def check(m):
            id_list = [
                321216514986606592,
                359743894042443776,
                135784465065574401,
                349548485797871617,
            ]
            return ((m.content == "NEXT" or m.content == "END")
                    and m.channel == ctx.channel and m.author.id in id_list)

        try:
            if len(ids) == 0:
                msg = await bot.wait_for("message", timeout=60.0, check=check)
            else:
                msg = await bot.wait_for("message",
                                         timeout=3600.0,
                                         check=check)
            if msg.content == "END":
                await ctx.send("**Fin de la partie...**")
                break
        except asyncio.TimeoutError:
            await ctx.send("**Fin de la partie...**")
            break
    logger.info(
        f"{ctx.author.name} - La game Among Us a prit fin {ctx.guild.name}"
    )


@app_commands.command(name="ask", description="Déclenche une petite activité aléatoire")
async def ask(ctx: discord.Interaction, text: typing.Optional[str]):
    if text == "" or text is None:
        await ctx.response.send_message("Pose une question andouille")
        return

    if len(text) < 4:
        await ctx.response.send_message("Je vais avoir du mal à te répondre là 🤔")
        return

    if text[len(text) - 1] != "?":
        await ctx.response.send_message("C'est pas une question ça tu sais ?")
        return

    counter = 0
    for letter in text:
        counter += ord(letter)

    today = date.today()
    day = today.strftime("%d")
    month = today.strftime("%m")

    counter += ctx.user.id + int(day) + int(month)

    responses = [
        "Bah oui",
        "Qui sait ? 👀",
        "Absolument pas. Non. Jamais.",
        "Demande à ta mère",
        "Bientôt, tkt frr",
        "https://media.tenor.com/iOoe4V8Va6YAAAAM/well-yes-but-actually-no-meme.gif",
        "Peut-être bien écoute",
        "Carrément ma poule",
        "VREUUUUUUMENT pas",
        "Oublie ça tout de suite",
        "Bah bien sûr, pourquoi tu demandes enfin ?"
    ]

    await ctx.response.send_message(f"> {text}\n" + responses[counter % len(responses)])
    guild_name = ctx.guild.name if ctx.guild else "DM"
    logger.info(f"{ctx.user.name} - {guild_name} - A demandé '{text}' : " + responses[counter % len(responses)])


@app_commands.command(name="skin", description="Minecraft ?")
async def skin(ctx: discord.Interaction):
    url = "https://mskins.net"
    await ctx.response.defer()  # Discord only waits 3 seconds for a first answer
    try:
        response = await asyncio.to_thread(requests.get, url + "/en/skins/random", timeout=8)
        soup = BeautifulSoup(response.text, "html.parser")
        anchors = soup.find_all("a")
        if len(anchors) <= 62:
            raise ValueError(f"Page structure inattendue ({len(anchors)} ancres)")
        tag = anchors[62]
        img_tag = tag.find("img")
        img = str(img_tag["src"]) if img_tag else ""
        author = img.split("/")[-1].split("-")[0] if img else "Unknown"
        embed = discord.Embed(
            description="Skin of %s" % author,
            title="Random minecraft skin",
            color=0xECCE8B,
            url=url + "/en/skins/random",
        )
        embed.set_thumbnail(
            url=
            "https://imagepng.org/wp-content/uploads/2017/08/minecraft-icone-icon.png"
        )
        embed.set_author(
            name=author,
            url=tag.get("href", url),
            icon_url=
            "https://cdn.discordapp.com/avatars/653563141002756106/5e2ef5faf8773b5216aca6b8923ea87a.png",
        )
        embed.set_image(url=url + img)
        embed.set_footer(text="%s - by mskins.net" % author)
        await ctx.followup.send("Get skinned", embed=embed)
    except Exception as e:
        logger.error(f"Skin command error: {e}")
        await ctx.followup.send("Impossible de charger un skin pour l'instant 😔")


@app_commands.command(name="chat", description="😺")
async def chat(ctx: discord.Interaction):
    url = "https://api.thecatapi.com/v1/images/search?limit=1"
    await ctx.response.defer()

    try:
        response = await asyncio.to_thread(requests.get, url, timeout=8)

        cat_url = response.json()[0]["url"]

        embed = discord.Embed(
            title=random.choice(
                ["Take that cat", "Meow", "Je préfère les chiens, mais bref vasy", "A quand les pandas ?",
                 "Regarde comme il est pips", "j'suis sur qu'il est gros"]),
            color=0xffffff,
            url=cat_url,
        )
        embed.set_author(
            name=ctx.user.display_name,
            icon_url=ctx.user.avatar.url if ctx.user.avatar else None,
        )
        embed.set_image(url=cat_url)
        embed.set_footer(text="chat - by thecatapi.com")
        await ctx.followup.send("😺", embed=embed)
    except Exception as e:
        logger.error(f"Chat command error: {e}")
        await ctx.followup.send("Pas de chat, j'ai un problème... Désolé :(")


@app_commands.command(name="activity", description="Déclenche une petite activité aléatoire")
async def activity(ctx: discord.Interaction, participants: int):
    url = "https://bored-api.appbrewery.com/filter"
    if participants > 0:
        url += f"?participants={participants}"

    await ctx.response.defer()
    try:
        response = await asyncio.to_thread(requests.get, url, timeout=6)
        data = response.json()
        if not isinstance(data, list) or len(data) == 0:
            await ctx.followup.send("Aucune activité trouvée pour ces critères 😕")
            return
        activity = random.choice(data)
        author = ctx.user.display_name
        embed = discord.Embed(
            title=activity['activity'],
            color=0xECCE8B,
            url=activity['link'],
        )
        embed.add_field(name="Type", value=activity['type'])
        embed.add_field(name="Participants", value=activity['participants'])
        embed.set_author(
            name=author,
            url=url,
            icon_url=
            "https://cdn.discordapp.com/avatars/653563141002756106/5e2ef5faf8773b5216aca6b8923ea87a.png",
        )
        embed.set_footer(text="provided by bored-api.appbrewery.com")
        await ctx.followup.send(embed=embed)
    except Exception as e:
        logger.error(f"Activity command error: {e}")
        await ctx.followup.send("Nan ca fonctionne, pas avec ces arguments à prior, c'est balo")


async def setup(bot):
    for command in (game, master, presentation, amongus):
        bot.add_command(command)
    for command in (ask, skin, chat, activity):
        bot.tree.add_command(command)
