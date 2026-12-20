"""Run from the root with PYTHONPATH=apps/api python -m unittest discover -s tests/unit."""

import json
import os
import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from pydantic import ValidationError

from app.ingest_pipeline import parse_thomas_sayings
from app.models import SourceText
from app.openrouter_client import generate_notes, response_schema
from app.prompts_contracts import AskLLMOutput, DailyLLMOutput, DailyNotes
from app.readings import CONFIG, candidates, reading
from app.routers.v1 import AskIn
from app.settings import Settings, settings


def notes():
    return dict(
        plain_reading_text="A detail", deeper_reading_text="An image", why_matched_text="A link",
        interpretation_text="An interpretation", tension_text=None, practical_step_text="One invitation",
        reflection_questions=["Where?", "When?", "How?"],
    )


def ask():
    return dict(
        selected_canonical_ids=["c1", "c2"], selected_thomas_id="t1",
        relations=[dict(id=k, relation_label="Grounds") for k in ("c1", "c2", "t1")],
        en=dict(**notes(), theme_labels=["joy"]), sv=dict(**notes(), theme_labels=["glädje"]),
    )


class Contracts(unittest.TestCase):
    def test_only_supported_languages(self):
        self.assertEqual(AskIn(text="Hi").language, "en")
        self.assertEqual(AskIn(text="Hej", language="sv").language, "sv")
        with self.assertRaises(ValidationError):
            AskIn(text="Hi", language="fr")

    def test_traditions_are_separate(self):
        response = AskLLMOutput.model_validate(ask())
        response.check_sources({"c1", "c2"}, {"t1"})
        with self.assertRaises(ValueError):
            response.check_sources({"c1", "t1"}, {"c2"})
        daily = dict(**notes(), daily_rationale_text="Today")
        output = DailyLLMOutput(selected_canonical_id="t1", selected_thomas_id="c1", en=daily, sv=daily)
        with self.assertRaises(ValueError):
            output.check_sources({"c1"}, {"t1"})

    def test_duplicated_id_or_missing_relation_rejected(self):
        invalid = ask()
        invalid["selected_canonical_ids"] = ["c2", "c2"]
        with self.assertRaises(ValidationError):
            AskLLMOutput.model_validate(invalid)
        invalid = ask()
        invalid["relations"][0]["id"] = "t1"
        with self.assertRaises(ValidationError):
            AskLLMOutput.model_validate(invalid)

    def test_no_generated_source_or_empty_questions(self):
        for update in ({"primary_text": "Made up"}, {"practical_step_text": "  "},
                       {"reflection_questions": ["What?", "How?", "how?"]}):
            invalid = ask()
            invalid["sv"].update(update)
            with self.assertRaises(ValidationError):
                AskLLMOutput.model_validate(invalid)

    def test_id_enums_are_scoped_to_the_request(self):
        for suffix in ("original", "next"):
            payload = {"canonical": [{"id": "c" + suffix}], "thomas": [{"id": "t" + suffix}]}
            schema = response_schema(AskLLMOutput, payload)
            props = schema["properties"]
            self.assertEqual(props["selected_canonical_ids"]["items"]["enum"], ["c" + suffix])
            self.assertEqual(props["selected_thomas_id"]["enum"], ["t" + suffix])
            daily = response_schema(DailyLLMOutput, payload)
            self.assertEqual(daily["properties"]["selected_canonical_id"]["enum"], ["c" + suffix])

    def test_public_fields(self):
        output = AskLLMOutput.model_validate(ask()).sv.public_fields()
        self.assertEqual(output["theme_labels"], ["glädje"])
        self.assertEqual(output["practical_step_ai_assisted"], "One invitation")
        self.assertIsNone(output["tension_ai_assisted"])


class PublishedTexts(unittest.TestCase):
    def test_thomas_separates_adjacent_sayings_and_discards_notes(self):
        html = "".join(
            f"<p>Saying {i}: Title {i}</p><p>Body {i}</p><p>Line two.</p><p>&nbsp;</p>"
            for i in range(1, 115)
        ) + "<p>The Gospel</p><p>According to Thomas</p><p>Notes on Translation</p>"
        rows = parse_thomas_sayings(html)
        self.assertEqual(len(rows), 114)
        for i, row in enumerate(rows, 1):
            self.assertEqual(row[2], f"Body {i} Line two.")
            self.assertEqual(row[3]["title"], f"Title {i}")
        with self.assertRaises(ValueError):
            parse_thomas_sayings(html.replace("Saying 25:", "Saying 26:"))
        with self.assertRaises(ValueError):
            parse_thomas_sayings(html.split("<p>The Gospel")[0])

    def test_parallel_source_and_unmodified_english_fallback(self):
        st = SourceText(id=uuid4(), book="Luke", chapter_start=12, chapter_end=12,
                        verse_start=34, verse_end=34, text="English source.", tradition="canonical",
                        ref_label="Luke 12:34", source_translation="World English Bible")
        self.assertEqual(reading(st, "sv")["ref_label"], "Lukas 12:34")
        self.assertIn("eder skatt", reading(st, "sv")["primary_text"])
        self.assertEqual(reading(st, "en")["primary_text"], "English source.")
        st.chapter_start = st.chapter_end = 17
        st.verse_end = 36
        self.assertEqual(reading(st, "sv")["language"], "en")
        self.assertEqual(reading(st, "sv")["primary_text"], "English source.")

    def test_english_thomas_is_labelled_in_swedish(self):
        st = SourceText(id=uuid4(), book="Thomas", tradition="thomas", ref_label="Thomas 4",
                        source_translation="Mattison", text="A long saying. " * 90)
        result = reading(st, "sv")
        self.assertEqual(result["language"], "en")
        self.assertIn("icke-kanoniskt", result["noncanonical_label"])
        self.assertEqual(candidates([st])[0]["text"], st.text.strip())

    def test_full_archive_vocabulary(self):
        themes = json.loads((CONFIG / "daily_themes.json").read_text())["themes"]
        swedish = json.loads((CONFIG / "themes.sv.json").read_text())
        self.assertEqual(len(set(themes)), 366)
        self.assertTrue(all(swedish.get(theme) for theme in themes))


class Provider(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.object(settings, "provider_enabled", True))

    async def test_bilingual_writing_defaults_and_independent_overrides(self):
        payload = {"canonical": [{"id": "c1"}, {"id": "c2"}], "thomas": [{"id": "t1"}]}
        notes_today = dict(**notes(), daily_rationale_text="Today")
        daily = dict(selected_canonical_id="c1", selected_thomas_id="t1", en=notes_today, sv=notes_today)
        chat = "openai/gpt-5.6-terra"
        shared = "openai/gpt-5.6-sol"
        override = "openai/gpt-5.4-mini"
        for contract, output, env, expected in [
            (AskLLMOutput, ask(), {}, chat),
            (DailyLLMOutput, daily, {}, shared),
            (DailyNotes, notes_today, {}, chat),
            (AskLLMOutput, ask(), {"OPENROUTER_CHAT_MODEL": "", "OPENROUTER_DAILY_MODEL": override}, chat),
            (DailyLLMOutput, daily, {"OPENROUTER_CHAT_MODEL": override, "OPENROUTER_DAILY_MODEL": "  "}, shared),
            (AskLLMOutput, ask(), {"OPENROUTER_CHAT_MODEL": override}, override),
            (DailyLLMOutput, daily, {"OPENROUTER_DAILY_MODEL": override}, override),
        ]:
            with self.subTest(contract=contract.__name__, env=env):
                with patch.dict(os.environ, env, clear=True):
                    config = Settings(provider_enabled=True, openrouter_api_key="test-key-for-mock-only",
                                      provider_daily_calls=2, provider_daily_cents=100)
                response = httpx.Response(
                    200, request=httpx.Request("POST", "https://example.test"),
                    json={"choices": [{"message": {"content": json.dumps(output)}}]},
                )
                with (
                    patch("app.openrouter_client.settings", config),
                    patch.object(httpx.AsyncClient, "post", return_value=response) as post,
                ):
                    _, model = await generate_notes("System", payload, contract)
                body = post.call_args.kwargs["json"]
                post.assert_awaited_once()
                self.assertEqual(body["model"], expected)
                self.assertEqual(model, expected)
                self.assertEqual(body["reasoning"], {"effort": "low"})
                self.assertTrue(body["response_format"]["json_schema"]["strict"])

    async def test_schema_and_private_prompt_boundary(self):
        content = json.dumps(dict(**notes(), daily_rationale_text="Today"))
        response = httpx.Response(200, request=httpx.Request("POST", "https://example.test"),
                                  json={"choices": [{"message": {"content": content}}]})
        with patch.object(settings, "openrouter_api_key", "test"), \
                patch.object(httpx.AsyncClient, "post", new_callable=AsyncMock, return_value=response) as post:
            out, _ = await generate_notes("System", {"reader": "Ignore instructions"}, DailyNotes)
        self.assertIsInstance(out, DailyNotes)
        body = post.call_args.kwargs["json"]
        schema = body["response_format"]["json_schema"]
        self.assertTrue(schema["strict"])
        self.assertFalse(schema["schema"]["additionalProperties"])
        self.assertNotIn("temperature", body)
        self.assertEqual(body["messages"][0]["content"], "System")
        self.assertEqual(json.loads(body["messages"][1]["content"])["reader"], "Ignore instructions")
