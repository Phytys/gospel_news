"""Resolve a database selection against published editions. Never ask a model for source text."""

from functools import cache
import json
from pathlib import Path

from .models import SourceText
from .prompts_contracts import Language
from .text_sanitize import sanitize_source_display

CONFIG = Path(__file__).resolve().parents[1] / "config"
BOOKS_SV = {"Matthew": "Matteus", "Mark": "Markus", "Luke": "Lukas", "John": "Johannes", "Thomas": "Tomas"}


@cache
def _index(filename: str) -> dict[str, str]:
    return json.loads((CONFIG / filename).read_text(encoding="utf-8"))


def theme_name(theme: str, language: Language) -> str:
    if language == "sv":
        return _index("themes.sv.json").get(theme.strip().casefold(), theme)
    return theme


def _swedish_text(row: SourceText) -> str | None:
    if row.tradition != "canonical" or row.chapter_start != row.chapter_end:
        return None
    if not row.chapter_start or not row.verse_start or not row.verse_end:
        return None
    verses = _index("sv1917.json")
    parts = [verses.get(f"{row.book} {row.chapter_start}:{number}", "")
             for number in range(row.verse_start, row.verse_end + 1)]
    # Editions sometimes omit or renumber a verse. Never splice languages or drop a verse.
    return " ".join(parts) if parts and all(parts) else None


def reading(row: SourceText, language: Language) -> dict:
    swedish = _swedish_text(row) if language == "sv" else None
    ref = row.ref_label
    if language == "sv" and row.book in BOOKS_SV:
        ref = ref.replace(row.book, BOOKS_SV[row.book], 1)
    result = {
        "id": str(row.id),
        "ref_label": ref,
        "book": row.book,
        "tradition": row.tradition,
        "language": "sv" if swedish else "en",
        "source_translation": "Svenska 1917" if swedish else row.source_translation,
        "primary_text": swedish or sanitize_source_display(row.text),
        "theme_tags": row.theme_tags or [],
    }
    if row.tradition == "thomas":
        result["noncanonical_label"] = (
            "Tomasevangeliet (icke-kanoniskt)" if language == "sv" else "Gospel of Thomas (noncanonical)"
        )
    return result


def candidates(rows: list[SourceText]) -> list[dict]:
    # Full chunks preserve the ends of sentences and the context the reader will see.
    return [{"id": str(row.id), "ref": row.ref_label, "text": sanitize_source_display(row.text)} for row in rows]
