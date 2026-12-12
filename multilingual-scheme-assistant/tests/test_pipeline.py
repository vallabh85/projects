"""Offline unit checks, including errors at the model boundary."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from scheme_assistant.assistant import Assistant
from scheme_assistant.config import Settings
from scheme_assistant.evaluate import metrics
from scheme_assistant.language import Plan, Profile, detect, extract
from scheme_assistant.prepare import windows
from scheme_assistant.ranking import distinct, filtered
from scheme_assistant.web import app

HIT = dict(scheme_id="demo", scheme_name="Demo", review_status="partial",
           states=["Telangana"], categories=["agriculture"], section="eligibility",
           text="landholding farmers aged 18 to 59 years", score=0.85, chunk_id="123abc",
           source_url="https://www.telangana.gov.in/", date_scraped="2026-01-01")


def fake(score=0.85, model="off"):
    """A small in-memory engine, with no network calls."""
    row = dict(HIT, score=score)
    return Assistant(Settings(ollama_model=model),
                     SimpleNamespace(rows=[row], search=lambda q, k: [row]))


class PipelineChecks(unittest.TestCase):
    def test_metrics(self):
        self.assertEqual(metrics(["x", "b", "a"], {"a", "b"}),
                         {"R1": 0, "R3": 1, "R5": 1, "MRR": 0.5})
        self.assertEqual(metrics([], {"a"})["MRR"], 0)

    def test_overlap(self):
        self.assertEqual(list(windows("1 2 3 4 5", 3, 1)), [(0, "1 2 3"), (2, "3 4 5")])
        with self.assertRaises(ValueError):
            list(windows("x", 2, 2))

    def test_dedup_and_scope(self):
        national = dict(HIT, states=[], scheme_id="national")
        self.assertEqual(filtered("Maharashtra", [HIT, national]), [national])
        self.assertEqual(distinct([HIT, HIT]), [HIT])

    def test_scripts(self):
        self.assertEqual([detect(s) for s in ["tea", "किसान", "రైతు"]], ["en", "hi", "te"])

    def test_strict_json(self):
        with self.assertRaises(ValidationError):
            Profile(english="x", age="22", state=None, occupation=None,
                    annual_income_inr=None, category=None, topic=None)

    def test_abstain(self):
        self.assertFalse(fake(0.1).answer("farmer")["matches"])
        self.assertFalse(fake().answer("pizza delivery")["matches"])

    def test_age_and_quote(self):
        answer = fake().answer("I am a 70-year-old farmer", "te")
        card = answer["matches"][0]
        self.assertIn("వయస్సు", card["why"])
        self.assertEqual(card["claims"][0]["quote"], HIT["text"])
        self.assertTrue(card["document_note"])

    @patch("scheme_assistant.language.structured", side_effect=OSError)
    def test_model_down(self, mock):
        self.assertFalse(extract("farmer", Settings(ollama_model="demo"))[1])

    @patch("scheme_assistant.assistant.structured")
    @patch("scheme_assistant.assistant.extract")
    def test_reject_hallucinated_id(self, profile, planner):
        profile.return_value = (extract("farmer", Settings())[0], True)
        planner.return_value = Plan(relevant=True, first="benefits", focus_id="invented")
        self.assertFalse(fake().answer("farmer")["matches"])

    @patch("scheme_assistant.web.service", return_value=fake())
    def test_api(self, mock):
        client = TestClient(app)
        self.assertEqual(client.post("/ask", json={"query": "  "}).status_code, 422)
        result = client.post("/ask", json={"query": "farmer"}).json()
        self.assertEqual(result["matches"][0]["scheme_id"], "demo")
