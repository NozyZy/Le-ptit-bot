"""/meteo: the weather of a city."""
import asyncio
import datetime
import logging

import discord
import requests
from discord import app_commands

from meteo import CREDIT, Place, comment, describe_sky, fetch_forecast, search_places

logger = logging.getLogger(__name__)

DAYS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
COLORS = {
    "soleil": 0xF4D03F,
    "pluie": 0x2481EF,
    "orage": 0x4F3F3D,
    "gris": 0xA0A2A0,
    "neige": 0x3DD9FF,
    "nuit": 0x1B2A49,
}


def degrees(value: float | None) -> str:
    return "?" if value is None else f"{round(value)}°C"


def build_embed(place: Place, forecast: dict) -> discord.Embed:
    current, daily = forecast["current"], forecast["daily"]
    sky = describe_sky(current["weather_code"], bool(current["is_day"]))
    embed = discord.Embed(
        title=f"{sky.emoji} Météo à {place.label}",
        description=(
            f"**{sky.name}**, **{degrees(current['temperature_2m'])}** "
            f"(ressenti {degrees(current['apparent_temperature'])})\n"
            f"💨 {round(current['wind_speed_10m'])} km/h · 💧 {current['precipitation']} mm\n\n"
            f"*{comment(current['temperature_2m'], sky.category)}*"
        ),
        color=COLORS.get(sky.category, 0xFCFCFC),
    )
    for i, iso_date in enumerate(daily["time"]):
        day = "Aujourd'hui" if i == 0 else DAYS[datetime.date.fromisoformat(iso_date).weekday()]
        day_sky = describe_sky(daily["weather_code"][i])
        rain = daily["precipitation_probability_max"][i]
        embed.add_field(
            name=day,
            value=(f"{day_sky.emoji} {day_sky.name}\n"
                   f"{degrees(daily['temperature_2m_min'][i])} / {degrees(daily['temperature_2m_max'][i])}\n"
                   f"☔ {'?' if rain is None else rain} %"),
        )
    embed.set_footer(text=CREDIT)
    return embed


async def suggest_cities(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    if len(current.strip()) < 2:
        return []
    try:
        # Discord only waits 3 seconds for the suggestions
        places = await asyncio.to_thread(search_places, current, 2)
    except (requests.RequestException, KeyError, ValueError):
        return []
    labels = dict.fromkeys(place.label for place in places if len(place.label) <= 100)
    return [app_commands.Choice(name=label, value=label) for label in list(labels)[:10]]


@app_commands.command(name="meteo", description="Pour savoir s'il pleut sans ouvrir tes volets")
@app_commands.describe(ville="La ville, avec le pays ou la région si besoin (ex : Paris, Texas)")
@app_commands.autocomplete(ville=suggest_cities)
@app_commands.checks.cooldown(3, 30)
async def meteo(interaction: discord.Interaction, ville: app_commands.Range[str, 1, 100]):
    await interaction.response.defer()
    try:
        places = await asyncio.to_thread(search_places, ville)
        if not places:
            await interaction.followup.send(
                f"« {discord.utils.escape_markdown(ville)} » ? Connais pas. T'es sûr que ça existe ?")
            return
        place = places[0]
        forecast = await asyncio.to_thread(fetch_forecast, place)
        embed = build_embed(place, forecast)
    except (requests.RequestException, KeyError, ValueError, TypeError) as e:
        logger.error(f"Météo indisponible : {e}")
        await interaction.followup.send("Le satellite est tombé en panne, réessaie plus tard 🛰️")
        return
    # The city is not logged: it may tell where someone lives
    logger.info(f"{interaction.user.name} - A demandé la météo")
    await interaction.followup.send(embed=embed)


async def setup(bot):
    bot.tree.add_command(meteo)
