import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from dico import MAX_CANDIDATES, Dico  # noqa: E402
from fonctions import findAndReplace  # noqa: E402

ALICE, BOB, GUILD = 1, 2, 10


class DicoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.seed = os.path.join(self.tmp.name, "seed.txt")
        self.live = os.path.join(self.tmp.name, "data", "dico.txt")
        self.optout = os.path.join(self.tmp.name, "data", "optout.json")
        with open(self.seed, "w", encoding="utf-8") as f:
            f.write("bonjour\nzèbre\n")
        self.dico = self.load()

    def load(self):
        return Dico(self.seed, self.live, self.optout)

    def saved(self):
        with open(self.live, encoding="utf-8") as f:
            return f.read().split()

    def test_first_start_copies_the_seed(self):
        self.assertEqual(self.saved(), ["bonjour", "zèbre"])

    def test_word_of_one_person_is_never_saved_nor_logged(self):
        with self.assertNoLogs("dico"):
            for _ in range(5):
                self.assertEqual(self.dico.learn("motdepasse", ALICE, GUILD), 0)
        self.assertNotIn("motdepasse", self.dico)
        self.assertNotIn("motdepasse", self.saved())

    def test_word_of_two_people_is_saved(self):
        self.dico.learn("Coucou toi", ALICE, GUILD)
        with self.assertLogs("dico") as logs:
            self.assertEqual(self.dico.learn("coucou", BOB, GUILD), 1)
        self.assertNotIn("coucou", "".join(logs.output))
        self.assertIn("coucou", self.dico)
        self.assertEqual(self.dico.words, sorted(self.dico.words))
        self.assertIn("coucou", self.load())

    def test_rejected_words(self):
        for user in (ALICE, BOB):
            self.dico.learn("abc123 aaargh l'eau " + "ab" * 14, user, GUILD)
        self.assertEqual(len(self.dico), 2)

    def test_server_can_refuse(self):
        self.dico.set_collection(GUILD, False)
        self.dico = self.load()  # survives a restart
        for user in (ALICE, BOB):
            self.dico.learn("coucou", user, GUILD)
        self.assertNotIn("coucou", self.dico)
        self.dico.set_collection(GUILD, True)
        self.assertTrue(self.load().collects(GUILD))

    def test_candidates_are_bounded(self):
        letters = "abcdefghijklmnopqrstuvwxyz"
        words = (a + b + c + d for a in letters for b in letters for c in letters for d in "xyz")
        self.dico.learn(" ".join(words), ALICE, GUILD)
        self.assertLessEqual(len(self.dico._candidates), MAX_CANDIDATES)

    def test_find_and_replace_ignores_single_letters(self):
        self.assertEqual(findAndReplace("a", ["a", "", "abri"]), "bri")


if __name__ == "__main__":
    unittest.main()
