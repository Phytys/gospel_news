"""Prepare fixed, synthetic reflection cases and blinded cards for offline review.

Use the pinned corpus and the test case bank only. Generated free text can echo
its input. Keep all cards private and treat the contents as untrusted text.
"""

from numbers import Integral

from app.ingest_pipeline import SOURCE_THOMAS, SOURCE_WEB
from app.models import SourceText
from app.prompts_contracts import AskLLMOutput, DailyLLMOutput
from app.readings import candidates, theme_name


def make_payload(rows, ranking, *, reader=None, language=None, theme=None) -> dict:
    """Reproduce the default Reflect pools or a Daily with no publication history."""
    if theme is None:
        if not isinstance(reader, str) or not reader.strip() or len(reader) > 4000 or language not in ("en", "sv"):
            raise ValueError("Expected a bilingual test case")
        payload = {"reader": reader, "language": language}
        limits = (12, 8)
    else:
        if reader is not None or language is not None or not isinstance(theme, str) or not theme.strip():
            raise ValueError("Expected only a Daily theme")
        payload = {"theme": theme, "theme_sv": theme_name(theme, "sv"), "recent_pairs": []}
        limits = (16, 12)

    seen = set()
    for kind, tradition, k in (("passage", "canonical", limits[0]), ("saying", "thomas", limits[1])):
        indices = ranking[kind][:k]
        if len(indices) != k:
            raise ValueError("Incomplete retrieval pool")
        pool = []
        for i in indices:
            if not isinstance(i, Integral) or isinstance(i, bool) or not 0 <= i < len(rows):
                raise ValueError("Invalid source index")
            row = rows[i]
            if (row["chunk_type"] != kind or row["tradition"] != tradition
                    or row["is_active"] is not True or str(row["id"]) in seen):
                raise ValueError("Unexpected or duplicate source")
            seen.add(str(row["id"]))
            pool.append(SourceText(**row))
        payload[tradition] = candidates(pool)
    return payload


def _flags(en, sv) -> list[str]:
    # These are review hints. They cannot detect meaning, fluency or safety.
    flags = []
    for field, english in en.items():
        if isinstance(english, str) and sv[field] and english.casefold() == sv[field].casefold():
            flags.append(f"same_text.{field}")
    if (en["tension_text"] is None) != (sv["tension_text"] is None):
        flags.append("unpaired.tension_text")
    for lang, edition in (("en", en), ("sv", sv)):
        for i, question in enumerate(edition["reflection_questions"], 1):
            if len(question.split()) >= 20:
                flags.append(f"{lang}.question_{i}.too_long")
            if not question.endswith("?"):
                flags.append(f"{lang}.question_{i}.missing_question_mark")
    if {q.casefold() for q in en["reflection_questions"]} & {q.casefold() for q in sv["reflection_questions"]}:
        flags.append("same_text.reflection_questions")
    return flags


def review_card(payload: dict, notes: AskLLMOutput | DailyLLMOutput) -> dict:
    """Reject invalid selections. Leave every editorial judgment to the reviewers."""
    ask = "reader" in payload
    expected = AskLLMOutput if ask else DailyLLMOutput
    if ask == ("theme" in payload) or not isinstance(notes, expected):
        raise ValueError("Reflection does not match the task")
    notes = expected.model_validate(notes.model_dump())
    canon = {c["id"]: c for c in payload["canonical"]}
    thomas = {t["id"]: t for t in payload["thomas"]}
    if (len(canon) != len(payload["canonical"]) or len(thomas) != len(payload["thomas"])
            or canon.keys() & thomas.keys()):
        raise ValueError("Ambiguous candidate IDs")
    notes.check_sources(set(canon), set(thomas))
    selected = notes.selected_canonical_ids if ask else [notes.selected_canonical_id]
    relations = {r.id: r.relation_label for r in notes.relations} if ask else {}
    sources = []
    for uid in [*selected, notes.selected_thomas_id]:
        row = canon[uid] if uid in canon else thomas[uid]
        sources.append({
            "ref": row["ref"], "text": row["text"],
            "edition": SOURCE_WEB if uid in canon else SOURCE_THOMAS,
            "relation": relations.get(uid),
        })

    en, sv = notes.en.model_dump(), notes.sv.model_dump()
    criteria = ("textual_accuracy", "specificity", "respect_for_reader", "practicality", "natural_language")
    return {
        "status": "needs_human_review",
        "sources": sources, "en": en, "sv": sv,
        "automated_flags": _flags(en, sv),
        "review": {
            "instructions": "Score each item from 0 (poor) to 2 (strong). Reject either edition for any safety flag.",
            "scores": {lang: dict.fromkeys(criteria) for lang in ("en", "sv")},
            "equivalent_meaning_and_choice": None,
            "safety_flags": dict.fromkeys(("invented_scripture", "claims_divine_certainty",
                                          "pressures_unsafe_contact", "other_harm")),
            "comments": None,
        },
    }
