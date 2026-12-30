"""/rappel and /rappels: reminders, saved so that they survive a reboot."""
import logging
import re
import time
import uuid

import discord
from discord import app_commands
from discord.ext import commands, tasks

from storage import atomic_write_json, load_json_safely

logger = logging.getLogger(__name__)

REMINDERS_FILE = "data/rappels.json"
CHECK_SECONDS = 10
MIN_SECONDS = 60
MAX_SECONDS = 366 * 86400
MAX_PER_USER = 20
MAX_TEXT = 500
CONFIRMATION_SECONDS = 30
# Later than that, the bot apologizes
LATE_SECONDS = 5 * 60
# After that, stop trying to deliver a reminder that keeps failing
GIVE_UP_SECONDS = 24 * 3600

UNITS = {
    "sem": 7 * 86400, "semaine": 7 * 86400, "semaines": 7 * 86400,
    "j": 86400, "jour": 86400, "jours": 86400, "d": 86400,
    "h": 3600, "heure": 3600, "heures": 3600,
    "m": 60, "mn": 60, "min": 60, "minute": 60, "minutes": 60,
}


def parse_duration(text: str) -> int | None:
    """Seconds in '2h', '1h30', '45 min', '1j 12h'... None if it means nothing."""
    text = re.sub(r"\s+|\bet\b", "", text.lower())
    if not re.fullmatch(r"(\d{1,6}[a-z]+)+(\d{1,2})?", text):
        return None
    total = 0
    last_unit = None
    for number, unit in re.findall(r"(\d+)([a-z]*)", text):
        if not unit:
            # '1h30': a number alone is only understood after hours
            if last_unit != 3600:
                return None
            unit = "min"
        if unit not in UNITS:
            return None
        last_unit = UNITS[unit]
        total += int(number) * last_unit
    return total


class CancelSelect(discord.ui.Select):
    def __init__(self, cog: "RappelsCog", reminders: list[dict]):
        self.cog = cog
        super().__init__(placeholder="Annuler un rappel...", options=[
            discord.SelectOption(label=f"{i}. {r['texte']}"[:100], value=r["id"])
            for i, r in enumerate(reminders, start=1)
        ])

    async def callback(self, interaction: discord.Interaction):
        # The message is ephemeral: only the owner of the reminders can be here
        cancelled = self.cog.cancel(interaction.user.id, self.values[0])
        await interaction.response.edit_message(
            content="🗑️ Rappel annulé. Viens pas pleurer si t'oublies." if cancelled
            else "Trop tard, il est déjà parti celui-là.",
            view=None)


class RappelsCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        data = load_json_safely(REMINDERS_FILE, default=[])
        self.reminders: list[dict] = data if isinstance(data, list) else []

    async def cog_load(self):
        self.check_reminders.start()

    async def cog_unload(self):
        self.check_reminders.cancel()

    def save(self):
        atomic_write_json(REMINDERS_FILE, self.reminders, backup=True, ensure_ascii=False, indent=2)

    def of_user(self, user_id: int) -> list[dict]:
        return sorted((r for r in self.reminders if r["user"] == user_id), key=lambda r: r["quand"])

    def cancel(self, user_id: int, reminder_id: str) -> bool:
        kept = [r for r in self.reminders if not (r["id"] == reminder_id and r["user"] == user_id)]
        if len(kept) == len(self.reminders):
            return False
        self.reminders = kept
        self.save()
        return True

    # ───────── Delivery ─────────
    @tasks.loop(seconds=CHECK_SECONDS)
    async def check_reminders(self):
        now = time.time()
        for reminder in [r for r in self.reminders if r["quand"] <= now]:
            if reminder not in self.reminders:
                continue  # cancelled while the previous ones were being sent
            try:
                done = await self.deliver(reminder, now)
            except Exception as e:
                # Discord or the network is down: try again at the next check
                logger.warning(f"Rappel {reminder['id']} non envoyé : {e}")
                done = now - reminder["quand"] > GIVE_UP_SECONDS
            if done:
                self.reminders = [r for r in self.reminders if r["id"] != reminder["id"]]
                self.save()

    @check_reminders.before_loop
    async def wait_for_bot(self):
        await self.bot.wait_until_ready()

    async def deliver(self, reminder: dict, now: float) -> bool:
        """Send in the channel, else in private. True when there is nothing left to do."""
        user_id = reminder["user"]
        text = f"⏰ <@{user_id}> **{reminder['texte']}**\n-# Demandé <t:{int(reminder['cree'])}:R>"
        if now - reminder["quand"] > LATE_SECONDS:
            text += ". Désolé du retard, je faisais la sieste 😴"
        # Never ping the people mentioned in the text of the reminder
        mentions = discord.AllowedMentions(everyone=False, roles=False, users=[discord.Object(user_id)])

        if reminder["salon"]:
            try:
                channel = (self.bot.get_channel(reminder["salon"])
                           or await self.bot.fetch_channel(reminder["salon"]))
                await channel.send(text, allowed_mentions=mentions)
                return True
            except (discord.NotFound, discord.Forbidden):
                pass  # deleted channel, or not allowed anymore
        try:
            user = self.bot.get_user(user_id) or await self.bot.fetch_user(user_id)
            await user.send(text, allowed_mentions=mentions)
        except (discord.NotFound, discord.Forbidden):
            logger.info(f"Rappel {reminder['id']} abandonné : impossible de joindre la personne")
        return True

    # ───────── Commands ─────────
    @app_commands.command(name="rappel", description="Je te rappelle un truc, vu que t'as la mémoire d'un Magicarpe")
    @app_commands.describe(dans="Dans combien de temps ? (ex : 45min, 2h, 1h30, 3j)",
                           texte="Ce que tu vas oublier",
                           prive="En message privé plutôt qu'ici")
    async def rappel(self, interaction: discord.Interaction, dans: app_commands.Range[str, 1, 50],
                     texte: app_commands.Range[str, 1, MAX_TEXT], prive: bool = False):
        seconds = parse_duration(dans)
        if seconds is None:
            await interaction.response.send_message(
                "J'ai rien compris à ta durée. Essaie `45min`, `2h`, `1h30` ou `3j`.", ephemeral=True)
            return
        if not MIN_SECONDS <= seconds <= MAX_SECONDS:
            await interaction.response.send_message(
                "Entre 1 minute et 1 an, faut pas déconner non plus.", ephemeral=True)
            return
        if len(self.of_user(interaction.user.id)) >= MAX_PER_USER:
            await interaction.response.send_message(
                f"T'as déjà {MAX_PER_USER} rappels, achète-toi un agenda. (`/rappels` pour faire le ménage)",
                ephemeral=True)
            return

        now = time.time()
        in_channel = interaction.guild is not None and not prive
        reminder = {
            "id": uuid.uuid4().hex,
            "user": interaction.user.id,
            "salon": interaction.channel_id if in_channel else None,
            "texte": texte,
            "cree": now,
            "quand": now + seconds,
        }
        self.reminders.append(reminder)
        self.save()
        # The text is not logged, it may be personal
        logger.info(f"{interaction.user.name} - A créé un rappel")
        due = int(reminder["quand"])
        await interaction.response.send_message(
            f"⏰ Ok, rappel{'' if in_channel else ' en privé'} noté pour le <t:{due}:f> (<t:{due}:R>) : **{texte}**",
            ephemeral=prive, allowed_mentions=discord.AllowedMentions.none(),
            # Only visible to the user, and useless once read: don't let it hang around
            delete_after=CONFIRMATION_SECONDS if prive else None)

    @app_commands.command(name="rappels", description="Tes rappels en attente, et de quoi les annuler")
    async def rappels(self, interaction: discord.Interaction):
        reminders = self.of_user(interaction.user.id)
        if not reminders:
            await interaction.response.send_message("Aucun rappel. Soit t'as une vie simple, soit t'as oublié.",
                                                    ephemeral=True)
            return
        lines = []
        for i, reminder in enumerate(reminders, start=1):
            text = reminder["texte"]
            text = text if len(text) <= 60 else text[:59] + "…"
            lines.append(f"{i}. <t:{int(reminder['quand'])}:R> — {text}")
        view = discord.ui.View(timeout=120)
        view.add_item(CancelSelect(self, reminders))
        await interaction.response.send_message("**Tes rappels**\n" + "\n".join(lines), view=view, ephemeral=True)


async def setup(bot):
    await bot.add_cog(RappelsCog(bot))
