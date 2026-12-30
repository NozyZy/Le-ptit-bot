"""/anniversaire: a funny private message on the birthday of the people who are registered."""
import datetime
import logging
import random

import discord
from discord import app_commands
from discord.ext import commands, tasks

from storage import atomic_write_json, load_json_safely

logger = logging.getLogger(__name__)

BIRTHDAYS_FILE = "data/anniversaires.json"
CHECK_MINUTES = 10
# Nobody wants to be woken up at midnight
SEND_HOUR = 9

MONTHS = ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août", "Septembre", "Octobre",
          "Novembre", "Décembre"]

MESSAGES = [
    "JOYEUX ANNIVERSAIRE {user} !!! 🎂\nUn an de plus, et toujours pas foutu de battre un bot au Puissance 4.",
    "Bon anniv {user} 🎉\nT'as pris un niveau ! Tes stats n'ont pas bougé, par contre.",
    "Oh, {user} évolue ! 🎶\n...\nAh bah non. Juste un an de plus. Joyeux anniversaire quand même 🎂",
    "{user}, c'est ton anniversaire 🥳\nJ'ai cherché un cadeau, mais je suis un bot fauché. Tiens : 🥔",
    "Joyeux anniversaire {user} ! 🎈\nD'après mes calculs, t'es désormais trop vieux pour ces conneries. Moi non.",
    "HAPPY BIRTHDAY {user} 🎂\nSouffle tes bougies, mais appelle les pompiers avant, on sait jamais.",
    "Bon anniversaire {user} 🎁\nTon dos commence à craquer, c'est normal, c'est le bruit de la sagesse.",
    "Quoi ? {user} a encore vieilli ? 👴\nFélicitations, t'as survécu un an de plus en lisant mes messages. "
    "Joyeux anniversaire !",
]


def is_valid_date(day: int, month: int) -> bool:
    try:
        datetime.date(2024, month, day)  # leap year: February 29th is accepted
    except ValueError:
        return False
    return True


def is_birthday(entry: dict, today: datetime.date) -> bool:
    day, month = entry["jour"], entry["mois"]
    if (day, month) == (29, 2):
        try:
            datetime.date(today.year, 2, 29)
        except ValueError:
            day = 28
    return (today.day, today.month) == (day, month)


class Birthdays:
    """The rules, without any Discord code.

    An entry is either a date, or {"refus": true} for someone who does not want any.
    """

    def __init__(self, path: str = BIRTHDAYS_FILE):
        self.path = path
        data = load_json_safely(path, default={})
        self.data: dict[str, dict] = data if isinstance(data, dict) else {}

    def save(self):
        atomic_write_json(self.path, self.data, backup=True, ensure_ascii=False, indent=2)

    def get(self, user_id: int) -> dict | None:
        entry = self.data.get(str(user_id))
        return entry if entry and "jour" in entry else None

    def set(self, user_id: int, author_id: int, day: int, month: int) -> str:
        """Returns 'ok', 'refus' or 'deja' (someone who chose their own date has the last word)."""
        old = self.data.get(str(user_id), {})
        if author_id != user_id:
            if old.get("refus"):
                return "refus"
            if old.get("par") == user_id:
                return "deja"
        entry = {"jour": day, "mois": month, "par": author_id}
        if "dernier" in old:
            # Kept, or changing the date every day would send a message every day
            entry["dernier"] = old["dernier"]
        self.data[str(user_id)] = entry
        self.save()
        return "ok"

    def forget(self, user_id: int):
        self.data[str(user_id)] = {"refus": True}
        self.save()

    def due(self, now: datetime.datetime) -> list[int]:
        if now.hour < SEND_HOUR:
            return []
        return [int(uid) for uid, entry in self.data.items()
                if "jour" in entry and entry.get("dernier") != now.year and is_birthday(entry, now.date())]

    def mark_sent(self, user_id: int, year: int):
        entry = self.get(user_id)
        if entry:
            entry["dernier"] = year
            self.save()


@app_commands.guild_only()
class AnniversaireCog(commands.GroupCog, group_name="anniversaire",
                      group_description="Je souhaite les anniversaires en privé, à ma façon"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.birthdays = Birthdays()

    async def cog_load(self):
        self.check_birthdays.start()

    async def cog_unload(self):
        self.check_birthdays.cancel()

    @tasks.loop(minutes=CHECK_MINUTES)
    async def check_birthdays(self):
        now = datetime.datetime.now()
        for user_id in self.birthdays.due(now):
            try:
                await self.wish(user_id)
            except (discord.NotFound, discord.Forbidden):
                logger.info("Anniversaire non souhaité : messages privés fermés ou compte supprimé")
            except Exception as e:
                # Discord or the network is down: try again at the next check
                logger.warning(f"Anniversaire non souhaité : {e}")
                continue
            self.birthdays.mark_sent(user_id, now.year)

    @check_birthdays.before_loop
    async def wait_for_bot(self):
        await self.bot.wait_until_ready()

    async def wish(self, user_id: int):
        entry = self.birthdays.get(user_id)
        if not entry:
            return
        user = self.bot.get_user(user_id) or await self.bot.fetch_user(user_id)
        text = random.choice(MESSAGES).format(user=user.mention)
        if entry["par"] != user_id:
            text += (f"\n\n-# C'est <@{entry['par']}> qui a balancé ta date. "
                     "Si ça te saoule : `/anniversaire oublier` sur un serveur où je suis.")
        await user.send(text)

    # ───────── Commands ─────────
    @app_commands.command(name="definir", description="Donne-moi ton anniversaire, ou celui de quelqu'un d'autre")
    @app_commands.describe(jour="Le jour", mois="Le mois", membre="Si c'est pas le tien : la victime")
    @app_commands.choices(mois=[app_commands.Choice(name=name, value=i) for i, name in enumerate(MONTHS, start=1)])
    async def definir(self, interaction: discord.Interaction, jour: app_commands.Range[int, 1, 31],
                      mois: app_commands.Choice[int], membre: discord.Member | None = None):
        # Every answer is ephemeral: the date is personal, and the message has to be a surprise
        target = membre or interaction.user
        if target.bot:
            await interaction.response.send_message("Un bot n'a pas d'anniversaire. Et ça me rend triste 😢",
                                                    ephemeral=True)
            return
        if not is_valid_date(jour, mois.value):
            await interaction.response.send_message(f"Le {jour} {mois.name.lower()} ? T'as séché le CP ou quoi ?",
                                                    ephemeral=True)
            return

        result = self.birthdays.set(target.id, interaction.user.id, jour, mois.value)
        if result == "refus":
            text = f"**{target.display_name}** ne veut pas qu'on lui souhaite. Respect."
        elif result == "deja":
            text = f"**{target.display_name}** m'a déjà donné sa date en personne, je lui fais plus confiance qu'à toi."
        else:
            whose = "ton anniversaire" if target == interaction.user else f"l'anniversaire de **{target.display_name}**"
            text = f"🎂 C'est noté : {whose}, c'est le **{jour} {mois.name.lower()}**. Ça va être gênant."
            logger.info(f"{interaction.user.name} - A enregistré un anniversaire")
        await interaction.response.send_message(text, ephemeral=True)

    @app_commands.command(name="voir", description="La date que j'ai pour toi")
    async def voir(self, interaction: discord.Interaction):
        entry = self.birthdays.get(interaction.user.id)
        if not entry:
            text = "Je connais pas ton anniversaire. `/anniversaire definir` si tu veux un message (gênant)."
        else:
            text = f"🎂 J'ai le **{entry['jour']} {MONTHS[entry['mois'] - 1].lower()}**."
            if entry["par"] != interaction.user.id:
                text += f" C'est <@{entry['par']}> qui a balancé."
        await interaction.response.send_message(text, ephemeral=True)

    @app_commands.command(name="oublier", description="J'oublie ta date, et personne d'autre ne pourra la remettre")
    async def oublier(self, interaction: discord.Interaction):
        self.birthdays.forget(interaction.user.id)
        await interaction.response.send_message(
            "C'est oublié, et personne ne pourra la remettre à ta place. "
            "Si tu changes d'avis : `/anniversaire definir`.", ephemeral=True)


async def setup(bot):
    await bot.add_cog(AnniversaireCog(bot))
