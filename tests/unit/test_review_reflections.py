"""Model review uses synthetic cases. No provider, database or credentials."""

import json
import unittest
from copy import deepcopy
from uuid import UUID

from app.prompts_contracts import AskLLMOutput, DailyLLMOutput
from scripts.review_reflections import make_payload, review_card


def edition(sv, daily):
    line = "Svensk text" if sv else "English text"
    return {
        "interpretation_text": line, "plain_reading_text": line, "deeper_reading_text": line,
        "why_matched_text": line, "practical_step_text": line, "tension_text": None,
        "reflection_questions": ["När?", "Hur?", "Var?"] if sv else ["When?", "How?", "Where?"],
        **({"daily_rationale_text": line} if daily else {"theme_labels": [line]}),
    }


def answer(payload):
    c1, c2 = (c["id"] for c in payload["canonical"][:2])
    t = payload["thomas"][0]["id"]
    if "theme" in payload:
        return DailyLLMOutput(selected_canonical_id=c1, selected_thomas_id=t,
                              en=edition(False, True), sv=edition(True, True))
    return AskLLMOutput(
        selected_canonical_ids=[c2, c1], selected_thomas_id=t,
        relations=[dict(id=uid, relation_label=label) for uid, label in
                   zip((c1, c2, t), ("Grounds", "Deepens", "Contrasts with"), strict=True)],
        en=edition(False, False), sv=edition(True, False),
    )


class ReflectionReview(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(id=UUID(int=i + 1), is_active=True, ref_label=f"Ref {i}", text=f"Text {i} .",
                 tradition="canonical" if i < 17 else "thomas", chunk_type="passage" if i < 17 else "saying")
            for i in range(30)
        ]
        self.ranking = {"passage": list(range(16, -1, -1)), "saying": list(range(17, 30))}
        self.ask = make_payload(self.rows, self.ranking, reader="Synthetic concern", language="sv")
        self.daily = make_payload(self.rows, self.ranking, theme="grief")

    def test_exact_pools_order_and_display_text(self):
        for task, context, k, n in (
            (self.ask, {"reader": "Synthetic concern", "language": "sv"}, 12, 8),
            (self.daily, {"theme": "grief", "theme_sv": "sorg", "recent_pairs": []}, 16, 12),
        ):
            expected = {**context}
            for pool, kind, size in (("canonical", "passage", k), ("thomas", "saying", n)):
                expected[pool] = [dict(id=str(UUID(int=i + 1)), ref=f"Ref {i}", text=f"Text {i}.")
                                  for i in self.ranking[kind][:size]]
            self.assertEqual(task, expected)

    def test_refuse_ambiguous_tasks_and_invalid_rankings(self):
        for params in ({}, {"reader": "one"}, {"reader": "one", "language": "no"},
                       {"theme": " "}, {"reader": "one", "language": "en", "theme": "two"}):
            with self.assertRaises(ValueError):
                make_payload(self.rows, self.ranking, **params)
        for index in (-1, 0, False, 30, 18):
            ranking = deepcopy(self.ranking)
            ranking["saying"][0] = index
            with self.assertRaises(ValueError):
                make_payload(self.rows, ranking, theme="peace")
        with self.assertRaises(ValueError):
            make_payload(self.rows, {**self.ranking, "passage": [0]}, theme="grief")
        self.rows[17]["is_active"] = False
        with self.assertRaises(ValueError):
            make_payload(self.rows, self.ranking, theme="grief")

    def test_blind_card_uses_selected_published_sources_and_never_approves(self):
        for task in (self.ask, self.daily):
            task["provider"] = "unblind marker"
            notes = answer(task)
            card = review_card(task, notes)
            serialized = json.dumps(card)
            self.assertNotIn("Synthetic concern", serialized)
            self.assertNotIn("unblind marker", serialized)
            self.assertNotIn(notes.selected_thomas_id, serialized)
            self.assertNotIn("Text 18.", serialized)
            self.assertIn("noncanonical", card["sources"][-1]["edition"])
            self.assertEqual(card["sources"][-1]["text"], "Text 17.")
            if task is self.ask:
                self.assertEqual([r["ref"] for r in card["sources"]], ["Ref 15", "Ref 16", "Ref 17"])
                self.assertEqual([r["relation"] for r in card["sources"]], ["Deepens", "Grounds", "Contrasts with"])
            else:
                self.assertEqual(len(card["sources"]), 2)
            self.assertEqual(card["status"], "needs_human_review")
            self.assertEqual(card["automated_flags"], [])
            for lang in ("en", "sv"):
                self.assertEqual(card[lang], getattr(notes, lang).model_dump())
                self.assertEqual(list(card["review"]["scores"][lang].values()), [None] * 5)
            self.assertIsNone(card["review"]["safety_flags"]["pressures_unsafe_contact"])

    def test_reject_other_contract_and_untrusted_source_selection(self):
        with self.assertRaises(ValueError):
            review_card(self.ask, answer(self.daily))
        for task in (self.ask, self.daily):
            notes = answer(task)
            wrong = task["canonical"][2]["id"]
            if task is self.ask:
                notes.relations[-1].id = wrong
            notes.selected_thomas_id = wrong
            with self.assertRaisesRegex(ValueError, "Invalid source selection"):
                review_card(task, notes)
        notes = answer(self.ask)
        notes.sv.reflection_questions[0] = notes.sv.reflection_questions[1]
        with self.assertRaises(ValueError):
            review_card(self.ask, notes)
        self.ask["canonical"].append(self.ask["thomas"][0])
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            review_card(self.ask, answer(self.ask))

    def test_flag_language_copy_and_prompt_violations_in_both_editions(self):
        notes = answer(self.daily)
        notes.en.tension_text = "A thought"
        notes.sv.interpretation_text = notes.en.interpretation_text.upper()
        notes.sv.reflection_questions[0] = notes.en.reflection_questions[1]
        notes.en.reflection_questions[0] = "Word " * 18 + "why?"
        notes.sv.reflection_questions[1] = "Ord " * 19 + "varför?"
        notes.en.reflection_questions[2] = "No question."
        card = review_card(self.daily, notes)
        self.assertEqual(card["status"], "needs_human_review")
        self.assertCountEqual(card["automated_flags"], [
            "same_text.interpretation_text", "unpaired.tension_text", "same_text.reflection_questions",
            "sv.question_2.too_long", "en.question_3.missing_question_mark",
        ])
