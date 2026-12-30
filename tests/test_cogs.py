"""Load the whole bot, without connecting to Discord."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# In another process: bot.py reads its arguments and the environment when imported
SCRIPT = """
import asyncio
import bot

async def load():
    for extension in bot.EXTENSIONS:
        await bot.bot.load_extension(extension)
    print("COMMANDS", *sorted(c.name for c in bot.bot.commands))
    print("SLASH", *sorted(c.name for c in bot.bot.tree.get_commands()))

asyncio.run(load())
"""

COMMANDS = ("amongus calcul clear crypt dhcp dico game help isPrime master p4 poll presentation prime puissance4 "
            "randint random randomWord repeat serverinfo sexe sync")
SLASH = ("meteo rappel rappels anniversaire echange profil activity addquidenous amitie ask badge_leaderboard badges ban chat choose_starter collecte combat")


class CogsTest(unittest.TestCase):
    def test_every_cog_loads(self):
        # The bot writes in txt/ and data/ when it starts: run it in a copy, never on the real data
        with tempfile.TemporaryDirectory() as folder:
            shutil.copytree(os.path.join(ROOT, "txt"), os.path.join(folder, "txt"),
                            ignore=shutil.ignore_patterns("prime*.txt"))
            shutil.copytree(os.path.join(ROOT, "database"), os.path.join(folder, "database"))
            os.mkdir(os.path.join(folder, "data"))
            env = {**os.environ, "PRODUCTION_TOKEN": "test", "DEVELOPMENT_TOKEN": "test", "PYTHONPATH": ROOT}
            result = subprocess.run([sys.executable, "-c", SCRIPT], cwd=folder, env=env, capture_output=True,
                                    text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = dict(line.split(" ", 1) for line in result.stdout.splitlines() if " " in line)
        self.assertEqual(lines["COMMANDS"], COMMANDS)
        self.assertLessEqual(set(SLASH.split()), set(lines["SLASH"].split()))

    def test_readme_has_the_right_invite_link(self):
        sys.path.insert(0, ROOT)
        from config import BOT_PERMISSIONS, INVITE_URL
        self.assertFalse(BOT_PERMISSIONS.administrator)
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            self.assertIn(INVITE_URL, f.read())


if __name__ == "__main__":
    unittest.main()
