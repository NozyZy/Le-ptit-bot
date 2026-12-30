"""Reactions to the messages: everything the bot answers without being asked."""
import asyncio
import io
import json
import logging
import math
import os
import random
import re
from datetime import date

import discord
import requests
import Tyradex
from PIL import Image, ImageDraw, ImageFont
from discord import app_commands
from discord.ext import commands

from fonctions import findAndReplace
from pokedex_logic import TOTAL_BADGES, TOTAL_SPECIES
from shared import dico
from storage import atomic_write_json, atomic_write_text

logger = logging.getLogger(__name__)

with open("txt/sexe.txt", "r", encoding="utf-8") as sexeFile:
    sexe_words = sexeFile.read().split("\n")
    sexe_words = [w for w in sexe_words if w]

with open("txt/tg.txt", "r+") as tgFile:
    nbtg: int = int(tgFile.readlines()[0])

# Lock to protect nbtg from race conditions
nbtg_lock = asyncio.Lock()

# Tracking of "god" requests per user per day
# Format: {user_id: {"date": "YYYY-MM-DD", "count": int}}
god_requests = {}

# Tracking of sexe word usage per user per day
# Format: {user_id: {"date": "YYYY-MM-DD", "count": int}}
sexe_requests = {}

# List of all Pokémon names
ALL_POKEMONS = []
POKEMON_CACHE_FILE = "data/pokemon_cache.json"


# Load server names from file
def load_server_names():
    try:
        with open("txt/server_names.txt", "r") as f:
            lines = f.readlines()
            names = {}
            for line in lines:
                if ":" in line:
                    server_id, name = line.strip().split(":", 1)
                    names[server_id] = name
            return names
    except FileNotFoundError:
        return {}


# Save server names to file
def save_server_names(server_names):
    atomic_write_text("txt/server_names.txt",
                      "".join(f"{server_id}:{name}\n" for server_id, name in server_names.items()))


server_names = load_server_names()


# Load OneCOPS counter from file
def load_onecops_counter():
    try:
        with open("txt/onecops_counter.txt", "r") as f:
            return int(f.read().strip())
    except (FileNotFoundError, ValueError):
        return 0


# Save OneCOPS counter to file
def save_onecops_counter(count):
    atomic_write_text("txt/onecops_counter.txt", str(count))


# Load sexe stats from file
def load_sexe_stats():
    try:
        with open("data/sexe_stats.txt", "r") as f:
            stats = {}
            for line in f:
                if line.strip():
                    parts = line.strip().split(":")
                    if len(parts) == 3:
                        user_id, date, size = parts
                        if user_id not in stats:
                            stats[user_id] = []
                        stats[user_id].append({"date": date, "size": int(size)})
            return stats
    except FileNotFoundError:
        return {}


# Save sexe stats to file
def save_sexe_stats(stats):
    atomic_write_text("data/sexe_stats.txt", "".join(
        f"{user_id}:{entry['date']}:{entry['size']}\n"
        for user_id, entries in stats.items()
        for entry in entries))


# Sexe stats history per user
# Format: {user_id: [{"date": "YYYY-MM-DD", "size": int}, ...]}
sexe_stats = load_sexe_stats()


# Load Pokémon cache from file
def load_pokemon_cache():
    try:
        with open(POKEMON_CACHE_FILE, "r", encoding="utf-8") as f:
            cache = json.load(f)
            logger.info(f"Fetched {len(cache)} pokémon from cache")
            return cache
    except:
        logger.error("Failed to load pokemon cache")
        return []


# Save Pokémon cache to file
def save_pokemon_cache(data):
    atomic_write_json(POKEMON_CACHE_FILE, data)


# Build Pokepedia URL for a given Pokémon name + mega + forms handling
def build_pokepedia_url(pokemon_name: str) -> str:
    base_name = pokemon_name.lower()

    return f"https://www.pokepedia.fr/" + base_name


# French month names
FRENCH_MONTHS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre"
]


# Fruits & vegetables → corresponding emoji, loadede from database/fruit/fruits.json.
def load_fruits_emojis():
    try:
        with open("database/fruit/fruits.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        logger.error(f"Impossible de charger fruits.json : {e}")
        return {}


FRUITS_LEGUMES_EMOJIS = load_fruits_emojis()


def get_fruit_emojis(text: str, limit: int = 5) -> list:
    """
    Returns a list of fruit/vegetable emojis mentioned
    """
    found = []
    working = text
    for word, emoji in FRUITS_LEGUMES_EMOJIS.items():
        pattern = r"\b" + re.escape(word) + r"s?\b"
        if re.search(pattern, working):
            if emoji not in found:
                found.append(emoji)
            working = re.sub(pattern, " ", working)
        if len(found) >= limit:
            break
    return found


async def prepare(bot):
    """Runs when the bot is connected: status, saved names and Pokémon list."""
    global ALL_POKEMONS

    await bot.change_presence(activity=discord.Game(
        name=f"insulter {nbtg} personnes"))

    # Apply saved names to servers
    for guild in bot.guilds:
        if str(guild.id) in server_names:
            try:
                await guild.me.edit(nick=server_names[str(guild.id)])
                logger.info(f"Applied saved name '{server_names[str(guild.id)]}' to server {guild.name}")
            except discord.Forbidden:
                logger.warning(f"No permission to change nickname in server {guild.name}")


    try:
        # Get total count of pokemons from API
        all_tyradex = await asyncio.to_thread(Tyradex.Pokemon.all)
        api_count = len(all_tyradex)

        cached_pokemons = load_pokemon_cache()

        # Check if cache is outdated => don't have the last pokemons
        if len(cached_pokemons) != api_count:
            logger.info(f"Cache Pokémon obsolète → mise à jour ({len(cached_pokemons)} => {api_count})")

            ALL_POKEMONS = [
                {
                    "name": getattr(p.name, "fr", "Inconnu"),
                    "id": getattr(p, "pokedex_id", 0),
                    "image": getattr(p.sprites, "regular", None),
                    "shiny_image": getattr(p.sprites, "shiny", None),
                    "type": p.types[0].name.lower() if p.types else "unknown"
                }
                for p in all_tyradex
            ]

            save_pokemon_cache(ALL_POKEMONS)

            logger.info(f"Cache mis à jour ({len(ALL_POKEMONS)} pokémons)")

        else:
            logger.info("Cache Pokémon à jour.")
            ALL_POKEMONS = cached_pokemons

    except Exception as e:
        logger.error(f"Erreur preload : {e}")

        # fallback sécurité
        ALL_POKEMONS = load_pokemon_cache()

        if not ALL_POKEMONS:
            logger.critical("Aucun cache Pokémon disponible !")


# Get every message sent, stocked in 'message'
async def handle_message(bot, message):
    global nbtg
    global ALL_POKEMONS

    channel = message.channel
    MESSAGE = message.content.lower()
    rdnb = random.randint(1, 5)
    today = date.today()
    day = today.strftime("%d")
    month = today.strftime("%m")
    year = today.strftime("%y")
    user = message.author

    # Ignore code blocks
    if "```" in MESSAGE:
        return

    if message.author == bot.user:  # we don't want the bot to repeat itself
        return

    if message.author.bot: return

    # Private messages: commands only, the reactions below need a server
    if message.guild is None:
        await bot.process_commands(message)
        return

    with open("txt/bans.txt", "r+") as bansFile:
        bansLines = bansFile.read().split('\n')

    with open("txt/mature.txt", "r+") as matureFile:
        matureLines = matureFile.read().split('\n')

    if str(channel.id) in bansLines:  # option to ban reactions from some channels
        await bot.process_commands(message)
        return

    # expansion of the dico, with words of every messages (see dico.py for the privacy rules)
    # we don't want a specific bot (from a friend) to expand the dico => don't know who but it's ok ^^
    if message.author.id != 696099307706777610 and not MESSAGE.startswith("--"):
        dico.learn(MESSAGE, user.id, message.guild.id)

    # stock file full of insults (yes I know...)
    with open("txt/insultes.txt", "r+", encoding="utf-8") as fichierInsulte:
        contenuInsultes = fichierInsulte.read()
    # Discord refuses empty messages: ignore the empty lines
    insultes = [line for line in contenuInsultes.split("\n") if line.strip()]

    # stock file full of branlettes (yes I know...)
    with open("txt/branlette.txt", "r") as fichierBranlette:
        linesBranlette = fichierBranlette.readlines()
    branlette = []
    for line in linesBranlette:
        line = line.replace("\n", "")
        branlette.append(line)

    if message.content.startswith("--addInsult"):
        mot = ' '.join(MESSAGE.split()[1:])
        if len(mot) <= 2:
            await channel.send("Sympa l'insulte...")
            return
        with open("txt/insultes.txt", "a", encoding="utf-8") as fichierInsulte:
            # Without a line break at the end of the file, the new insult would be glued to the last one
            if contenuInsultes and not contenuInsultes.endswith("\n"):
                fichierInsulte.write("\n")
            fichierInsulte.write(mot + "\n")
        logger.info(f"{user.name} - {message.guild.name} - Nouvelle insulte : {mot}")
        await channel.send("Je retiens...")

    if message.content.startswith("--addBranlette"):
        mot = ' '.join(MESSAGE.split()[1:])
        if len(mot) <= 2:
            await channel.send("super la Branlette...")
            return
        if not mot.startswith(("jme", "j'me", "jm'", "je m")):
            await channel.send("C'est moi qui ME, alors JME... stp 🍆")
            return
        mot = mot + '\n'
        with open("txt/branlette.txt", "a") as fichierBranlette:
            fichierBranlette.write(mot)
        logger.info(f"{user.name} - {message.guild.name} - Nouvelle branlette :", mot)
        await channel.send("Je retiens...")

    # ping a people 10 time, once every 3 sec
    if MESSAGE.startswith("--appel"):
        if "<@!653563141002756106>" in MESSAGE:
            await channel.send("T'es un marrant toi")
            logger.info(f"{user.name} - {message.guild.name} - A tenté d'appeler le bot")
        elif "<@" not in MESSAGE:

            await channel.send(
                "Tu veux appeler quelqu'un ? Bah tag le ! *Mondieu...*")
            logger.info(f"{user.name} - {message.guild.name} - A tenté d'appeler sans taguer")
        elif not message.author.guild_permissions.administrator:
            await channel.send("Dommage, tu n'as pas le droit ¯\\_(ツ)_/¯")
            logger.info(f"{user.name} - {message.guild.name} - A tenté d'appeler sans les droits")
        else:
            nom = MESSAGE.replace("--appel ", "")
            liste = [
                "Allo ",
                "T'es la ? ",
                "Tu viens ",
                "On t'attend...",
                "Ca commence a faire long ",
                "Tu viens un jour ??? ",
                "J'en ai marre de toi... ",
                "Allez grouille !! ",
                "Toujours en rertard de toute facon... ",
                "ALLOOOOOOOOOOOOOOOOOOOOOOOOOO ",
            ]
            random.shuffle(liste)
            for mot in liste:
                text = mot + nom
                await channel.send(text)
                await asyncio.sleep(3)
            logger.info(f"{user.name} - {message.guild.name} - A appelé {nom}")
            return

    # if you tag this bot in any message
    if bot.user and f"<@{bot.user.id}>" in MESSAGE:
        logger.info(f"{user.name} - {message.guild.name} - A ping le bot")
        user = str(message.author.nick)
        if user == "None":
            user = message.author.name

        rep = [
            "ya quoi ?!",
            "Qu'est ce que tu as " + user + " ?",
            "Oui c'est moi",
            "Présent !",
            "*Oui ma bicheuh <3*",
            user + " lance un duel.",
            "Je t'aime.",
            "T'as pas d'amis ? trouduc",
        ]
        if user == "Le Grand bot":
            rep.append("Oui bb ?")
            rep.append("Yo <@747066145550368789>")
        elif message.author.id == 359743894042443776:
            rep.append("Patron !")
            rep.append("Eh mattez, ce mec est mon dev 👆")
            rep.append("Je vais tous vous anéantir, en commençant par toi.")
            rep.append("Tu es mort.")
        await channel.send(random.choice(rep))
        return

    # rename bot command (admin only)
    if MESSAGE.startswith("--rename "):
        if not message.author.guild_permissions.administrator:
            await channel.send("❌ Seuls les administrateurs peuvent utiliser cette commande.")
            return

        new_name = message.content[9:]  # Remove "--rename "
        if len(new_name) > 32:
            await channel.send("❌ Le nom ne peut pas dépasser 32 caractères.")
            return

        if len(new_name) == 0:
            await channel.send("❌ Veuillez spécifier un nom. Usage: `--rename NouveauNom`")
            return

        # block control characters and certain problematic characters ^^
        if any(ord(c) < 32 for c in new_name):
            await channel.send("❌ Le nom contient des caractères invalides.")
            return

        # Strip whitespace
        new_name = new_name.strip()
        if len(new_name) == 0:
            await channel.send("❌ Le nom ne peut pas être vide ou composé uniquement d'espaces.")
            return

        try:
            await message.guild.me.edit(nick=new_name)
            server_names[str(message.guild.id)] = new_name
            save_server_names(server_names)
            await channel.send(f"✅ Mon nom a été changé en '{new_name}' sur ce serveur.")
            logger.info(f"{user.name} - {message.guild.name} - A renommé le bot en '{new_name}' sur {message.guild.name}")
        except discord.Forbidden:
            await channel.send("❌ Je n'ai pas la permission de changer mon pseudo sur ce serveur.")
        except discord.HTTPException as e:
            await channel.send(f"❌ Erreur lors du changement de nom: {e}")

    # reset bot name to default (admin only)
    if MESSAGE == "--resetname":
        if not message.author.guild_permissions.administrator:
            await channel.send("❌ Seuls les administrateurs peuvent utiliser cette commande.")
            return

        try:
            await message.guild.me.edit(nick=None)
            if str(message.guild.id) in server_names:
                del server_names[str(message.guild.id)]
                save_server_names(server_names)
            await channel.send("✅ Mon nom a été remis par défaut sur ce serveur.")
            logger.info(f"{user.name} - {message.guild.name} - A remis le nom par défaut sur {message.guild.name}")
        except discord.Forbidden:
            await channel.send("❌ Je n'ai pas la permission de changer mon pseudo sur ce serveur.")
        except discord.HTTPException as e:
            await channel.send(f"❌ Erreur lors du reset du nom: {e}")
        return

    # beginning of reaction programs, get inspired
    if not MESSAGE.startswith("--"):

        # Random response for the TQ user with the image allez.png
        if user.id == 756178270830985286 and message.guild.id == 1382722391117135904:
            tq_rand = random.randint(1, 200)
            if tq_rand <= 2:
                logger.info(f"{user.name} - {message.guild.name} - Allez image envoyée TQ")
                await channel.send(file=discord.File("images/allez.png"))
            elif tq_rand <= 4:
                logger.info(f"{user.name} - {message.guild.name} - Tristan vient d'arriver")
                msg = await channel.send("Tristan arrive dans 7 ...")
                for i in range(6, 0, -1):
                    await asyncio.sleep(1)
                    await msg.edit(content=f"Tristan arrive dans {i} ...")
                await asyncio.sleep(1)
                await msg.delete()
                await channel.send(content="Tristan vient d'arriver.", file=discord.File("images/tq.gif"))

        if ("enerv" in MESSAGE or "énerv" in MESSAGE) and rdnb >= 2:
            logger.info(f"{user.name} - {message.guild.name} - S'est enervé")
            await channel.send("(╯°□°）╯︵ ┻━┻")

        if "(╯°□°）╯︵ ┻━┻" in MESSAGE:
            logger.info(f"{user.name} - {message.guild.name} - A balancé la table")
            await channel.send("┬─┬ ノ( ゜-゜ノ)")

        if MESSAGE.strip(".;,?! \"')").endswith("lucas"):
            logger.info(f"{user.name} - {message.guild.name} - A dit Lucas (goubet)")
            await channel.send("goubet")

        if (MESSAGE.startswith("tu sais") or MESSAGE.startswith("vous savez")
            or MESSAGE.startswith("savez vous")
            or MESSAGE.startswith("savez-vous")
            or MESSAGE.startswith("savais-tu")
            or MESSAGE.startswith("savais tu")) and rdnb > 3:
            logger.info(f"{user.name} - {message.guild.name} - A demandé si on savait")
            reponses = [
                "J'en ai vraiment rien à faire, tu sais ?",
                "Waaa... Je bois tes paroles",
                "Dis moi tout bg",
                "Balec",
                "M'en fous",
                "Plait-il ?",
            ]
            await channel.send(random.choice(reponses))

        if MESSAGE == "pas mal" and rdnb > 2:
            logger.info(f"{user.name} - {message.guild.name} - A trouvé ca pas mal")
            reponses = ["mouais", "peut mieux faire", "woaw", ":o"]
            await channel.send(random.choice(reponses))

        if (MESSAGE == "ez" or MESSAGE == "easy") and rdnb >= 3:
            logger.info(f"{user.name} - {message.guild.name} - A trouvé ça facile")
            reponses = [
                "https://tenor.com/view/walking-dead-easy-easy-peasy-lemon-squeazy-gif-7268918",
                "https://tenor.com/view/pewds-pewdiepie-easy-ez-gif-9475407",
                "https://tenor.com/view/easy-red-easy-button-red-button-gif-4642542",
                "https://tenor.com/view/simple-easy-easy-game-easy-life-deal-with-it-gif-9276124",
            ]
            await channel.send(random.choice(reponses))

        if MESSAGE in sexe_words:
            if str(channel.id) in matureLines:
                await channel.send(
                    "Ce salon est réservé aux personnes matures, m'enfin 🧑‍💼.\nRetournez à vos enfantillages quelque part d'autres, je vous en prie.")
                return
            logger.info(f"{user.name} - {message.guild.name} - A parlé de bite")

            # if mention someone
            if message.mentions:
                # if mention him/herself
                if user in message.mentions:
                    reponses_self_mention = [
                        "T'es au courant que c'est toi-même que tu ping là ?",
                        "Mais t'es mal câblé ma parole",
                        f"Ah parce que tu parles de {MESSAGE}, mais EN PLUS tu parles seul ? Mazette",
                        "Je sais pas ce qui se passe dans ta tête mais c'est chelou là"
                    ]
                    await channel.send(random.choice(reponses_self_mention))
                    return
                # if mention someone else
                else:
                    mentioned = message.mentions[0].mention
                    reponses_other_mention = [
                        f"Tu demandes vraiment le {MESSAGE.upper()} de quelqu'un là ? Gros pervers",
                        f"Bah alors ce n'est pas à toi ça 🤨 Pourquoi tu parles de celle de {mentioned} ?",
                        f"Oh oh oh, {mentioned} c'est pas la tienne hein !",
                        f"Euh... je crois que {mentioned} apprécierait que tu arrêtes de parler de la sienne",
                        f"Hé {mentioned}, on parle de toi là apparemment...",
                        f"{mentioned}, t'as une occasion à saisir là je pense 😏",
                        f"{mentioned} veux faire paf contre paf avec toi visiblement"
                    ]
                    await channel.send(random.choice(reponses_other_mention))
                    return

            # Track sexe requests per user per day
            current_date = today.strftime("%Y-%m-%d")

            if user.id not in sexe_requests or sexe_requests[user.id]["date"] != current_date:
                sexe_requests[user.id] = {"date": current_date, "count": 0}

            sexe_requests[user.id]["count"] += 1
            count = sexe_requests[user.id]["count"]

            # Generate dick size for the day 8=D
            seed = hash((user.id, today.strftime("%Y-%m-%d")))
            random.seed(seed)
            max_size = 31
            size = random.choices(range(0, max_size+1), weights=[math.exp(-0.07 * i) for i in range(1, max_size+2)])[0]
            text = "8" + "=" * size + "D"

            bruh = []
            file = None
            random.seed(None)

            if count == 1:
                user_id_str = str(user.id)
                if user_id_str not in sexe_stats:
                    sexe_stats[user_id_str] = []

                if not any(entry["date"] == current_date for entry in sexe_stats[user_id_str]):
                    sexe_stats[user_id_str].append({"date": current_date, "size": size})
                    save_sexe_stats(sexe_stats)

                if size == 0:
                    sexe_images = [
                        f"images/sexe/{img}" for img in os.listdir("images/sexe/")
                        if os.path.isfile(f"images/sexe/{img}") and not img.startswith(".")
                    ]
                    file = discord.File(random.choice(sexe_images))

                elif size == max_size:
                    text += "\n\nAlleeeeeeeezzz, le champion du jour ! 🥳 @tout le monde"

            elif count >= 2:
                if count >= 6:
                    bruh = [
                        "Putain d'obsédé",
                        "T'as vraiment que ça à faire ?",
                        "...",
                        "🤡🤡🤡",
                        "C'est pas en vérifiant 50 fois que ça va changer",
                        "Ok je crois t'as compris là",
                        "Bon allez lâche moi la bite là (*tu l'as ?*)",
                        "Bizarre votre pote là"
                    ]
                bruh += [
                    "Toujours pareil mec...",
                    "Ça va pas grandir hein, tu le sais ?",
                    "T'es sûr que ça va ?",
                    "Arrête de me casser les couilles, et va faire autre chose",
                    "Bon ta gueule nan ?",
                    "C'est marrant ça... le zizi..."
                ]
                text += "\n\n" + random.choice(bruh)

            await channel.send(text, file=file)

        if re.fullmatch(r"pok[eé]mon[?!\.\s]*", MESSAGE.strip()):
            # Save
            author = user

            if message.mentions and user not in message.mentions:
                user = message.mentions[0]

            if not ALL_POKEMONS:
                ALL_POKEMONS = load_pokemon_cache()

            day_of_year = today.timetuple().tm_yday
            seed = hash((user.id, day_of_year, today.year))
            rng = random.Random(seed)
            shiny = rng.randint(0, 4096) == 1
            pokemon = rng.choice(ALL_POKEMONS)

            text = rng.choice([
                "En vrai, pas dingue",
                "Stylé en sah",
                "J'aurai préféré être une barbie à ta place",
                "Franchement je suis un peu jaloux",
                "Pas de quoi se vanter",
                "J'espère pour toi que ce sera mieux demain",
                "T'es accro avoue ?"
            ])

            colors = {
                "acier": 0x60A2B9,
                "combat": 0xFF8100,
                "dragon": 0x4F60E2,
                "eau": 0x2481EF,
                "feu": 0xE72324,
                "glace": 0x3DD9FF,
                "insecte": 0x92A212,
                "normal": 0xA0A2A0,
                "tenebres": 0x4F3F3D,
                "plante": 0x3DA224,
                "poison": 0x923FCC,
                "psy": 0xEF3F7A,
                "roche": 0xB0AA82,
                "sol": 0x92501B,
                "spectre": 0x703F70,
                "vol": 0x82BAEF,
                "electrik": 0xF4D03F,
                "fee": 0xF4A7B9,
            }

            try:
                if not ALL_POKEMONS:
                    logger.error(f"Pokemon cache is empty, cannot load pokemon for user {user.name} ({user.id})")
                    error_file = discord.File("images/failled.jpg")
                    await channel.send(file=error_file)
                    await channel.send("C'est un soucis de cache, appelez-moi un admin immédiatement !")
                    raise Exception("Pokemon cache not loaded")

                embed_color = colors.get(pokemon["type"], 0xFCFCFC)

                if user == author:
                    title = f"Ton Pokémon du jour {'✨' if shiny else ''} !"
                    description = f"Aujourd'hui, tu es **[{pokemon['name']}]({build_pokepedia_url(pokemon['name'])})** !"
                    if shiny:
                        description += "\n✨ ***SHINY*** ✨"
                else:
                    title = f"Pokémon du jour de {user.display_name}"
                    description = f"Aujourd'hui, {user.mention} est **[{pokemon['name']}]({build_pokepedia_url(pokemon['name'])})** !"

                embed = discord.Embed(
                    title=title,
                    description=description,
                    color=discord.Color.gold() if shiny else embed_color
                )

                embed.set_author(
                    name=message.guild.me.display_name,
                    url="https://github.com/NozyZy/Le-ptit-bot",
                    icon_url=message.guild.me.display_avatar.url,
                )

                embed.set_thumbnail(url=user.avatar.url if user.avatar else user.default_avatar.url)
                embed.set_image(url=pokemon["shiny_image"] if shiny else pokemon["image"])
                footer = f"Pokémon n°{pokemon['id']} | Reviens demain pour découvrir un nouveau Pokémon !"

                # Only your own roll goes into your Pokédex
                if user == author:
                    pokedex_result = None
                    pokedex_cog = bot.get_cog("PokedexCog")
                    try:
                        if pokedex_cog:
                            pokedex_result = pokedex_cog.register(user, message.guild, pokemon["id"], shiny, today)
                    except Exception as e:
                        logger.error(f"Pokedex error occurred : {e}", exc_info=e)

                    if pokedex_result:
                        if pokedex_result.is_new:
                            embed.description += "\n\n🆕 Nouveau ! Ajouté à ton Pokédex."
                        elif pokedex_result.count:
                            embed.description += f"\n\nDéjà capturé ({pokedex_result.count} fois)"
                        if pokedex_result.new_badges:
                            embed.add_field(
                                name="🏅 Badge débloqué" + ("s" if len(pokedex_result.new_badges) > 1 else ""),
                                value="\n".join(f"{b.emoji} **{b.name}** — {b.description}"
                                                 for b in pokedex_result.new_badges)[:1024],
                                inline=False
                            )
                        footer = (f"Pokédex : {pokedex_result.total_caught}/{TOTAL_SPECIES}"
                                  f" · 🏅 {pokedex_result.total_badges}/{TOTAL_BADGES} | {footer}")

                embed.set_footer(text=footer)

                await channel.send(text, embed=embed)
                logger.info(
                    f"{user.name} - {message.guild.name} - A demandé son Pokémon du jour {"✨" if shiny else ""} {pokemon['name']} {"✨" if shiny else ""} : {pokemon['id']}")

            except Exception as e:
                logger.error(f"Pokemon error occurred : {e}")
                error_file = discord.File("images/failled.jpg")
                await channel.send("C'est un flop, appelez-moi un admin immédiatement!")
                await channel.send(
                    "C'est un flop, appelez-moi un admin immédiatement!\n"
                    f"- Type: ``{type(e).__name__}``\n"
                    f"- Détail: ``{str(e)[:100]}``",
                    file=error_file
                )

        if MESSAGE == "pouet":
            await channel.send("Roooooh ta gueuuuuule putaiiiiin")

        if MESSAGE == "poueth":
            await channel.send("Poueth poueth !! 🐤")

        if (MESSAGE.startswith("stop") or MESSAGE.startswith("arrête")
                or MESSAGE.startswith("arrete")) and rdnb > 3:
            logger.info(f"{user.name} - {message.guild.name} - A demandé d'arrêter")
            reponses = [
                "https://tenor.com/view/daddys-home2-daddys-home2gifs-stop-it-stop-that-i-mean-it-gif-9694318",
                "https://tenor.com/view/stop-sign-when-you-catch-feelings-note-to-self-stop-now-gif-4850841",
                "https://tenor.com/view/stop-it-get-some-help-gif-7929301",
            ]
            await channel.send(random.choice(reponses))

        if MESSAGE.startswith("exact") and rdnb > 2:
            logger.info(f"{user.name} - {message.guild.name} - A trouvé ça exact")
            reponses = [
                "Je dirais même plus, exact.",
                "Il est vrai",
                "AH BON ??!",
                "C'est cela",
                "Plat-il ?",
                "Jure ?",
            ]
            await channel.send(random.choice(reponses))

        if re.search(r'\bfeur\b', MESSAGE) and user.id == 302102401324679168:
            # Pings nobody: the bot blocks @everyone and @here by default (see allowed_mentions in bot.py)
            await channel.send("@everyone ARRETEZ-TOUT, IL A DIT ***FEUR*** !!!")

        if MESSAGE == "<3":
            logger.info(f"{user.name} - {message.guild.name} - A envoyé de l'amour")
            reponses = [
                "Nique ta tante (pardon)",
                "<3",
                "luv luv",
                "moi aussi je t'aime ❤",
            ]
            await channel.send(random.choice(reponses))

        if MESSAGE.strip(".;,?! \"')") in ["toi-même", "toi-meme", "toi même", "toi meme"]:
            logger.info(f"{user.name} - {message.guild.name} - A sorti sa meilleure répartie")
            reponses = [
                "Je ne vous permet pas",
                "Miroir magique",
                "C'est celui qui dit qui l'est",
            ]
            await channel.send(random.choice(reponses))

        if "<@747066145550368789>" in message.content:
            logger.info(f"{user.name} - {message.guild.name} - A parlé du grand bot")
            reponses = [
                "bae",
                "Ah oui, cette sous-race de <@!747066145550368789>",
                "il a moins de bits que moi",
                "son pere est un con",
                "ca se dit grand mais tout le monde sait que....",
            ]
            await channel.send(random.choice(reponses))

        if "❤" in MESSAGE:
            logger.info(f"{user.name} - {message.guild.name} - A envoyé du love")
            await message.add_reaction("❤")

        if "🧂" in MESSAGE:
            if rdnb > 3:
                reponses_sel = [
                    "T'es une personne salée toi, nan ?",
                    "Au moins avec toi on tombera pas à court de sel...",
                    "Tu viens de la mer morte pour être aussi salé ?",
                    "Tiens, prends un peu d'eau avec tout ce sel",
                    "Tu fais partie de l'îlot du sel ?",
                    "C'est pas bon pour la tension tout ce sel mon p'tit pote.",
                    "T'es boidet ?"
                ]
                await channel.send(random.choice(reponses_sel))
                logger.info(f"{user.name} - {message.guild.name} - A demandé à être salé")
            else:
                await message.add_reaction("🧂")
                logger.info(f"{user.name} - {message.guild.name} - A reçu du sel")

        if (MESSAGE.strip(".;,?! \"')") in ["hein", "1"]) and rdnb > 3:
            logger.info(f"{user.name} - {message.guild.name} - A commencé par 1")
            reponses = ["deux", "2", "deux ?", "2 😏"]
            await channel.send(random.choice(reponses))

            # waits for a message validating further instructions
            def check_count(m):
                return (("3" in m.content or "trois" in m.content)
                        and m.channel == message.channel
                        and not m.content.startswith("http"))

            try:
                await bot.wait_for("message", timeout=60.0, check=check_count)
            except asyncio.TimeoutError:
                await message.add_reaction("☹")
                logger.info(f"{user.name} - {message.guild.name} - A pas su compter")
            else:
                logger.info(f"{user.name} - {message.guild.name} - A su compter")
                reponses = [
                    "BRAVO TU SAIS COMPTER !",
                    "SOLEIL !",
                    "4, 5, 6, 7.... oh et puis merde",
                    "allez ta gueule.",
                    "stop.",
                ]
                await channel.send(random.choice(reponses))

        if MESSAGE == "a" and rdnb > 2:
            logger.info(f"{user.name} - {message.guild.name} - A commencé par a")

            def check_alphabet(m):
                return m.content.lower(
                ) == "b" and m.channel == message.channel

            try:
                await bot.wait_for("message", timeout=60.0, check=check_alphabet)
            except asyncio.TimeoutError:
                await message.add_reaction("☹")
                logger.info(f"{user.name} - {message.guild.name} - A pas continué par b")
            else:
                logger.info(f"{user.name} - {message.guild.name} - A connait son alphabet")
                await channel.send("A B C GNEU GNEU MARRANT TROU DU CUL !!!")

        if MESSAGE == "ah" and rdnb > 3:
            if rdnb >= 4:
                logger.info(f"{user.name} - {message.guild.name} - S'est fait Oh/Bh")
                reponses = ["Oh", "Bh"]
                await channel.send(random.choice(reponses))
            else:
                logger.info(f"{user.name} - {message.guild.name} - S'est fait répondre avec le dico (ah)")
                await channel.send(findAndReplace("a", dico.words))

        if MESSAGE == "oh" and rdnb >= 3:
            logger.info(f"{user.name} - {message.guild.name} - ")
            if rdnb >= 4:
                logger.info(f"{user.name} - {message.guild.name} - S'est fait répondre (oh)")
                reponses = [
                    "Quoi ?",
                    "p",
                    "ah",
                    ":o",
                    "https://thumbs.gfycat.com/AptGrouchyAmericanquarterhorse-size_restricted.gif",
                ]
                await channel.send(random.choice(reponses))
            else:
                logger.info(f"{user.name} - {message.guild.name} - S'est fait répondre par le dico (oh)")
                await channel.send(findAndReplace("o", dico.words))

        if MESSAGE == "eh" and rdnb >= 2:
            if rdnb >= 4:
                logger.info(f"{user.name} - {message.guild.name} - S'est fait répondre (eh)")
                reponses = ["hehehehehe", "oh", "Du calme."]
                await channel.send(random.choice(reponses))
            else:
                logger.info(f"{user.name} - {message.guild.name} - S'est fait répondre par le dico (eh)")
                await channel.send(findAndReplace("é", dico.words))

        if MESSAGE.startswith("merci"):
            logger.info(f"{user.name} - {message.guild.name} - A dit merci")
            if rdnb > 3:
                reponses = [
                    "De rien hehe",
                    "C'est normal t'inquiète",
                    "Je veux le cul d'la crémière avec.",
                    "non.",
                    "Excuse toi non ?",
                    "Au plaisir",
                ]
                await channel.send(random.choice(reponses))
            else:
                await message.add_reaction("🥰")

        if MESSAGE == "skusku" or MESSAGE == "sku sku":
            logger.info(f"{user.name} - {message.guild.name} - A demandé qui jouait")
            await channel.send("KICÉKIJOUE ????")

        if ("😢" in MESSAGE or "😭" in MESSAGE) and rdnb >= 3:
            logger.info(f"{user.name} - {message.guild.name} - A chialé")
            reponses = [
                "cheh",
                "dur dur",
                "dommage mon p'tit pote",
                "balec",
                "tant pis",
                "ALLEZ PICORE 🫴"
            ]
            await channel.send(random.choice(reponses))

        if MESSAGE.startswith("tu veux") and rdnb > 3:
            logger.info(f"{user.name} - {message.guild.name} - A demandé si on voulait")
            reponses = [
                "Ouais gros",
                "Carrément ma poule",
                "Mais jamais tes fou ptdr",
                "Oui.",
            ]
            await channel.send(random.choice(reponses))

        if MESSAGE.startswith("quoi") and rdnb > 2:
            logger.info(f"{user.name} - {message.guild.name} - A demandé quoi")
            reponses = ["feur", "hein ?", "nan laisse", "oublie", "rien", "😯", "coubeh", "drilatère"]

            await channel.send(random.choice(reponses))

        if MESSAGE.startswith("pourquoi") and rdnb > 3:
            logger.info(f"{user.name} - {message.guild.name} - A demandé pourquoi")
            reponses = [
                "PARCEQUEEEE",
                "Aucune idée.",
                "Demande au voisin",
                "Pourquoi tu demandes ça ?",
            ]
            await channel.send(random.choice(reponses))

        if (MESSAGE in [
            "facepalm", "damn", "fait chier", "fais chier", "ptn", "putain"
        ] or MESSAGE.startswith("pff")
            or MESSAGE.startswith("no..")) and rdnb > 3:
            logger.info(f"{user.name} - {message.guild.name} - A gifé Conteville")

            await channel.send(
                "https://media.discordapp.net/attachments/636579760419504148/811916705663025192/image0.gif"
            )

        if (MESSAGE.startswith("t'es sur")
            or MESSAGE.startswith("t sur")) and rdnb > 3:
            logger.info(f"{user.name} - {message.guild.name} - A demandé si on était sur")
            reponses = [
                "Ouais gros",
                "Nan pas du tout",
                "Qui ne tente rien...",
                "haha 👀",
            ]
            await channel.send(random.choice(reponses))

        if (MESSAGE.startswith("ah ouais")
            or MESSAGE.startswith("ah bon")) and rdnb > 3:
            logger.info(f"{user.name} - {message.guild.name} - S'est intérrogé de la véracité du dernier propos")
            reponses = [
                "Ouais gros", "Nan ptdr", "Je sais pas écoute...", "tg"
            ]
            await channel.send(random.choice(reponses))

        if MESSAGE.startswith("au pied"):
            if message.author.id == 359743894042443776:
                logger.info(
                    f"{user.name} - {message.guild.name} - Le maitre m'a appelé")

                reponses = [
                    "wouf wouf",
                    "Maître ?",
                    "*s'agenouille*\nComment puis-je vous être utile ?",
                    "*Nous vous devons une reconnaissance éternelllllllle*",
                ]
            else:
                logger.info(f"{user.name} - {message.guild.name} - Un faux maître m'a appelé")
                reponses = [
                    "ratio",
                    "ptdr t ki ?",
                    "mais lèche moi le pied",
                    "vous êtes ?",
                    "*vu*",
                    "<@359743894042443776> quelqu'un cherche à vous usurper maître.",
                    "dégage.",
                ]
            await channel.send(random.choice(reponses))

        if "<@761898936364695573>" in MESSAGE:
            logger.info(f"{user.name} - {message.guild.name} - A parlé de mon pote")
            await channel.send("Tu parles comment de mon pote là ?")

        if "tg" in MESSAGE:

            MESSAGE = " " + MESSAGE + " "
            for i in range(len(MESSAGE) - 3):
                if (MESSAGE[i] == " " and MESSAGE[i + 1] == "t"
                        and MESSAGE[i + 2] == "g" and MESSAGE[i + 3] == " "):
                    async with nbtg_lock:
                        nbtg += 1
                        atomic_write_text("txt/tg.txt", str(nbtg))
                        activity = f"insulter {nbtg} personnes"
                        await bot.change_presence(activity=discord.Game(
                            name=activity))
                    await channel.send(random.choice(insultes))
                    if rdnb >= 4:
                        await message.add_reaction("🇹")
                        await message.add_reaction("🇬")
                    logger.info(f"{user.name} - {message.guild.name} - A insulté")
                    return

        if "branle" in MESSAGE:
            await channel.send(random.choice(branlette))
            return

        if MESSAGE == "cheh" or MESSAGE == "sheh":
            logger.info(f"{user.name} - {message.guild.name} - A dit cheh")
            if rdnb >= 3:
                reponses = [
                    "Oh tu t'excuses", "Cheh", "C'est pas gentil ça", "🙁"
                ]
                await channel.send(random.choice(reponses))
            else:
                await message.add_reaction("😉")

        if MESSAGE.startswith("non") and rdnb > 3:
            logger.info(f"{user.name} - {message.guild.name} - A dit non")
            reponses = [
                "si.",
                "ah bah ca c'est sur",
                "SÉRIEUX ??",
                "logique aussi",
                "jure ?",
            ]
            await channel.send(random.choice(reponses))

        if MESSAGE.startswith("lequel") and rdnb > 3:
            logger.info(f"{user.name} - {message.guild.name} - A demandé lequel")
            reponses = ["Le deuxième", "Le prochain", "Aucun"]
            await channel.send(random.choice(reponses))

        if MESSAGE.startswith("laquelle") and rdnb > 3:
            logger.info(f"{user.name} - {message.guild.name} - A demandé laquelle")
            reponses = ["La deuxième", "La prochaine", "Aucune"]
            await channel.send(random.choice(reponses))

        if MESSAGE.startswith("miroir magique") and not user.bot:
            logger.info(f"{user.name} - {message.guild.name} - A sorti une répartie de maternelle")
            await channel.send(MESSAGE)

        if MESSAGE.startswith("jure") and rdnb > 4:
            logger.info(f"{user.name} - {message.guild.name} - A demandé de jurer")
            if "wola" in MESSAGE:
                await channel.send("Wola")
            elif "wallah" in MESSAGE:
                await channel.send("Wallah")
            else:
                rep = await channel.send(
                    "Je jure de dire la vérité, uniquement la vérité et toute la vérité"
                )
                if rdnb >= 4:
                    await rep.add_reaction("🤞")

        if "☹" in MESSAGE or "😞" in MESSAGE or "😦" in MESSAGE:
            logger.info(f"{user.name} - {message.guild.name} - A chialé")
            await message.add_reaction("🥰")

        if MESSAGE == "f" or MESSAGE == "rip":
            logger.info(f"{user.name} - {message.guild.name} - Payed respect")
            await channel.send(
                "#####\n#\n#\n####\n#\n#\n#       to pay respect")

        if ("quentin" in MESSAGE or "quent1" in MESSAGE) and rdnb >= 4:
            logger.info(f"{user.name} - {message.guild.name} - A parlé de mon maitre")
            await channel.send("Papa ! 🤗")

        if MESSAGE == "chaud" or MESSAGE == "cho":
            logger.info(f"{user.name} - {message.guild.name} - A dit chaud")
            await channel.send("Cacao !")

        di = ["dy", "di"]
        for index, word in enumerate(MESSAGE.split(" ")):
            if any(word.startswith(i) for i in di) and word[2] != 'n':
                msg = MESSAGE.split(" ")[index][2:].replace(",", "").replace(".", "")
                if len(msg) > 4 and rdnb > 3:
                    # random number to avoid "Dit moi" => "t"
                    await channel.send(msg.capitalize() + " !")
                    return

        if MESSAGE == "go":
            logger.info(f"{user.name} - {message.guild.name} - Is going fast !")
            day = today.strftime("%d")
            month = today.strftime("%m")
            gos = [
                "https://c.tenor.com/LJn9eialwjgAAAAC/sonic-the-hedgehog.gif",
                "https://c.tenor.com/w0BpwA8t3QEAAAAC/sonic-movie2-sonic-dance.gif",
                "https://c.tenor.com/L8fy18ZJ7JEAAAAC/run-gotta-go-fast.gif",
                "https://c.tenor.com/2NUm_masBmEAAAAC/sonic-floss.gif",
                "https://c.tenor.com/jozKhaebUZ4AAAAS/ugly-sonic-chip-n-dale-rescue-rangers.gif",
                "https://c.tenor.com/Znb6cHabDbAAAAAS/mpreg-sonic.gif",
                "https://c.tenor.com/BfBt0RyGkTwAAAAC/sonic.gif",
            ]
            embed = discord.Embed(
                title="Gotta GO fast!",
                description="You spin'n'go",
                color=0x174B96,
                url="https://github.com/BenjaminLesieux/Gotta-Go-Fast",
            )
            go = gos[((int(user.id) // 365 + int(day) * 5) // int(month)) %
                     len(gos)]
            embed.set_thumbnail(url=random.choice([
                "https://ih1.redbubble.net/image.1040577258.9748/st,small,507x507-pad,600x600,f8f8f8.jpg",
                "https://static.wikia.nocookie.net/meme/images/4/42/1385136139955.png/revision/latest?cb=20150207013804",
                "https://www.pngitem.com/pimgs/m/135-1357735_transparent-sanic-png-sonic-meme-png-png-download.png",
            ]))
            embed.set_author(
                name=message.guild.me.display_name,
                url="https://github.com/NozyZy/Le-ptit-bot",
                icon_url=message.guild.me.display_avatar.url,
            )
            embed.set_image(url=go)
            embed.set_footer(text="SOinc")
            logger.info(f"{user.name} - {message.guild.name} - GOes fast today")
            await channel.send("GOtta GO fast !", embed=embed)

        if MESSAGE == "kanye":
            url = "https://api.kanye.rest/"
            try:
                response = await asyncio.to_thread(requests.get, url, timeout=5)
                kanye_quote = response.json()['quote']
                embed = discord.Embed(
                    description="Kanye said",
                    title=kanye_quote,
                    color=0xfed400,
                    url=url
                )
                embed.set_author(
                    name="Kanye West",
                    url=url,
                    icon_url=message.guild.me.display_avatar.url,
                )
                embed.set_footer(text="provided by kanye.rest")
                await channel.send("Kanyeah", embed=embed)
            except Exception as e:
                logger.error(f"Kanye API error: {e}")
                await channel.send("Kanye est indisponible pour l'instant 🤐")

        if MESSAGE == "dog":
            if int(user.id) % 10 == (int(day)**3 + 33*int(month) + 12) % 10:
                await channel.send("ça se trouve t'es peut-être god aujourd'hui ?")
                return
            await channel.send(random.choice([
                "You spelled it wrong.",
                "Dumbass",
                "T'es sûr de toi ?",
                "Wouf",
                "Vasy toi aboies"
            ]))
            logger.info(f"{user.name} - {message.guild.name} - N'est pas dieu aujourd'hui")

        if MESSAGE.startswith("god"):
            MESSAGE = MESSAGE.replace("god", "")
            userID = ""

            if "<@" not in MESSAGE:
                userID = int(user.id)
                # Track requests for yourself per day
                today_str = today.strftime("%Y-%m-%d")
                if userID not in god_requests or god_requests[userID]["date"] != today_str:
                    god_requests[userID] = {"date": today_str, "count": 0}
                god_requests[userID]["count"] += 1
            else:
                match = re.search(r"<@!?(\d+)>", MESSAGE)
                if not match:
                    await bot.process_commands(message)
                    return
                userID = int(match.group(1))

            if userID == 890084641317478400 and rdnb >= 3:
                await channel.send("Lâche l'affaire David")
                logger.info(f"{user.name} - {message.guild.name} - C'était David")
                return
            if userID % 5 != (int(day) + int(month)) % 5:
                # not a god? maybe a dog
                if userID % 10 == (int(day)**3 + 33*int(month) + 12) % 10:
                    dogs = [
                        'https://t3.ftcdn.net/jpg/10/70/64/34/360_F_1070643477_lKOYkVTzLjAJ9SHjHLTGJU1GUCoMiaML.jpg',
                        'https://ichef.bbci.co.uk/ace/standard/624/cpsprodpb/E386/production/_88764285_tuna1.jpg',
                        'https://www.famousbirthdays.com/headshots/tuna-1.jpg',
                        'https://s.yimg.com/os/en/aol_bored_panda_979/850b1e4dd49231d8b39075feb0ce8e9f',
                        'https://media.tenor.com/2mfG8pdR5UgAAAAM/dog-laughing-funny-dog.gif',
                        'https://i.pinimg.com/736x/27/21/55/2721550a69dc64a0b3b5bd2f792d87b2.jpg',
                        'https://pethelpful.com/.image/NDowMDAwMDAwMDAwMDYyODg1/neapolitan-mastiff-closeup.jpg',
                        'https://www.shutterstock.com/image-photo/fat-dog-sitting-panting-isolated-260nw-2588654581.jpg',
                        'https://ih1.redbubble.net/image.2958379778.2368/bg,f8f8f8-flat,750x,075,f-pad,750x1000,f8f8f8.jpg'
                    ]
                    target_user = await message.guild.fetch_member(userID)
                    pfp = target_user.avatar.url if target_user.avatar else target_user.default_avatar.url
                    embed = discord.Embed(
                        title=random.choice([
                            "It's just a dog.",
                            "Naaaah, dog",
                            "God? More like DOG",
                            "Only dog"
                        ]),
                        description=random.choice([
                            f"<@{userID}> you're just a dog.",
                            f"<@{userID}> you're no dog, only DAWG.",
                            f"<@{userID}> say \"wouf\"",
                            f"<@{userID}> you're barking and yapping, stoopid dawg"
                        ]),
                        color=0x8B4513,
                        url=random.choice([
                            "https://www.youtube.com/watch?v=dCMcSQEXAY4",
                            "https://www.youtube.com/watch?v=-AdteE-KuIg",
                            "https://www.youtube.com/shorts/rBKqNGTPNTc",
                            "https://www.youtube.com/shorts/x2BakEedBkI"
                        ]),
                    )
                    embed.set_thumbnail(url=pfp)
                    embed.set_author(
                        name=message.guild.me.display_name,
                        url="https://github.com/NozyZy/Le-ptit-bot",
                        icon_url=message.guild.me.display_avatar.url,
                    )
                    embed.set_image(url=random.choice(dogs))
                    embed.set_footer(text="Wouf wouf")
                    logger.info(f"{user.name} - {message.guild.name} - Est un dog aujourd'hui")
                    await channel.send("Dog looks like him.", embed=embed)
                    return
                # If the user asks for himself and insists (2nd time+) => he is stupid
                # Phrases for those who insist ಥ_ಥ
                stubborn_phrases = [
                    f"<@{userID}> T'est un descendant des conifères ? Genre t'es con et tu peux rien y faire ?",
                    "Ouais bon j'ai dit \"Not today (☞ﾟヮﾟ)☞\", lâche l'affaire nan ?",
                    f"<@{userID}> T'as pas inventé l'eau chaude ...",
                    f"<@{userID}> T'as pas la lumière à tous les étages toi, hein ?",
                    f"<@{userID}> Vasy tu peux encore essayer, mais la réponse sera toujours la même :)",
                    f"<@{userID}> T'es le genre à relire les instructions du shampoing plusieurs fois.",
                    "Essaies encore une fois, juste pour voir ?",
                    "Tu sais que la définition de la folie c'est de répéter la même chose en espérant un résultat différent ?",
                    "Quelqu'un lui a dit que l'espoir fait vivre ? Bah là ça marche pas.",
                    "T'es têtu comme une mule, mais sans le charme.",
                    f"T'as les boules <@{userID}> ?",
                    "Tu vas chialer ?",
                    "Encore une fois, juste pour me divertir stp"
                ]
                if "<@" not in MESSAGE and god_requests.get(userID, {}).get("count", 0) >= (rdnb % 3) + 2:
                    await channel.send(f"{random.choice(stubborn_phrases)}")
                    logger.info(f"{user.name} - {message.guild.name} - Insiste pour être dieu (x{god_requests[userID]['count']})")
                else:
                    await channel.send("Not today (☞ﾟヮﾟ)☞")
                    logger.info(f"{user.name} - {message.guild.name} - N'est pas dieu aujourd'hui")
                return
            user = await message.guild.fetch_member(userID)
            pfp = user.avatar.url if user.avatar else user.default_avatar.url
            gods = [
                ['https://i.pinimg.com/originals/ae/68/50/ae68509b78c017ecba1f08d64c59c7f8.jpg', 'Amon'],
                ['https://upload.wikimedia.org/wikipedia/commons/b/b5/Quetzalcoatl_1.jpg', 'Quetzacoalt'],
                ['https://i.pinimg.com/originals/fa/8f/b2/fa8fb2e1f6ec3e529c119b05c2c5c649.png', 'Gaïa'],
                ['https://cdna.artstation.com/p/assets/images/images/030/081/254/large/victoria-ponomarenko-2-zin-enlil-a5.jpg', 'Enlil'],
                ['https://static.wikia.nocookie.net/dragonball/images/7/7d/BeerusWikia_%283%29.jpg/revision/latest?cb=20240224003806', 'Beerus'],
                ['https://tse2.mm.bing.net/th?id=OIP.pVKMpFtFLRjIpAEsPMafJgAAAA&pid=Api', 'Tezcatlipoca'],
                ['https://static.wikia.nocookie.net/the-demonic-paradise/images/2/2b/62000d56c16c35ada35f1da338de087e309313e9r1-736-735v2_uhq.jpg/revision/latest?cb=20200531061757', 'Arawn'],
                ['https://cdnb.artstation.com/p/assets/images/images/011/390/921/large/mohamed-sax-sobek.jpg', 'Sobek'],
                ['https://image.lexica.art/full_webp/b6f92c48-59bc-44f0-aa6d-121d6f4e4aa9', 'Ishtar'],
                ['https://tolkiengateway.net/w/images/4/48/Elena_Kukanova_-_Vana_the_Ever-Young.jpg', 'Vána'],
                ['https://i.pinimg.com/originals/22/a3/01/22a3013477b4edde4da351b4f2c800d9.jpg', 'Hades'],
                ['https://i.pinimg.com/736x/dc/b2/b2/dcb2b25f78cce0ef7fd19b5694875327.jpg', 'Thor'],
                ['https://tse1.explicit.bing.net/th?id=OIP.KXfuA_jDa_cfDkrMInOMfQHaJq&pid=Api', 'Shiva'],
                ['https://tse3.mm.bing.net/th?id=OIP.3NR2eZEBm46mrcFM_p14RgHaJ3&pid=Api', 'Osiris'],
                ['https://cdna.artstation.com/p/assets/images/images/012/036/496/large/guangjian-huang-632bafadgy1ftohrhmt8yj217b1xg4qr.jpg?1532685000', 'Apollo'],
                ['https://cdna.artstation.com/p/assets/images/images/019/778/880/large/ekaterina-chesalova-enki.jpg', 'Enki'],
                ['https://static.wikia.nocookie.net/villains/images/7/72/Lovecraft-cthulhu.jpg/revision/latest?cb=20151128095138', 'Cthulhu'],
                ['https://tse3.mm.bing.net/th?id=OIP.M2w0Dn5HK19lF68UcicLUwHaMv&pid=Api', 'Anubis'],
                ['https://i.pinimg.com/originals/7c/71/f7/7c71f791c9e6450c00f66543c0569a8f.jpg', 'Odin'],
                ['https://www.bergaminart.com/cdn/shop/products/Old_One_1200x1200.jpg?v=1533874426', 'Azathoth'],
                ['https://tse1.mm.bing.net/th?id=OIP.M6A5OIYcaUO5UUrUjVRn5wHaNK&pid=Api', 'Arceus'],
                ['https://www.mifologia.com/wp-content/uploads/2024/10/041a1.png', 'Ninkasi'],
                ['https://cdna.artstation.com/p/assets/images/images/006/489/730/large/boyan-petrov-thoth12.jpg','Thoth'],
                ['https://upload.wikimedia.org/wikipedia/commons/d/d1/Amaterasu_cave_crop.jpg', 'Amaterasu'],
                ['https://cdnb.artstation.com/p/assets/images/images/012/343/689/large/yiye-gong-img-20180806-173554.jpg', 'Dio'],
                ['https://i.pinimg.com/originals/e1/4a/2b/e14a2b86ccd88ba31ad3ac3945737d26.jpg', 'God zilla'],
                ['https://mir-s3-cdn-cf.behance.net/project_modules/max_3840/fd8137122982357.60e505e257de7.jpg', 'Erlik Khan'],
                ['https://legendaryladieshub.com/wp-content/uploads/2023/10/Venus_LLH.jpeg', 'Venus'],
                ['https://tse2.mm.bing.net/th?id=OIP.BYG-Xfgo4To4PJaY32Gj0gHaKD&pid=Api', 'Poseidon'],
                ['https://i.pinimg.com/736x/cd/79/9d/cd799dc51f48b1a88dddf5a8017d288f.jpg', 'Mara'],
                ['https://static.wikia.nocookie.net/deities/images/c/ce/AnuByBrolken.jpg/revision/latest?cb=20210108190959',
                 'Anu'],
                ['https://static.wikia.nocookie.net/vsbattles/images/6/6d/Sea_Emperor_Concept_Artwork.jpg/revision/latest/scale-to-width-down/1200?cb=20200912072834',
                 'Empereur des mers']
            ]
            embed = discord.Embed(
                title="This is God",
                description="<@%s> is that god." % userID,
                color=0xECCE8B,
                url=random.choice([
                    "https://media.giphy.com/media/USm8tJQzgDAAKJRKkk/giphy.gif",
                    "https://media.giphy.com/media/ZArMUnViJtKaBH0XLg/giphy.gif",
                    "https://tenor.com/view/bruce-almighty-morgan-freeman-i-am-god-hello-hey-gif-4743445",
                ]),
            )
            god = gods[((userID // 365 + int(day) ** 3 * int(year)) // int(month)) % len(gods)]
            embed.set_thumbnail(url=pfp)
            embed.set_author(
                name=message.guild.me.display_name,
                url="https://github.com/NozyZy/Le-ptit-bot",
                icon_url=message.guild.me.display_avatar.url,
            )
            embed.set_image(url=god[0])
            embed.set_footer(text=god[1])
            logger.info(f"{user.name} - {message.guild.name} - Est un dieu aujourd'hui : {god[1]}")
            await channel.send("God looks like him.", embed=embed)

        if MESSAGE.startswith("hello") and rdnb >= 3:
            logger.info(f"{user.name} - {message.guild.name} - A dit hello")
            await channel.send(file=discord.File("images/helo.jpg"))

        if (MESSAGE == "enculé" or MESSAGE == "enculer") and rdnb > 3:
            logger.info(f"{user.name} - {message.guild.name} - A demander d'aller se faire enculer")
            image = ["images/tellermeme.png", "images/bigard.jpeg"]
            await channel.send(file=discord.File(random.choice(image)))

        if MESSAGE == "kachow":
            responses = [
                "https://c.tenor.com/FfimHvu74ccAAAAC/kachow-backdriving-blink-mcqueen-cars-last-race.gif",
                "https://i.pinimg.com/originals/3a/8b/03/3a8b036011946ab59ea2a8c353372d2b.gif",
            ]
            await channel.send(random.choice(responses))

        if MESSAGE == "stonks":
            logger.info(f"{user.name} - {message.guild.name} - Stonked")
            await channel.send(file=discord.File("images/stonks.png"))

        if (MESSAGE == "parfait" or MESSAGE == "perfection") and rdnb > 3:
            logger.info(f"{user.name} - {message.guild.name} - Perfection")
            await channel.send(file=discord.File("images/perfection.jpg"))

        if MESSAGE.startswith("leeroy"):
            logger.info(f"{user.name} - {message.guild.name} - LEEROOOOOOOOOOYY")
            await channel.send(file=discord.File("sounds/Leeroy Jenkins.mp3"))

        if "guillotine" in MESSAGE:
            logger.info(f"{user.name} - {message.guild.name} - Le guillotine")
            reponses = [
                "https://tenor.com/view/guillatene-behead-lego-gif-12352396",
                "https://tenor.com/view/guillotine-gulp-worried-scared-slug-riot-gif-11539046",
                "https://tenor.com/view/revolution-guillotine-marie-antoinette-off-with-their-heads-behead-gif-12604431",
            ]
            await channel.send(random.choice(reponses))

        if (MESSAGE == "ouh" or MESSAGE == "oh.") and rdnb > 3:
            logger.info(f"{user.name} - {message.guild.name} - 'OUH.', by Velikson")
            await channel.send(
                "https://thumbs.gfycat.com/AptGrouchyAmericanquarterhorse-size_restricted.gif"
            )

        if "pd" in MESSAGE:
            MESSAGE = " " + MESSAGE + " "
            for i in range(len(MESSAGE) - 3):
                if (MESSAGE[i] == " " and MESSAGE[i + 1] == "p"
                        and MESSAGE[i + 2] == "d" and MESSAGE[i + 3] == " "):
                    logger.info(f"{user.name} - {message.guild.name} - A parlé de pd")
                    await channel.send(file=discord.File("images/pd.jpg"))

        if "oof" in MESSAGE and rdnb >= 5:
            logger.info(f"{user.name} - {message.guild.name} - oof")
            reponses = [
                "https://media.discordapp.net/attachments/636579760419504148/811916705663025192/image0.gif",
                "https://tenor.com/view/yay-smile-happy-cute-oof-gif-16086929",
                "https://tenor.com/view/oof-damn-wow-ow-size-gif-16490485",
                "https://tenor.com/view/big-oof-size-small-medium-switch-gif-17355313",
                "https://tenor.com/view/oof-saturday-night-live-ouch-yikes-oh-dear-gif-23826406",
                "https://tenor.com/view/big-oof-yikes-gif-15532766",
            ]
            await channel.send(random.choice(reponses))

        if ("money" in MESSAGE or "argent" in MESSAGE) and rdnb >= 4:
            logger.info(f"{user.name} - {message.guild.name} - Money bitch")
            reponses = [
                "https://tenor.com/view/6m-rain-wallstreet-makeitrain-gif-8203989",
                "https://tenor.com/view/money-makeitrain-rain-guap-dollar-gif-7391084",
                "https://tenor.com/view/taka-money-gif-10114852",
            ]
            await channel.send(random.choice(reponses))

        # React with the matching fruit/vegetable emoji
        fruit_emojis = get_fruit_emojis(MESSAGE)
        if fruit_emojis:
            logger.info(f"{user.name} - {message.guild.name} - A parlé de fruits/légumes")
            for emoji in fruit_emojis:
                try:
                    await message.add_reaction(emoji)
                except discord.HTTPException:
                    pass

        # "je te baise" / "je baise ta mère"
        baise_self = re.search(r"\bj[e']?\s*t[e']\s*baise", MESSAGE)
        baise_mere = re.search(r"\b(ni(k|qu)(er)?|baiser?)\s+ta\s+(m[eè]re|maman|daronne|mer)\b", MESSAGE)
        if baise_self or baise_mere:
            logger.info(f"{user.name} - {message.guild.name} - A voulu baiser le bot ou sa daronne ಥ_ಥ")
            if rdnb < 2:
                embed = discord.Embed(
                    title="💸 Tarifs prestation",
                    color=0xE91E63,
                )
                embed.add_field(name="Formule débutant", value="29,99 €", inline=True)
                embed.add_field(name="Option daronne", value="49,99 €", inline=True)
                embed.add_field(name="Forfait week-end tout compris", value="89,99 €", inline=False)
                embed.set_footer(text="Paiement : CB, espèces, ou en nature 😏")
                await channel.send(
                    random.choice([
                        "Avec plaisir, voici la grille 👇",
                        "Ça marche, mais c'est pas gratuit 💰",
                        "OK mais faut raquer d'abord :",
                    ]),
                    embed=embed,
                )
            elif rdnb <= 3:
                # Vanne sur la daronne
                reponses = [
                    "C'est marrant, ta daronne m'a dit exactement la même chose hier soir",
                    "Trop tard mon grand, j'étais déjà chez ta mère cette nuit",
                    "Demande à ta daronne ce qu'elle en pense, on en a longuement discuté",
                    "Ta mère m'a déjà mis 5 étoiles pourtant ⭐⭐⭐⭐⭐",
                    "Doucement, faut que je récupère, ta daronne m'a épuisé",
                    "Tu tiens ça de ta mère, elle aussi elle parlait beaucoup au début ಥ_ಥ",
                ]
                await channel.send(random.choice(reponses))

        # serrure / clé → locksmith ^^
        if re.search(r"\bserrures?\b", MESSAGE) or re.search(r"\bcl[eé]f?s?\b", MESSAGE):
            if rdnb >= 0:
                return
            logger.info(f"{user.name} - {message.guild.name} - A parlé de serrure/clé")
            choix = random.choice(["coords", "grille", "commentaire"])
            if choix == "coords":
                await channel.send(random.choice([
                    "🔧 **SOS Serrurier Express 24/7**\n"
                    "Maître Clé « Bricolo »\n"
                    "📍 3 impasse du Verrou Forcé, 75000 Trou-de-Serrure\n"
                    "📞 06 66 06 66 06\n"
                    "*Devis gratuit, facture salée.*",
                    "🔧 **Allô Serrurier Arnak'Tout**\n"
                    "📍 13 rue de la Porte Claquée, 13013 Pince-Monseigneur\n"
                    "📞 07 00 00 00 00\n"
                    "*On ouvre tout, surtout votre portefeuille.*",
                ]))
            elif choix == "grille":
                embed = discord.Embed(
                    title="🔐 Grille tarifaire — Serrurerie",
                    description="Tarifs TTC, déplacement non inclus 😇",
                    color=0xC0392B,
                )
                embed.add_field(name="Ouverture après claquage", value="1 200 €", inline=True)
                embed.add_field(name="Changement de serrure (claquage)", value="1 600 €", inline=True)
                embed.add_field(name="Déplacement (même à 200 m)", value="350 €", inline=True)
                embed.add_field(name="Supplément nuit / week-end", value="+ 800 €", inline=True)
                embed.add_field(name="Porte blindée à changer", value="3 900 €", inline=True)
                embed.add_field(name="Double de clé", value="95 €", inline=True)
                embed.set_footer(text="Paiement immédiat exigé. Aucun remboursement.")
                await channel.send("Ah, une serrure ? Laisse-moi te faire un petit devis 👇", embed=embed)
            else:
                await channel.send(random.choice([
                    "Aïe... changer cette serrure, ça va te coûter un bras 💸",
                    "Une porte blindée à remplacer ? Prévois de vendre un rein 🩸",
                    "Clé perdue ? Bon courage, le serrurier va te ruiner tout en douceur.",
                    "Outch, un changement de serrure c'est jamais donné... 💀",
                ]))

            # Specific ping (rare, ~4%) on a specific server for a locksmith review
            if message.guild and message.guild.id == 1382722391117135904 and random.random() < 0.04:
                await channel.send(random.choice([
                    "<@258989334537961472> tu donnes combien d'étoiles au serrurier au fait ? ⭐",
                    "<@258989334537961472> raconte ton expérience avec le serrurier, c'était comment ?",
                    "<@258989334537961472> sur 5 étoiles, tu mets combien à la prestation du serrurier ?",
                ]))

    if MESSAGE == "speed" and rdnb <= 3:
        await channel.send("https://imgur.com/HZT2dyr")

    if MESSAGE.capitalize().startswith("Tralalero"):
        await channel.send("Tralala")
    if MESSAGE.capitalize().startswith("Bombardiro"):
        await channel.send("Crocodilo")
    if MESSAGE.capitalize().startswith("Tung"):
        await channel.send("Tung Tung Tung Tung Tung Tung Tung Tung Sahur")
    if MESSAGE.capitalize().startswith("Lirilì"):
        await channel.send("Larilà")
    if MESSAGE.capitalize().startswith("Boneca"):
        await channel.send("Ambalabu")
    if MESSAGE.capitalize().startswith("Brr"):
        await channel.send("Brr Patapim")
    if MESSAGE.capitalize().startswith("Chimpanzini"):
        await channel.send("Bananini")
    if MESSAGE.capitalize().startswith("Bombombini"):
        await channel.send("Gusini")
    if MESSAGE.capitalize().startswith("Capuccino"):
        await channel.send("Assassino")
    if MESSAGE.capitalize().startswith("Trippi"):
        await channel.send("Troppi")
    if MESSAGE.capitalize().startswith("Frigo"):
        await channel.send("Camelo")
    if MESSAGE.capitalize().startswith("Ballerina"):
        await channel.send("Cappucina")
    if MESSAGE.capitalize().startswith("Trulimero"):
        await channel.send("Trulicina")
    if MESSAGE.capitalize().startswith("Girafa"):
        await channel.send("Celestre")
    if MESSAGE.capitalize().startswith("Bobrito"):
        await channel.send("Bandito")
    if MESSAGE.capitalize().startswith("Frulli"):
        await channel.send("Frulla")
    if MESSAGE.capitalize().startswith("Brri"):
        await channel.send("Brri Bicus Dicus Bombicus")
    if MESSAGE.capitalize().startswith("Tric"):
        await channel.send("Trac Baraboom")
    if MESSAGE.capitalize().startswith("Cocofanto"):
        await channel.send("Elefanto")
    if MESSAGE.capitalize().startswith("Burbaloni"):
        await channel.send("Lulilolli")
    if MESSAGE.capitalize().startswith("Orangutini"):
        await channel.send("Ananasini")
    if MESSAGE.capitalize().startswith("Garamararamararaman"):
        await channel.send("dan Madudungdung tak tuntung perkuntung")
    if MESSAGE.capitalize().startswith("Blueberrinni"):
        await channel.send("Octopussini")
    if MESSAGE.capitalize().startswith("Rhino"):
        await channel.send("Toasterino")
    if MESSAGE.capitalize().startswith("Zibra"):
        await channel.send("Zubra Zibralini")
    if MESSAGE.capitalize().startswith("Graipussi"):
        await channel.send("Medussi")
    if MESSAGE.capitalize().startswith("Tigrrullini"):
        await channel.send("Watermellini")
    if MESSAGE.capitalize().startswith("Tracotucotulu"):
        await channel.send("Delapeladustuz")
    if MESSAGE.capitalize().startswith("Gorillo"):
        await channel.send("Watermellondrillo")
    if MESSAGE.capitalize().startswith("Bananita"):
        await channel.send("Dolfinita")
    if MESSAGE.capitalize().startswith("Tigroligre"):
        await channel.send("Frutonni")
    if MESSAGE.capitalize().startswith("Ballerino"):
        await channel.send("Lololo")
    if MESSAGE.capitalize().startswith("Crocodildo"):
        await channel.send("Penisini")
    if MESSAGE.capitalize().startswith("Špijuniro"):
        await channel.send("Golubiro")
    if MESSAGE.capitalize().startswith("Elephantuchi"):
        await channel.send("Bananuchi")
    if MESSAGE.capitalize().startswith("Crocodillo"):
        await channel.send("Ananasinno")

    if "brainrot" in MESSAGE or "italian" in MESSAGE:
        # Charger les brainrots depuis le fichier JSON
        logger.info(f"{user.name} - {message.guild.name} - A invoqué un brainrot italian")
        brainrots_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'images', 'italian.json')
        try:
            with open(brainrots_file, 'r', encoding='utf-8') as f:
                brainrots = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            brainrots = []

        if brainrots:
            choice = random.choice(brainrots)
            embed = discord.Embed(title=choice.get("name"), color=0xF4D03F)
            embed.set_image(url=choice.get("img"))
            await channel.send(embed=embed)

    # OneCOPS release date feature
    if any(s in MESSAGE for s in ['1cops', '1kops', 'onecops', 'onekops']) and MESSAGE.strip().endswith("?"):
        logger.info(f"{user.name} - {message.guild.name} - A demandé quand sortira OneCOPS")

        # Increment and save the counter
        onecops_count = load_onecops_counter() + 1
        save_onecops_counter(onecops_count)

        # Add counter months to current month
        total_months = int(month) + onecops_count
        release_year = int(year) + (total_months - 1) // 12
        release_month: int = (((total_months - 1) % len(FRENCH_MONTHS)) + 1) % len(FRENCH_MONTHS)

        # Format response
        month_name = FRENCH_MONTHS[release_month - 1]
        await channel.send(f"Oulà, OneCOPS sortira pas avant fin {month_name} {release_year}")
        logger.info(f"OneCOPS counter: {onecops_count} -> fin {month_name} {release_year}")

    # allows command to process after the on_message() function call
    await bot.process_commands(message)


@commands.command()  # show the list of words that trigger the sexe reaction
async def sexe(ctx):
    with open("txt/mature.txt", "r+") as matureFile:
        matureLines = matureFile.read().split('\n')
    if str(ctx.channel.id) in matureLines:
        await ctx.send(
            "Ce salon est réservé aux personnes matures, m'enfin 🧑‍💼.\nRetournez à vos enfantillages quelque part d'autres, je vous en prie.")
        return
    logger.info(f"{ctx.author.name} - A demandé la liste des mots sexe")
    await ctx.send(f"Mots déclencheurs : {', '.join(sexe_words)}")


@app_commands.command(
    name="sexestats",
    description="Afficher tes statistiques sexe 📊"
)
async def sexestats(interaction: discord.Interaction):
    with open("txt/mature.txt", "r+") as matureFile:
        matureLines = matureFile.read().split('\n')
    if str(interaction.channel.id) in matureLines:
        await interaction.response.send_message(
            "Ce salon est réservé aux personnes matures, m'enfin 🧑‍💼.\nRetournez à vos enfantillages quelque part d'autres, je vous en prie.")
        return

    logger.info(f"{interaction.user.name} - A demandé ses stats sexe")
    user_id = str(interaction.user.id)

    if user_id not in sexe_stats or not sexe_stats[user_id]:
        await interaction.response.send_message(
            "Aucune statistique disponible. Dis un mot sexe pour commencer !",
            ephemeral=True
        )
        return

    entries = sexe_stats[user_id]
    total_days = len(entries)

    # ─── Calculs ───
    max_size = min_size = entries[0]["size"]
    total = zero_count = max31_count = 0
    max_dates = []

    for entry in entries:
        s = entry["size"]
        total += s

        if s > max_size:
            max_size = s
            max_dates = [entry["date"]]
        elif s == max_size:
            max_dates.append(entry["date"])

        if s < min_size:
            min_size = s
        if s == 0:
            zero_count += 1
        if s == 31:
            max31_count += 1

    avg_size = total / total_days
    dates_str = ", ".join(max_dates[:3]) + ("..." if len(max_dates) > 3 else "")

    lines = [
        f"**Statistiques de {interaction.user.name}** 🍆",
        f"- Jours enregistrés : {total_days}",
        f"- Taille max : {max_size} (le {dates_str})",
        f"- Taille min : {min_size}",
        f"- Moyenne : {avg_size:.1f}",
        f"- Nombre de 0 : {zero_count} ({zero_count / total_days * 100:.1f}%)",
        f"- Nombre de 31 : {max31_count} ({max31_count / total_days * 100:.1f}%)",
    ]

    # ─── Génération du graphique ───
    W, H = 800, 400
    PAD_L, PAD_R, PAD_T, PAD_B = 60, 30, 30, 50
    graph_w = W - PAD_L - PAD_R
    graph_h = H - PAD_T - PAD_B
    MAX_VAL = 31

    img = Image.new("RGB", (W, H), (30, 30, 30))
    draw = ImageDraw.Draw(img)
    font_small = ImageFont.truetype("fonts/Impact.ttf", 14)
    font_title = ImageFont.truetype("fonts/Impact.ttf", 18)

    draw.text(
        (W // 2, 8),
        f"Évolution de {interaction.user.name}",
        fill=(255, 255, 255),
        font=font_title,
        anchor="mt"
    )

    # Grille Y
    for val in range(0, MAX_VAL + 1, 5):
        y = PAD_T + graph_h - int(val / MAX_VAL * graph_h)
        draw.line([(PAD_L, y), (W - PAD_R, y)], fill=(60, 60, 60), width=1)
        draw.text((PAD_L - 5, y), str(val),
                  fill=(180, 180, 180), font=font_small, anchor="rm")

    # Moyenne
    avg_y = PAD_T + graph_h - int(avg_size / MAX_VAL * graph_h)
    draw.line([(PAD_L, avg_y), (W - PAD_R, avg_y)],
              fill=(255, 200, 0), width=1)
    draw.text((W - PAD_R + 2, avg_y), "moy",
              fill=(255, 200, 0), font=font_small, anchor="lm")

    sizes_list = [e["size"] for e in entries]
    step = graph_w / max(total_days - 1, 1)

    def to_xy(i, s):
        x = PAD_L + int(i * step)
        y = PAD_T + graph_h - int(s / MAX_VAL * graph_h)
        return x, y

    # Courbe
    for i in range(total_days - 1):
        draw.line(
            [to_xy(i, sizes_list[i]), to_xy(i + 1, sizes_list[i + 1])],
            fill=(100, 180, 255),
            width=2
        )

    # Points
    for i, s in enumerate(sizes_list):
        x, y = to_xy(i, s)
        draw.ellipse([(x - 3, y - 3), (x + 3, y + 3)],
                     fill=(100, 180, 255))

    # Labels X
    label_indices = {0, total_days - 1}
    if total_days > 4:
        label_indices |= {
            total_days // 4,
            total_days // 2,
            3 * total_days // 4
        }

    for i in sorted(label_indices):
        x, _ = to_xy(i, 0)
        draw.text(
            (x, H - PAD_B + 5),
            entries[i]["date"],
            fill=(180, 180, 180),
            font=font_small,
            anchor="mt"
        )

    # Axes
    draw.line([(PAD_L, PAD_T), (PAD_L, PAD_T + graph_h)],
              fill=(200, 200, 200), width=2)
    draw.line([(PAD_L, PAD_T + graph_h), (W - PAD_R, PAD_T + graph_h)],
              fill=(200, 200, 200), width=2)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    await interaction.response.send_message(
        "\n".join(lines),
        file=discord.File(buf, filename="sexestats.png")
    )


async def setup(bot):
    # Replaces the default on_message: handle_message() calls bot.process_commands() itself
    @bot.event
    async def on_message(message):
        await handle_message(bot, message)

    @bot.listen()
    async def on_ready():
        await prepare(bot)

    bot.add_command(sexe)
    bot.tree.add_command(sexestats)
