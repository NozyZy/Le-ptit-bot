"""Useful (or almost) commands: numbers, polls, words, links."""
import asyncio
import logging
import math
import random

import discord
from discord import app_commands
from discord.ext import commands

from config import INVITE_URL
from fonctions import IS_PRIME_LIMIT, crypting, facto, is_prime, nbInStr, strToInt
from shared import dico

logger = logging.getLogger(__name__)

# Discord messages are capped at 2000 characters
MAX_RESULT_DIGITS = 1990
# Most words sent by --randomWord: every word of the dico is under 27 characters,
# so the answer always fits in one message
MAX_RANDOM_WORDS = 70
# Biggest network accepted by --dhcp (a /22)
DHCP_MAX_ADDRESSES = 1024
nbprime: int = 0
# Last line of txt/primes.txt: no need to load the 97 MB file to know it
BIGGEST_PRIME = 187465331
nbprime_lock = asyncio.Lock()


@commands.command(name="help")  # add the new commands here, but not the reactions
async def help_command(ctx):
    logger.info(f"{ctx.author.name} - A demandé de l'aide")
    await ctx.send(
        "**F** to pay respect\n"
        "**--addBranlette** pour ajouter une expression de branlette et **branle** pour en avoir une\n"
        "**--addInsult** pour ajouter des insultes et **tg** pour te faire insulter\n"
        "**--amongus** pour lancer une partie Among Us\n"
        "**--appel** puis le pseudo de ton pote pour l'appeler (admin only)\n"
        "**--calcul** *nb1* (+, -, /, *, ^, !) *nb2* pour avoir un calcul adéquat\n"
        "**--clear** *nb* pour supprimer *nb* messages\n"
        "**--crypt** pour chiffrer/déchiffrer un message César (décalage)\n"
        "**--deletestarter** pour supprimer ton starter\n"
        "**--dhcp** *range* pour une activité d'attribution d'IPs\n"
        "**--dico** pour connaître le nombre de mots dans mon dictionnaire\n"
        "**--game** pour jouer au jeu du **clap**\n"
        "**--invite** pour savoir comment m'inviter\n"
        "**--isPrime** *nb* pour tester si *nb* est premier\n"
        "**--p4** pour jouer au Puissance 4 en **versus**\n"
        "**--p4 pve** pour jouer contre le bot (difficulté normale)\n"
        "**--p4 pve [facile,moyen,difficile]** pour choisir la difficulté\n"
        "**--p4 pve [offensif,equilibre,defensif]** pour choisir la configuration\n"
    )
    await ctx.send(
        "**--poll** ***question***, *prop1*, *prop2*,..., *prop10* pour avoir un sondage de max 10 propositions\n"
        "**--presentation** et **--master** pour créer des memes\n"
        "**--prime** *nb* pour avoir la liste de tous les nombres premiers jusqu'a *nb* au minimum\n"
        "**--randint** *nb1*, *nb2* pour avoir un nombre aléatoire entre ***nb1*** et ***nb2***\n"
        "**--random** pour écrire 5 mots aléatoires\n"
        "**--rename** *nouveau_nom* pour changer mon nom sur ce serveur (admin only)\n"
        "**--repeat** pour que je répète ce qui vient après l'espace\n"
        "**--resetname** pour remettre mon nom par défaut (admin only)\n"
        "**--serverInfo** pour connaître les infos du server\n"
        "**--sexe** pour voir la liste des mots déclencheurs\n"
        "**--sexestats** pour voir tes statistiques 🍆\n"
        "En slash : **/meteo**, **/rappel**, **/rappels**, **/anniversaire**, **/echange**, **/profil**, **/pokedex**\n"
        "Et je risque de réagir à tes messages, parfois de manière... **Inattendue** 😈"
    )


@commands.command()  # repeat the 'text', and delete the original message
async def repeat(ctx, *text):
    if not text:
        await ctx.send("Répéter quoi ? Écris quelque chose après la commande")
        return
    logger.info(f"{ctx.author.name} - A demandé de répéter un message")
    try:
        await ctx.message.delete()
    except (discord.Forbidden, discord.NotFound):
        pass  # no permission (or private message), or already deleted: repeat anyway
    await ctx.send(" ".join(text))


@commands.command()  # show the number of people in the server, and its name
async def serverinfo(ctx):
    server = ctx.guild
    nbUsers = server.member_count
    text = f"Le serveur **{server.name}** contient **{nbUsers}** personnes !"
    logger.info(f"{ctx.author.name} - A demandé les infos du serveur {server.name}")
    await ctx.send(text)


@commands.command()  # send the 26 possibilites of a ceasar un/decryption
async def crypt(ctx, *text):
    if len(text) == 0:
        await ctx.send("Rentre un message à crypter/décrypter")
        logger.info(f"{ctx.author.name} - A demandé de crypter sans rentrer de message")
        return
    mot = " ".join(text)
    try:
        await ctx.message.delete()
    except (discord.Forbidden, discord.NotFound):
        pass  # no permission (or private message), or already deleted: answer anyway
    logger.info(f"{ctx.author.name} - A demandé de crypter un message")
    await ctx.send(f"||{mot}|| :\n" + crypting(mot))


@commands.command()  # send a random integer between two numbers, or 1 and 0
async def randint(ctx, *text):
    logger.info(f"{ctx.author.name} - ")
    tab = []
    MESSAGE = "".join(text)
    nb2 = 0
    i = 0
    while i < len(MESSAGE) and MESSAGE[i] != ",":
        if 48 <= ord(MESSAGE[i]) <= 57:
            tab.append(MESSAGE[i])
        i += 1

    if len(tab) == 0:
        await ctx.send("Rentre un nombre banane")
        logger.info("A demandé un nombre aléatoire sans donner d'encadrement")
        return

    nb1 = strToInt(tab)

    if i != len(MESSAGE):
        nb2 = strToInt(list=nbInStr(MESSAGE, i, len(MESSAGE)))

    if nb1 == nb2:
        text = f"Bah {str(nb1)} du coup... 🙄"
        await ctx.send(text)
        logger.info(f"A demandé le nombre {nb1}")
        return
    if nb2 < nb1:
        temp = nb2
        nb2 = nb1
        nb1 = temp

    rd = random.randint(nb1, nb2)
    logger.info(f"A généré un nombre aléatoire [|{nb1}:{nb2}|] = {rd}")
    await ctx.send(rd)


@commands.command()  # do a simple calcul of 2 numbers and 1 operator (or a fractionnal)
@commands.cooldown(3, 5, commands.BucketType.user)  # 3 uses per 5 seconds
async def calcul(ctx, *text):
    logger.info(f"{ctx.author.name} - ")
    tab = []
    symbols = ["-", "+", "/", "*", "^", "!"]
    Message = "".join(text)
    Message = Message.lower()
    nb2 = i = rd = 0

    if "infinity" in Message:
        text = ""
        for i in range(1999):
            text += "9"
        await ctx.send(text)
        logger.info("A demandé de calculer l'infini")
        return

    while i < len(Message) and 48 <= ord(Message[i]) <= 57:
        if 48 <= ord(Message[i]) <= 57:
            tab.append(Message[i])
        i += 1

    if len(tab) == 0:
        await ctx.send("Rentre un nombre banane")
        logger.info("A demandé de calculer sans rentrer de nombre")
        return

    if i == len(Message) or Message[i] not in symbols:
        await ctx.send("Rentre un symbole (+, -, *, /, ^, !)")
        logger.info("A demandé de calculer sans rentrer de symbole")
        return

    symb = Message[i]

    nb1 = strToInt(tab)

    if symb == "!":
        if nb1 > 805:  # 806! no longer fits in a 2000 characters message
            await ctx.send("805! maximum, désolé 🤷‍♂️")
            logger.info("A demandé de calculer plus de 805! (trop long pour Discord)")
            return
        rd = facto(nb1)
        text = str(nb1) + "! =" + str(rd)
        await ctx.send(text)
        logger.info(f"A demandé de calculer {text}")
        return

    if i != len(Message):
        tab = nbInStr(Message, i, len(Message))

        if len(tab) == 0:
            await ctx.send("Rentre un deuxième nombre patate")
            logger.info("A demandé de calculer sans reentrer de deuxième nombre")
            return

        nb2 = strToInt(tab)

    if symb == "+":
        rd = nb1 + nb2
    elif symb == "-":
        rd = nb1 - nb2
    elif symb == "*":
        rd = nb1 * nb2
    elif symb == "/":
        if nb2 == 0:
            await ctx.send("±∞")
            logger.info("A demandé de calculer une division par 0 (le con)")
            return
        rd = float(nb1 / nb2)
    elif symb == "^":
        # Refuse before computing: a huge power freezes the whole bot
        if nb1 > 1 and nb2 * math.log10(nb1) > MAX_RESULT_DIGITS:
            await ctx.send("Le résultat est trop grand pour Discord, calcule ça chez toi 🤯")
            logger.info(f"A demandé de calculer {nb1}^{nb2} (refusé, trop grand)")
            return
        rd = nb1 ** nb2
    text = str(nb1) + str(symb) + str(nb2) + "=" + str(rd)
    if len(text) > 2000:
        await ctx.send("Le résultat est trop long pour tenir dans un message 🤷‍♂️")
        logger.info("A demandé un calcul dont le résultat est trop long")
        return
    logger.info(text)
    logger.info(f"A demandé de calculer {text}")
    await ctx.send(text)


@commands.command(
)  # create a reaction poll with a question, and max 10 propositions
async def poll(ctx, *text):
    logger.info(f"{ctx.author.name} - ")
    tab = []
    Message = " ".join(text)
    text = ""
    for i in range(len(Message)):
        if Message[i] == ",":
            tab.append(text)
            text = ""
        elif i == len(Message) - 1:
            text += Message[i]
            tab.append(text)
        else:
            text += Message[i]
    if len(tab) <= 1:
        await ctx.send(
            "Ecris plusieurs choix séparés par des virgules, c'est pas si compliqué que ça..."
        )
        logger.info("A demandé un poll sans choix")
        return
    if len(tab) > 11:
        await ctx.send("Ca commence à faire beaucoup non ?... 10 max ca suffit"
                       )
        logger.info("A demandé un poll e plus de 10 choix")
        return
    text = ""
    logger.info("A demandé un poll avec : ")
    for i in range(len(tab)):
        logger.info(tab[i])
        if i == 0:
            text += "❓"
        elif i == 1:
            text += "\n1️⃣"
        elif i == 2:
            text += "\n2️⃣"
        elif i == 3:
            text += "\n3️⃣"
        elif i == 4:
            text += "\n4️⃣"
        elif i == 5:
            text += "\n5️⃣"
        elif i == 6:
            text += "\n6️⃣"
        elif i == 7:
            text += "\n7️⃣"
        elif i == 8:
            text += "\n8️⃣"
        elif i == 9:
            text += "\n9️⃣"
        elif i == 10:
            text += "\n🔟"
        text += tab[i]

    reponse = await ctx.send(text)
    for i in range(len(tab)):
        if i == 1:
            await reponse.add_reaction("1️⃣")
        elif i == 2:
            await reponse.add_reaction("2️⃣")
        elif i == 3:
            await reponse.add_reaction("3️⃣")
        elif i == 4:
            await reponse.add_reaction("4️⃣")
        elif i == 5:
            await reponse.add_reaction("5️⃣")
        elif i == 6:
            await reponse.add_reaction("6️⃣")
        elif i == 7:
            await reponse.add_reaction("7️⃣")
        elif i == 8:
            await reponse.add_reaction("8️⃣")
        elif i == 9:
            await reponse.add_reaction("9️⃣")
        elif i == 10:
            await reponse.add_reaction("🔟")


@commands.command()  # find and send all the prime numbers until 14064991, can calcul above but can't send it (8Mb limit)
@commands.cooldown(1, 30, commands.BucketType.user)  # 1 use per 30 seconds (intensive calculation)
async def prime(ctx, nb: int):
    global nbprime
    logger.info(f"{ctx.author.name} - ")
    if nb < 2:
        await ctx.send("Tu sais ce que ca veut dire 'prime number' ?")
        logger.info("A demandé de calculer un nombre premier en dessous de 2")
        return
    async with nbprime_lock:
        if nbprime > 2:
            await ctx.send("Attends quelques instants stp, je suis occupé...")
            logger.info(f"A demandé trop de prime -> {nbprime}")
            return
        nbprime += 1
    try:
        biggest = BIGGEST_PRIME
        text = ""
        ratio_max = 1.02
        n_max = int(biggest * ratio_max)
        logger.info(f"nb={nb}, biggest={biggest}, n_max={n_max}")

        if nb > biggest:
            if biggest % 2 == 0:
                biggest -= 1
            if nb <= n_max:
                await ctx.send("Primo no")
                return
            else:
                text = f"Ca va me prendre trop de temps, on y va petit à petit, ok ? (max : {int(n_max)})"
                await ctx.send(text)
        else:
            text = f"Tous les nombres premiers jusqu'a 14064991 (plus grand : {biggest})"
            await ctx.send(text, file=discord.File("txt/prime.txt"))
    finally:
        async with nbprime_lock:
            nbprime -= 1
    logger.info(f"A demandé de calculer tous les nombres premiers juqu'à {nb}")


@app_commands.command(name="isprime", description="Es-tu prime ?")
@discord.app_commands.checks.cooldown(2, 5)  # 2 uses per 5 seconds per user
async def isPrime_slash(interaction: discord.Interaction, nb: int):
    if nb >= IS_PRIME_LIMIT:
        await interaction.response.send_message(
            "C'est trop gros, ca va tout casser, demande à papa Google :D", ephemeral=True)
        logger.info("too big")
    elif await is_prime(nb):
        await interaction.response.send_message(f"👍")
        logger.info("oui")
    else:
        await interaction.response.send_message(f"👎")
        logger.info("non")


@commands.command()  # find if 'nb' is a prime number, reacts to the message
@commands.cooldown(2, 5, commands.BucketType.user)  # 2 uses per 5 seconds
async def isPrime(ctx, nb: int):
    logger.info(
        f"{ctx.author.name} - A demandé si {nb} est premier : ",
    )
    if nb >= IS_PRIME_LIMIT:
        await ctx.send(
            "C'est trop gros, ca va tout casser, demande à papa Google :D")
        logger.info("too big")
    elif await is_prime(nb):
        await ctx.message.add_reaction("👍")
        logger.info("oui")
    else:
        await ctx.message.add_reaction("👎")
        logger.info("non")


@commands.command(name="random")  # send 5 random words from the dico
async def random_sentence(ctx):
    logger.info(f"{ctx.author.name} - A généré une phrase aléatoire")
    text = " ".join(random.sample(dico.words, 5)) + "."
    await ctx.send(text[0].upper() + text[1:])


@commands.command(name="dico")  # send the number of words stocked in the dico
async def dico_size(ctx):
    logger.info(f"{ctx.author.name} - A compté le nombre de mots du dico")
    await ctx.send(f"J'ai actuellement {len(dico)} mots enregistrés, nickel")


@commands.command()  # send 'nb' random words of the dico, can repeat itself
@commands.cooldown(3, 5, commands.BucketType.user)  # 3 uses per 5 seconds
async def randomWord(ctx, nb: int):
    if not 1 <= nb <= MAX_RANDOM_WORDS:
        await ctx.send(f"Entre 1 et {MAX_RANDOM_WORDS} mots, pas plus, pas moins")
        return
    logger.info(
        f"{ctx.author.name} - A demandé {nb} mots aléatoires dans le dico : ",
    )
    text = ""
    for i in range(nb):
        text += dico.random_word()
        if i != nb - 1:
            text += " "
    text += "."
    if text:
        text = text[0].upper() + text[1:]
    logger.info(text)
    await ctx.send(text)


@app_commands.command(name="search", description="Cherche un mot dans mon dictionnaire")
async def search(ctx: discord.Interaction, mot: str):
    guild_name = ctx.guild.name if ctx.guild else "DM"
    if mot.lower() in dico:
        await ctx.response.send_message(f"Yup, j'ai la connaissance du terme \"{mot}\"")
        logger.info(f"{ctx.user.name} - {guild_name} - A demandé si '{mot}' existe, eh bien oui")
    else:
        await ctx.response.send_message(f"De quoi tu me parles ? C'est quoi \"{mot}\" ?")
        logger.info(f"{ctx.user.name} - {guild_name} - A demandé si '{mot}' existe, bah non")


@app_commands.command(name="invite", description="Vasy invite moi sur un autre serveur, on s'emmerde ici")
async def invite(ctx: discord.Interaction):
    guild_name = ctx.guild.name if ctx.guild else "DM"
    logger.info(
        f"{ctx.user.name} - A demandé une invitation dans le serveur {guild_name}"
    )
    await ctx.response.send_message(
        "Invitez-moi 🥵 !\n"
        f"{INVITE_URL}"
    )


@app_commands.command(name="github", description="Tiens prends mon lien github")
async def github(ctx: discord.Interaction):
    await ctx.response.send_message("Mais avec plaisir !\nhttps://github.com/NozyZy/Le-ptit-bot")


@commands.command()
@commands.cooldown(1, 60, commands.BucketType.channel)  # 1 use per 60 seconds per channel
async def dhcp(ctx, ip_range: str):
    bot = ctx.bot
    import ipaddress

    try:
        network = ipaddress.IPv4Network(ip_range)
        # Never build the full list of addresses: a /8 alone takes more than 1 GB of RAM
        if network.num_addresses > DHCP_MAX_ADDRESSES:
            await ctx.send(f"Doucement, {network.num_addresses} adresses c'est trop, je m'arrête à un /22 "
                           f"({DHCP_MAX_ADDRESSES} adresses)")
            return
        ips = [str(ip) for ip in network]
        gateway = ips.pop(0)
    except ipaddress.AddressValueError:
        await ctx.send(
            "Tu sais ce que c'est un CIDR ? En gros mets une IP et son masque quoi #IngénieurInformaticien (eg. 192.168.1.0/24)")
        return
    except ValueError:
        await ctx.send("Je pense que tu t'es trompé sur ta range IP mon grand... (eg. 192.168.1.0/24)")
        return

    if ips:
        message = "Réagis avec ✅ pour obtenir une ip !"
        totalTime = 45
        timeLeft = totalTime
        firstMessage = await ctx.send(
            f"Réagis avec ✅ pour obtenir une ip ! Il reste {timeLeft} sec")

        yes = "✅"

        await firstMessage.add_reaction(yes)

        for _ in range(totalTime):
            await asyncio.sleep(1)
            timeLeft -= 1
            await firstMessage.edit(content=message +
                                            f" Il reste {str(timeLeft)} sec")
        await firstMessage.edit(content="Haha y'a plus d'IP !")

        firstMessage = await firstMessage.channel.fetch_message(firstMessage.id)
        users = set()
        for reaction in firstMessage.reactions:

            if str(reaction.emoji) == yes:
                bot_id = bot.user.id if bot.user else None
                async for user in reaction.users():
                    if user.id != bot_id:
                        users.add(user)
        text = """
        Suis les étapes suivantes :
        - Paramètres **Ethernet**
            - Paramètres **IP** : modifier
        - Manuel
        - IPv4 : **activé**
        - Adresse ip **{0}**
        - **SI WINDOWS 11 :**
            - Préfixe sous-réseaux : **{1}**
        - **SI WINDOWS 10 :**
            - Longueur du préfixe sous-réseaux : **{2}**
        - Passerelle : **{3}**
        """

        for user in users:
            if not ips:
                await ctx.send("Plus d'IP disponibles pour les retardataires, désolé 🤷")
                break
            ip = ips.pop(0)
            await user.send(text.format(ip, network.netmask, network.prefixlen, gateway))
    else:
        await ctx.send("Sah ya plus d'IP")


async def setup(bot):
    for command in (help_command, random_sentence, dico_size, repeat, serverinfo, crypt, randint, calcul, poll, prime, isPrime, randomWord, dhcp):
        bot.add_command(command)
    for command in (isPrime_slash, search, invite, github):
        bot.tree.add_command(command)
