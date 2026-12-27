"""Dictionary of the bot, fed by the words of the messages.

Privacy rules:
- a word is only kept once MIN_USERS different people have used it. Until then it stays
  in memory, never on disk or in the logs: a password typed by mistake is not saved
- a server can refuse the collection (/collecte)
- the live file is in data/, ignored by git. txt/dico.txt is only the starting version
"""
import bisect
import logging
import os
import random
from collections import OrderedDict

from fonctions import verifAlphabet
from storage import atomic_write_json, atomic_write_text, load_json_safely

logger = logging.getLogger(__name__)

SEED_FILE = "txt/dico.txt"
DICO_FILE = "data/dico.txt"
OPTOUT_FILE = "data/dico_optout.json"

MIN_USERS = 2
MAX_WORD_LENGTH = 26
# Oldest candidates are forgotten first
MAX_CANDIDATES = 20_000


class Dico:
    """The whole dictionary stays in memory, the file is only written when a word is added."""

    def __init__(self, seed_file=SEED_FILE, dico_file=DICO_FILE, optout_file=OPTOUT_FILE):
        self.dico_file = dico_file
        self.optout_file = optout_file
        # First start: begin with the words of the seed file
        source = dico_file if os.path.exists(dico_file) else seed_file
        with open(source, "r", encoding="utf-8") as f:
            self._known = {line.strip() for line in f if line.strip()}
        self.words = sorted(self._known)
        self._candidates: OrderedDict[str, set[int]] = OrderedDict()
        self._optout = set(load_json_safely(optout_file, default=[]))
        if source != dico_file:
            self._save()

    def __len__(self):
        return len(self.words)

    def __contains__(self, word: str):
        return word in self._known

    def _save(self):
        atomic_write_text(self.dico_file, "".join(f"{word}\n" for word in self.words), encoding="utf-8")

    def random_word(self) -> str:
        return random.choice(self.words)

    # ── Collection ────────────────────────────────────────────────────────────

    def collects(self, guild_id: int) -> bool:
        return guild_id not in self._optout

    def set_collection(self, guild_id: int, enabled: bool):
        if enabled:
            self._optout.discard(guild_id)
        else:
            self._optout.add(guild_id)
        atomic_write_json(self.optout_file, sorted(self._optout), backup=True)

    def learn(self, text: str, user_id: int, guild_id: int) -> int:
        """Look for new words in a message, return how many were added."""
        if not self.collects(guild_id):
            return 0

        added = 0
        for word in set(text.lower().split()):
            if word in self._known or len(word) > MAX_WORD_LENGTH or not verifAlphabet(word):
                continue
            users = self._candidates.setdefault(word, set())
            users.add(user_id)
            if len(users) >= MIN_USERS:
                del self._candidates[word]
                self._known.add(word)
                bisect.insort(self.words, word)
                added += 1
            elif len(self._candidates) > MAX_CANDIDATES:
                self._candidates.popitem(last=False)

        if added:
            self._save()
            # Never log the words or their author
            logger.info(f"Dico : {added} nouveau(x) mot(s), total {len(self)}")
        return added
