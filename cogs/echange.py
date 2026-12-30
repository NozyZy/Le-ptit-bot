"""/echange: swap duplicates of the Pokédex with someone else."""
import datetime
import logging

import discord
from discord import app_commands
from discord.ext import commands

from pokedex_logic import SPECIES, Badge, TradeError, duplicates, find_species, save_pokedex_data, trade

logger = logging.getLogger(__name__)

# Below 15 minutes: after that, Discord refuses to edit the answer to a command
TRADE_TIMEOUT = 10 * 60


def badges_text(user: discord.abc.User, badges: list[Badge]) -> str:
    return f"\n🏅 {user.mention} débloque " + ", ".join(f"{b.emoji} **{b.name}**" for b in badges)


class TradeView(discord.ui.View):
    def __init__(self, cog: "EchangeCog", author: discord.Member, target: discord.Member, given: int, wanted: int):
        super().__init__(timeout=TRADE_TIMEOUT)
        self.cog = cog
        self.author = author
        self.target = target
        self.given = given
        self.wanted = wanted
        self.message: discord.InteractionMessage | None = None

    async def close(self, interaction: discord.Interaction, content: str):
        await interaction.response.edit_message(content=content, embed=None, view=None)

    @discord.ui.button(label="Accepter", style=discord.ButtonStyle.success, emoji="🤝")
    async def accept(self, interaction: discord.Interaction, _):
        if interaction.user.id != self.target.id:
            await interaction.response.send_message("C'est pas à toi qu'on parle.", ephemeral=True)
            return
        if self.is_finished():
            await interaction.response.defer()
            return
        # No await between this line and the end of trade(): two clicks can't trade twice
        self.stop()
        data = self.cog.pokedex_data()
        try:
            if data is None:
                raise TradeError("Le Pokédex est en panne, réessaie plus tard.")
            # The duplicates are checked again here: they may be gone since the proposal
            author_badges, target_badges = trade(data, str(self.author.id), self.given, str(self.target.id),
                                                 self.wanted, datetime.date.today())
        except TradeError as e:
            await self.close(interaction, f"❌ Échange annulé : {e}")
            return
        save_pokedex_data(data)
        given, wanted = SPECIES[self.given]["name"], SPECIES[self.wanted]["name"]
        logger.info(f"{self.author.name} - {interaction.guild.name} - "
                    f"A échangé {given} contre {wanted} avec {self.target.name}")
        text = (f"🤝 **Échange terminé !**\n{self.author.mention} reçoit **{wanted}**\n"
                f"{self.target.mention} reçoit **{given}**")
        for user, badges in ((self.author, author_badges), (self.target, target_badges)):
            if badges:
                text += badges_text(user, badges)
        await self.close(interaction, text[:2000])

    @discord.ui.button(label="Refuser", style=discord.ButtonStyle.danger, emoji="✖️")
    async def refuse(self, interaction: discord.Interaction, _):
        if interaction.user.id not in (self.author.id, self.target.id):
            await interaction.response.send_message("C'est pas à toi qu'on parle.", ephemeral=True)
            return
        self.stop()
        if interaction.user.id == self.author.id:
            text = f"❌ **{self.author.display_name}** retire son offre. Quel radin."
        else:
            text = f"❌ **{self.target.display_name}** refuse l'offre de **{self.author.display_name}**. Aïe."
        await self.close(interaction, text)

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(content="⌛ Échange expiré, personne n'a répondu.", embed=None, view=None)
            except discord.HTTPException:
                pass


class EchangeCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def pokedex_data(self) -> dict | None:
        """The data in memory of the Pokédex cog, which is the only one to load it."""
        cog = self.bot.get_cog("PokedexCog")
        return cog.data if cog else None

    def duplicate_choices(self, user_id: int, current: str) -> list[app_commands.Choice[str]]:
        entry = (self.pokedex_data() or {}).get(str(user_id), {})
        current = current.casefold().strip()
        return [
            app_commands.Choice(name=f"#{pid:04d} {SPECIES[pid]['name']} (×{count})", value=str(pid))
            for pid, count in duplicates(entry).items()
            if current in SPECIES[pid]["name"].casefold() or current == str(pid)
        ][:25]

    async def mine(self, interaction: discord.Interaction, current: str):
        return self.duplicate_choices(interaction.user.id, current)

    async def theirs(self, interaction: discord.Interaction, current: str):
        member = getattr(interaction.namespace, "membre", None)
        return self.duplicate_choices(member.id, current) if member else []

    @app_commands.command(name="echange", description="Échange un Pokémon que tu as en double")
    @app_commands.describe(membre="Avec qui ?", donne="Le doublon que tu donnes",
                           recoit="Le doublon que tu veux en retour")
    @app_commands.autocomplete(donne=mine, recoit=theirs)
    @app_commands.guild_only()
    async def echange(self, interaction: discord.Interaction, membre: discord.Member, donne: str, recoit: str):
        data = self.pokedex_data()
        given, wanted = find_species(donne), find_species(recoit)
        error = None
        if data is None:
            error = "Le Pokédex est en panne, réessaie plus tard."
        elif membre.id == interaction.user.id:
            error = "T'échanges avec toi-même ? T'as pas d'amis ?"
        elif membre.bot:
            error = "Les bots n'ont pas de Pokédex, on est au-dessus de ça."
        elif given is None or wanted is None:
            error = f"« {discord.utils.escape_markdown((donne if given is None else recoit)[:50])} » ? Connais pas ce Pokémon."
        elif given == wanted:
            error = "Échanger un Pokémon contre le même ? Génie."
        elif given not in duplicates(data.get(str(interaction.user.id), {})):
            error = f"T'as pas **{SPECIES[given]['name']}** en double. `/pokedex filtre:Doublons` pour voir les tiens."
        elif wanted not in duplicates(data.get(str(membre.id), {})):
            error = f"**{membre.display_name}** n'a pas **{SPECIES[wanted]['name']}** en double."
        if error:
            await interaction.response.send_message(error, ephemeral=True)
            return

        def is_new(user_id: int, pid: int) -> str:
            return " 🆕" if str(pid) not in data.get(str(user_id), {}).get("caught", {}) else ""

        embed = discord.Embed(title="🔄 Proposition d'échange", color=discord.Color.blue())
        embed.add_field(name=f"{interaction.user.display_name} donne",
                        value=f"**{SPECIES[given]['name']}**{is_new(membre.id, given)}")
        embed.add_field(name=f"{membre.display_name} donne",
                        value=f"**{SPECIES[wanted]['name']}**{is_new(interaction.user.id, wanted)}")
        embed.set_footer(text="Chacun garde un exemplaire, et les shiny ne s'échangent pas")
        view = TradeView(self, interaction.user, membre, given, wanted)
        await interaction.response.send_message(
            f"{membre.mention}, **{interaction.user.display_name}** te propose un échange !", embed=embed, view=view)
        view.message = await interaction.original_response()


async def setup(bot):
    await bot.add_cog(EchangeCog(bot))
