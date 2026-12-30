"""Run from the repository root: python -m unittest discover -s tests"""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import meteo  # noqa: E402
from cogs import pokemon_starter  # noqa: E402


def weather(code, is_day=True):
    return meteo.FightWeather("Brest", "France", meteo.describe_sky(code, is_day), 12.0)


class PlaceTest(unittest.TestCase):
    RESULTS = [
        {"name": "Paris", "country": "France", "country_code": "FR", "admin1": "Île-de-France",
         "latitude": 48.85, "longitude": 2.35},
        {"name": "Paris", "country": "États-Unis", "country_code": "US", "admin1": "Texas",
         "latitude": 33.66, "longitude": -95.55},
    ]

    def countries(self, query, results=None):
        return [p.country for p in meteo.matching_places(self.RESULTS if results is None else results, query)]

    def test_hints(self):
        self.assertEqual(self.countries("Paris"), ["France", "États-Unis"])
        for query in ("Paris, Texas", "paris , etats-unis", "Paris, US", "Paris, Texas, États-Unis"):
            self.assertEqual(self.countries(query), ["États-Unis"], query)
        self.assertEqual(self.countries("Paris, Belgique"), [])
        self.assertEqual(self.countries("Paris", []), [])

    def test_french_city_first_only_if_big_enough(self):
        def results(population):
            return [{"name": "Valence", "country": "Espagne", "country_code": "ES", "population": 824340,
                     "latitude": 39.5, "longitude": -0.4},
                    {"name": "Valence", "country": "France", "country_code": "FR", "population": population,
                     "admin1": "Auvergne-Rhône-Alpes", "latitude": 44.9, "longitude": 4.9}]
        self.assertEqual(self.countries("valence", results(63864))[0], "France")
        self.assertEqual(self.countries("valence", results(5000))[0], "Espagne")
        self.assertEqual(self.countries("valence, espagne", results(63864)), ["Espagne"])

    def test_exact_name_first_with_a_region(self):
        results = [{"name": name, "country": "France", "admin1": "Auvergne-Rhône-Alpes", "latitude": 45, "longitude": 6}
                   for name in ("Tours-en-Savoie", "Tours")]
        self.assertEqual(meteo.matching_places(results, "Tours, Auvergne-Rhône-Alpes")[0].name, "Tours")

    def test_label_has_no_repetition(self):
        self.assertEqual(meteo.Place("Singapour", "", "Singapour", 1, 1).label, "Singapour")


class FightTest(unittest.TestCase):
    def test_boosts(self):
        for code, boosted in ((0, "🔥"), (63, "💧"), (95, "💧"), (3, "🌿"), (73, None), (12345, None)):
            for type_ in pokemon_starter.POKEMON_TYPES:
                expected = meteo.WEATHER_BOOST if type_ == boosted else 1.0
                self.assertEqual(meteo.weather_multiplier(weather(code), type_), expected, (code, type_))

    def test_no_sun_at_night_and_no_weather(self):
        self.assertEqual(meteo.weather_multiplier(weather(0, is_day=False), "🔥"), 1.0)
        self.assertEqual(meteo.weather_multiplier(None, "🔥"), 1.0)

    def test_damage(self):
        fire, water = {"type": "🔥", "level": 100}, {"type": "🔥", "level": 100}
        with mock.patch("random.uniform", return_value=1.0), mock.patch("random.random", return_value=0.9):
            normal, _ = pokemon_starter.compute_damage(fire, water)
            boosted, _ = pokemon_starter.compute_damage(fire, water, weather(0))
        self.assertAlmostEqual(boosted / normal, meteo.WEATHER_BOOST, delta=0.02)


if __name__ == "__main__":
    unittest.main()
