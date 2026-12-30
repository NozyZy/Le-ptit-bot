"""Run from the repository root: python -m unittest discover -s tests"""
import datetime
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import discord  # noqa: E402

from cogs import anniversaire, rappels  # noqa: E402

FORBIDDEN = discord.Forbidden(mock.Mock(status=403, reason=""), "")


class DurationTest(unittest.TestCase):
    def test_valid(self):
        for text, seconds in (("45min", 2700), ("2h", 7200), ("1h30", 5400), ("1 h 30 min", 5400), ("3J", 259200),
                              ("1j 12h", 129600), ("2 heures et 5 minutes", 7500), ("1sem", 604800), ("10m", 600)):
            self.assertEqual(rappels.parse_duration(text), seconds, text)

    def test_invalid(self):
        for text in ("", "demain", "30", "h", "-2h", "2x", "1j30", "2h30h30x", "1.5h", "9999999999h"):
            self.assertIsNone(rappels.parse_duration(text), text)


class DeliveryTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.object(rappels, "REMINDERS_FILE", os.path.join(folder.name, "r.json"))
        patch.start()
        self.addCleanup(patch.stop)
        self.channel = mock.Mock(send=mock.AsyncMock())
        self.user = mock.Mock(send=mock.AsyncMock())
        self.bot = mock.Mock(get_channel=mock.Mock(return_value=self.channel),
                             get_user=mock.Mock(return_value=self.user))
        self.cog = rappels.RappelsCog(self.bot)

    def add(self, delay, channel=5):
        now = time.time()
        self.cog.reminders.append({"id": str(len(self.cog.reminders)), "user": 1, "salon": channel, "texte": "pâtes",
                                   "cree": now - 60, "quand": now + delay})
        self.cog.save()

    async def check(self):
        await self.cog.check_reminders.coro(self.cog)

    async def test_only_due_reminders_are_sent_once(self):
        self.add(-1)
        self.add(3600)
        await self.check()
        await self.check()
        self.assertEqual(self.channel.send.await_count, 1)
        # Reloaded from the disk, like after a reboot
        self.assertEqual([r["id"] for r in rappels.RappelsCog(self.bot).reminders], ["1"])

    async def test_falls_back_to_private_message(self):
        self.channel.send.side_effect = FORBIDDEN
        self.add(-1)
        await self.check()
        self.assertEqual(self.user.send.await_count, 1)
        self.assertEqual(self.cog.reminders, [])

    async def test_network_error_is_retried(self):
        self.channel.send.side_effect = OSError("down")
        self.add(-1)
        await self.check()
        self.assertEqual(len(self.cog.reminders), 1)
        self.channel.send.side_effect = None
        await self.check()
        self.assertEqual(self.cog.reminders, [])

    async def test_cancel_only_your_own(self):
        self.add(3600)
        self.assertFalse(self.cog.cancel(2, "0"))
        self.assertTrue(self.cog.cancel(1, "0"))


class BirthdayTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.b = anniversaire.Birthdays(os.path.join(folder.name, "a.json"))

    def test_dates(self):
        self.assertTrue(anniversaire.is_valid_date(29, 2))
        self.assertFalse(anniversaire.is_valid_date(31, 4))
        leap = {"jour": 29, "mois": 2}
        self.assertTrue(anniversaire.is_birthday(leap, datetime.date(2027, 2, 28)))
        self.assertFalse(anniversaire.is_birthday(leap, datetime.date(2028, 2, 28)))
        self.assertTrue(anniversaire.is_birthday(leap, datetime.date(2028, 2, 29)))

    def test_the_person_has_the_last_word(self):
        self.assertEqual(self.b.set(1, 2, 5, 6), "ok")
        self.assertEqual(self.b.set(1, 1, 7, 6), "ok")
        self.assertEqual(self.b.set(1, 2, 5, 6), "deja")
        self.b.forget(1)
        self.assertIsNone(self.b.get(1))
        self.assertEqual(self.b.set(1, 2, 5, 6), "refus")
        self.assertEqual(self.b.set(1, 1, 5, 6), "ok")

    def test_sent_once_a_year_even_if_the_date_changes(self):
        self.b.set(1, 1, 5, 6)
        self.assertEqual(self.b.due(datetime.datetime(2027, 6, 5, 8, 59)), [])
        self.assertEqual(self.b.due(datetime.datetime(2027, 6, 5, 9)), [1])
        self.b.mark_sent(1, 2027)
        self.b.set(1, 1, 6, 6)
        self.assertEqual(self.b.due(datetime.datetime(2027, 6, 6, 9)), [])
        self.assertEqual(self.b.due(datetime.datetime(2028, 6, 6, 9)), [1])


if __name__ == "__main__":
    unittest.main()
