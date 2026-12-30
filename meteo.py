"""Weather from Open-Meteo (free, no API key), and its effect on Pokémon fights.

No discord import here, so the rules can be unit-tested on their own.
The functions doing requests are slow: always call them with asyncio.to_thread().
"""
import random
import unicodedata
from dataclasses import dataclass

import requests

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT = 6
FORECAST_DAYS = 4  # today + 3
# From this population, a French city wins over a bigger foreign one with the same name
FRENCH_CITY_POPULATION = 50_000
# The licence of Open-Meteo (CC BY 4.0) asks to credit it
CREDIT = "Météo par Open-Meteo.com"

# Same strength as a type advantage in a fight
WEATHER_BOOST = 1.10

# WMO codes: https://open-meteo.com/en/docs -> (emoji, description, category)
WMO = {
    0: ("☀️", "Grand soleil", "soleil"),
    1: ("🌤️", "Plutôt ensoleillé", "soleil"),
    2: ("⛅", "Éclaircies", "soleil"),
    3: ("☁️", "Couvert", "gris"),
    45: ("🌫️", "Brouillard", "gris"),
    48: ("🌫️", "Brouillard givrant", "gris"),
    51: ("🌦️", "Petite bruine", "pluie"),
    53: ("🌦️", "Bruine", "pluie"),
    55: ("🌧️", "Grosse bruine", "pluie"),
    56: ("🌧️", "Bruine verglaçante", "pluie"),
    57: ("🌧️", "Grosse bruine verglaçante", "pluie"),
    61: ("🌦️", "Petite pluie", "pluie"),
    63: ("🌧️", "Pluie", "pluie"),
    65: ("🌧️", "Grosse pluie", "pluie"),
    66: ("🌧️", "Pluie verglaçante", "pluie"),
    67: ("🌧️", "Grosse pluie verglaçante", "pluie"),
    71: ("🌨️", "Petite neige", "neige"),
    73: ("🌨️", "Neige", "neige"),
    75: ("❄️", "Grosse neige", "neige"),
    77: ("🌨️", "Neige en grains", "neige"),
    80: ("🌦️", "Petites averses", "pluie"),
    81: ("🌧️", "Averses", "pluie"),
    82: ("⛈️", "Averses violentes", "pluie"),
    85: ("🌨️", "Averses de neige", "neige"),
    86: ("❄️", "Grosses averses de neige", "neige"),
    95: ("⛈️", "Orage", "orage"),
    96: ("⛈️", "Orage avec grêle", "orage"),
    99: ("⛈️", "Orage avec grosse grêle", "orage"),
}
NIGHT_NAMES = {0: "Nuit claire", 1: "Nuit plutôt claire", 2: "Nuit un peu nuageuse"}

# Category of weather -> boosted starter type. Snow and clear nights help nobody.
BOOSTED_TYPES = {"soleil": "🔥", "pluie": "💧", "orage": "💧", "gris": "🌿"}

FIGHT_SENTENCES = {
    "soleil": "Ça tape fort, les flammes sont en feu (logique)",
    "pluie": "Il pleut des cordes, les types Eau sont comme chez eux",
    "orage": "Ça pète de partout, les types Eau adorent",
    "gris": "Temps de merde bien humide, les plantes kiffent",
    "neige": "Tout le monde se les gèle, personne n'est avantagé",
    "nuit": "Il fait nuit noire, personne n'y voit rien, donc aucun avantage",
}

# Where the fights take place: (city, country, latitude, longitude)
FIGHT_CITIES = [
    ("Paris", "France", 48.85, 2.35),
    ("Marseille", "France", 43.30, 5.37),
    ("Brest", "France", 48.39, -4.49),
    ("Montcuq", "France", 44.34, 1.21),
    ("Bruxelles", "Belgique", 50.85, 4.35),
    ("Londres", "Royaume-Uni", 51.51, -0.13),
    ("Bergen", "Norvège", 60.39, 5.32),
    ("Reykjavik", "Islande", 64.15, -21.94),
    ("Madrid", "Espagne", 40.42, -3.70),
    ("Naples", "Italie", 40.85, 14.27),
    ("Athènes", "Grèce", 37.98, 23.73),
    ("Istanbul", "Turquie", 41.01, 28.98),
    ("Le Caire", "Égypte", 30.04, 31.24),
    ("Marrakech", "Maroc", 31.63, -7.98),
    ("Dakar", "Sénégal", 14.72, -17.47),
    ("Abidjan", "Côte d'Ivoire", 5.36, -4.01),
    ("Le Cap", "Afrique du Sud", -33.92, 18.42),
    ("Saint-Denis", "La Réunion", -20.88, 55.45),
    ("Dubaï", "Émirats arabes unis", 25.20, 55.27),
    ("Mumbai", "Inde", 19.08, 72.88),
    ("Bangkok", "Thaïlande", 13.76, 100.50),
    ("Singapour", "Singapour", 1.35, 103.82),
    ("Tokyo", "Japon", 35.68, 139.69),
    ("Séoul", "Corée du Sud", 37.57, 126.98),
    ("Sydney", "Australie", -33.87, 151.21),
    ("Wellington", "Nouvelle-Zélande", -41.29, 174.78),
    ("Papeete", "Polynésie française", -17.54, -149.57),
    ("Honolulu", "États-Unis", 21.31, -157.86),
    ("Seattle", "États-Unis", 47.61, -122.33),
    ("Las Vegas", "États-Unis", 36.17, -115.14),
    ("Montréal", "Canada", 45.50, -73.57),
    ("Mexico", "Mexique", 19.43, -99.13),
    ("Fort-de-France", "Martinique", 14.61, -61.07),
    ("Cayenne", "Guyane", 4.92, -52.31),
    ("Rio de Janeiro", "Brésil", -22.91, -43.17),
    ("Ushuaïa", "Argentine", -54.80, -68.30),
]


@dataclass
class Place:
    name: str
    region: str
    country: str
    latitude: float
    longitude: float

    @property
    def label(self) -> str:
        parts = [self.name]
        if self.region and self.region != self.name:
            parts.append(self.region)
        if self.country and self.country != self.name:
            parts.append(self.country)
        return ", ".join(parts)


@dataclass
class Sky:
    """What the sky looks like for a WMO code."""
    emoji: str
    name: str
    category: str


@dataclass
class FightWeather:
    city: str
    country: str
    sky: Sky
    temperature: float

    @property
    def boosted_type(self) -> str | None:
        return BOOSTED_TYPES.get(self.sky.category)


def describe_sky(code: int, is_day: bool = True) -> Sky:
    if not is_day and code in NIGHT_NAMES:
        return Sky("🌙", NIGHT_NAMES[code], "nuit")
    return Sky(*WMO.get(code, ("❔", "Temps bizarre", "inconnu")))


def _simplify(text: str) -> str:
    """Lowercase, without accents: 'États-Unis' -> 'etats-unis'."""
    decomposed = unicodedata.normalize("NFKD", text.strip().casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _to_place(result: dict) -> Place:
    return Place(result["name"], result.get("admin1") or "", result.get("country") or "",
                 result["latitude"], result["longitude"])


def _is_big_french_city(result: dict, city: str) -> bool:
    return (result.get("country_code") == "FR" and _simplify(result["name"]) == _simplify(city)
            and (result.get("population") or 0) >= FRENCH_CITY_POPULATION)


def matching_places(results: list[dict], query: str) -> list[Place]:
    """Places matching 'city' or 'city, region, country', the most likely first.

    Open-Meteo sorts by population: without a priority to France, 'Valence' is in Spain.
    """
    city, *hints = [part.strip() for part in query.split(",")]
    hints = {_simplify(hint) for hint in hints if hint}
    matching = [r for r in results if hints <= {
        _simplify(r.get(key) or "") for key in ("name", "country", "country_code", "admin1", "admin2")}]
    # Stable sorts: the order of Open-Meteo is kept for the rest
    if hints:
        # 'Tours, Auvergne-Rhône-Alpes' is not Tours-en-Savoie. Not without a hint: 'München' is
        # called Munich in French, a hamlet with the exact name must not win
        matching.sort(key=lambda r: _simplify(r["name"]) != _simplify(city))
    else:
        matching.sort(key=lambda r: not _is_big_french_city(r, city))
    return [_to_place(r) for r in matching]


def search_places(query: str, timeout: float = TIMEOUT) -> list[Place]:
    """Find cities: 'Lyon', or 'Paris, Texas' to choose the region or the country."""
    city = query.partition(",")[0].strip()
    if not city:
        return []
    response = requests.get(GEOCODING_URL, timeout=timeout, params={"name": city, "count": 30, "language": "fr"})
    response.raise_for_status()
    return matching_places(response.json().get("results") or [], query)


def fetch_forecast(place: Place) -> dict:
    response = requests.get(FORECAST_URL, timeout=TIMEOUT, params={
        "latitude": place.latitude,
        "longitude": place.longitude,
        "current": "temperature_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m,is_day",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": "auto",
        "forecast_days": FORECAST_DAYS,
    })
    response.raise_for_status()
    return response.json()


def fetch_fight_weather() -> FightWeather:
    """The real weather, right now, of a random city."""
    city, country, latitude, longitude = random.choice(FIGHT_CITIES)
    response = requests.get(FORECAST_URL, timeout=TIMEOUT, params={
        "latitude": latitude, "longitude": longitude, "current": "temperature_2m,weather_code,is_day"})
    response.raise_for_status()
    current = response.json()["current"]
    return FightWeather(city, country, describe_sky(current["weather_code"], bool(current["is_day"])),
                        current["temperature_2m"])


def weather_multiplier(weather: FightWeather | None, pokemon_type: str | None) -> float:
    if weather and pokemon_type and weather.boosted_type == pokemon_type:
        return WEATHER_BOOST
    return 1.0


def fight_weather_text(weather: FightWeather) -> str:
    text = (f"{weather.sky.emoji} **{weather.sky.name}**, {round(weather.temperature)}°C\n"
            f"{FIGHT_SENTENCES.get(weather.sky.category, 'Aucune idée de ce que ça change')}")
    if weather.boosted_type:
        text += f"\n{weather.boosted_type} **+{round((WEATHER_BOOST - 1) * 100)}%** de dégâts"
    return text


def comment(temperature: float, category: str) -> str:
    """A stupid sentence about the weather. Extreme temperatures come first."""
    if temperature >= 35:
        sentences = ["Va mourir ailleurs, ici c'est déjà un four", "Même Dracaufeu demande un ventilo"]
    elif temperature <= -10:
        sentences = ["Sors pas, tu vas perdre un orteil", "Même Artikodin met une écharpe"]
    else:
        sentences = {
            "soleil": ["Sors toucher de l'herbe, t'as plus d'excuse", "Mets de la crème, tête de homard"],
            "pluie": ["Parfait pour rester ici à me parler", "T'as pas de parapluie ? Cheh"],
            "orage": ["Va pas jouer au golf, crétin", "C'est Électhor qui fait la gueule"],
            "gris": ["Un temps à l'image de ta vie", "50 nuances de rien du tout"],
            "neige": ["Mange pas la neige jaune", "Le premier qui glisse a perdu"],
            "nuit": ["Et sinon, tu dors quand ?", "Va te coucher, il fait nuit"],
        }.get(category, ["Franchement, regarde par la fenêtre"])
    return random.choice(sentences)
