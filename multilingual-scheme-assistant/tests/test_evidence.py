"""Ensure benefit qualifiers survive the default chunk and localization paths."""

import unittest
from pathlib import Path
from types import SimpleNamespace

from scheme_assistant.assistant import Assistant
from scheme_assistant.config import Settings
from scheme_assistant.prepare import chunks, read_records


class EvidenceChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        records = read_records(Path("data/seeds/schemes.jsonl"))
        cls.rows = [row for r in records for row in chunks(r, 128, 12)]
        cls.app = Assistant(Settings(), SimpleNamespace(rows=cls.rows))

    def test_source_locations(self):
        for row in self.rows:
            self.assertTrue(row["locators"])
            self.assertTrue(row["source_url"].startswith("https://"))
            if row["scheme_id"] == "tg-rythu-bima":
                self.assertTrue(row["source_url"].endswith("#page=89"))

    def test_qualifiers_in_each_language(self):
        phrases = {
            "tg-gruha-jyothi": ["regular tariff", "सामान्य दर", "సాధారణ ధర"],
            "tg-cheyutha": ["empanelled hospitals", "पैनल", "జాబితాలో"],
            "tg-rythu-bima": ["death of an insured farmer", "मृत्यु", "మరణం"],
        }
        for sid, expected in phrases.items():
            hit = self.app.by_scheme[sid][0]
            for lang, phrase in zip(("en", "hi", "te"), expected):
                with self.subTest(scheme=sid, language=lang):
                    claim = self.app.card(hit, lang, None, "benefits")["claims"][0]
                    self.assertIn(phrase, claim["text"])
                    self.assertIn(expected[0], claim["quote"])
                    self.assertTrue(claim["locators"])
                    self.assertEqual(claim["url"], hit["source_url"])
