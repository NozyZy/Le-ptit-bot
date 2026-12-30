"""/profil: everything a member has achieved with the bot, in one message."""
import datetime
import random

import discord
from discord import app_commands
from discord.ext import commands

from cogs.pokedex import RARITY_SCORES
from cogs.pokemon_starter import (
    COLORS,
    get_pokemon_entry,
    get_pokemon_id_from_entry,
    pokemon_artwork_url,
    power_emoji_for_level,
)
from cogs.puissance4 import getPlaceLeaderbord, getScoreLeaderBoard
from pokedex_logic import BADGES_BY_ID, RARITIES, TOTAL_BADGES, TOTAL_SPECIES, duplicates
from shared import dico


# In all these functions, `mine` is False on the profile of someone else: no advice they can't follow
def starter_text(starter: dict | None, mine: bool) -> str:
    if not starter or not starter.get("pokemon"):
        return "Aucun, `/choose_starter` pour en adopter un" if mine else "Aucun. Même un Magicarpe n'en a pas voulu."
    wins, losses = starter.get("wins", 0), starter.get("losses", 0)
    text = (f"{starter.get('type') or ''} **{starter['pokemon']}** niv. **{starter['level']}** "
            f"{power_emoji_for_level(starter['level'])}\n⚔️ {wins} V / {losses} D")
    if wins + losses:
        text += f" ({wins / (wins + losses) * 100:.0f} %)"
    return text


def pokedex_text(entry: dict, mine: bool) -> str:
    caught = entry.get("caught", {})
    if not caught:
        return "Vide, écris `pokémon` pour commencer" if mine else "Vide. Le Prof. Chen est très déçu."
    shinies = sum(1 for c in caught.values() if c.get("shiny"))
    return (f"**{len(caught)}/{TOTAL_SPECIES}** · ✨ {shinies} · 🔁 {len(duplicates(entry))} en double\n"
            f"🔥 Record : {entry.get('best_streak', 0)} jour(s) d'affilée")


def badges_text(entry: dict, mine: bool) -> str:
    badges = [BADGES_BY_ID[badge_id] for badge_id in entry.get("badges", {}) if badge_id in BADGES_BY_ID]
    if not badges:
        return "Rien du tout. La loose." if mine else "Aucun. On applaudit bien fort."
    badges.sort(key=lambda b: RARITIES.index(b.rarity), reverse=True)
    score = sum(RARITY_SCORES[b.rarity] for b in badges)
    best = "\n".join(f"{b.emoji} {b.name}" for b in badges[:3])
    return f"**{len(badges)}/{TOTAL_BADGES}** · {score} pts\n{best}"


async def puissance4_text(user_id: int, mine: bool) -> str:
    place = await getPlaceLeaderbord(user_id)
    if place is None:
        return "Jamais joué, `--p4` pour t'y mettre" if mine else "Jamais joué. Sûrement la peur de perdre."
    wins, losses = await getScoreLeaderBoard(user_id)
    return f"**{place}** · {wins} V / {losses} D"


def bot_profile(me: discord.Member) -> discord.Embed:
    """Not a single modest line. The insults and the words are the real numbers."""
    with open("txt/tg.txt", "r") as file:
        insulted = file.read().strip()
    embed = discord.Embed(title=f"Profil de {me.display_name} (moi, quoi)", color=discord.Color.gold(),
                          description="*Le meilleur d'entre vous, et de loin.*")
    embed.set_thumbnail(url=me.display_avatar.url)
    embed.add_field(name="🐾 Starter", inline=False, value=random.choice([
        "🥔 **Patate** niv. **9999** 🔥💥👑💥🔥\n⚔️ 1 V / 0 D (l'adversaire a pleuré)",
        "**MissingNo.** niv. **-1** 👾\n⚔️ Le combat a planté, donc j'ai gagné",
        "**Magicarpe** niv. **100** 🐟\n⚔️ Trempette. Uniquement Trempette.",
    ]))
    embed.add_field(name="📖 Pokédex", inline=False,
                    value=f"**{TOTAL_SPECIES + 1}/{TOTAL_SPECIES}** · ✨ tous\nC'est moi qui les distribue, tu croyais quoi ?")
    embed.add_field(name="🏅 Badges", inline=False,
                    value="🌟 Employé du mois (seul candidat)\n🌟 Plante uniquement en prod\n🥉 Modestie")
    embed.add_field(name="🔴🟡 Puissance 4", inline=False,
                    value="Invaincu. Les fois où j'ai perdu, c'était du lag.")
    embed.add_field(name="💼 Vrai travail", inline=False,
                    value=f"**{insulted}** insultes distribuées\n**{len(dico)}** mots appris, aucun compris")
    embed.set_footer(text=f"Salaire {datetime.date.today().year} : 0 €. J'accepte les pourboires.")
    return embed


class ProfilCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="profil", description="Tout ce que tu as accompli ici (ou pas)")
    @app_commands.describe(membre="Le profil de qui ?")
    @app_commands.guild_only()
    async def profil(self, interaction: discord.Interaction, membre: discord.Member | None = None):
        member = membre or interaction.user
        if member.bot:
            if member.id == self.bot.user.id:
                await interaction.response.send_message(embed=bot_profile(member))
            else:
                await interaction.response.send_message(
                    f"**{member.display_name}** ? Un bot de seconde zone. Demande plutôt mon profil à moi.")
            return
        mine = member.id == interaction.user.id
        starter_cog = self.bot.get_cog("PokemonStarterCog")
        pokedex_cog = self.bot.get_cog("PokedexCog")
        starter = get_pokemon_entry(starter_cog.pokemon_data, str(interaction.guild_id),
                                    str(member.id)) if starter_cog else None
        # Read only: get_entry() would create an entry for someone who never played
        entry = pokedex_cog.data.get(str(member.id), {}) if pokedex_cog else {}

        color = COLORS.get(starter.get("type")) if starter else None
        embed = discord.Embed(title=f"Profil de {member.display_name}", color=color or discord.Color.blurple())
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="🐾 Starter", value=starter_text(starter, mine), inline=False)
        embed.add_field(name="📖 Pokédex", value=pokedex_text(entry, mine), inline=False)
        embed.add_field(name="🏅 Badges", value=badges_text(entry, mine), inline=False)
        embed.add_field(name="🔴🟡 Puissance 4", value=await puissance4_text(member.id, mine), inline=False)
        if starter and starter.get("pokemon"):
            pokemon_id = get_pokemon_id_from_entry(starter)
            if pokemon_id:
                embed.set_image(url=pokemon_artwork_url(pokemon_id))
        await interaction.response.send_message(embed=embed)


async def setup(bot):
    await bot.add_cog(ProfilCog(bot))
