from __future__ import annotations

import json
import logging
import uuid
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import AsyncSessionLocal
from ..embeddings import embed_text
from ..models import DailyEntry, DailyHistoryAntiRepeat, DailySupplement
from ..openrouter_client import generate_notes
from ..prompts_contracts import DailyLLMOutput, DailyNotes, Language
from ..prompts_messages import DAILY_SYSTEM, TRANSLATE_DAILY_SYSTEM
from ..readings import candidates, theme_name
from ..retrieval import search_by_embedding
from ..settings import settings

logger = logging.getLogger(__name__)


def editorial_today() -> date:
    tz_name = (settings.daily_timezone_default or "UTC").strip() or "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except (ValueError, KeyError):
        logger.warning("editorial_today: invalid DAILY_TIMEZONE_DEFAULT=%r, using UTC", tz_name)
        tz = ZoneInfo("UTC")
    return datetime.now(tz).date()


def _theme_for_date(d: date) -> str:
    config = Path(__file__).resolve().parents[2] / "config" / "daily_themes.json"
    themes = json.loads(config.read_text(encoding="utf-8"))["themes"]
    return themes[(d.timetuple().tm_yday - 1) % len(themes)]


async def get_daily(session: AsyncSession, *, entry_date: date | None = None) -> DailyEntry | None:
    return await session.scalar(
        select(DailyEntry).where(
            DailyEntry.entry_date == (entry_date or editorial_today()), DailyEntry.is_published.is_(True)
        )
    )


async def list_published_daily_summaries(session: AsyncSession, language: Language = "en") -> list[dict]:
    res = await session.execute(
        select(DailyEntry.entry_date, DailyEntry.theme_label)
        .where(DailyEntry.is_published.is_(True))
        .order_by(DailyEntry.entry_date.desc())
    )
    return [{"entry_date": d.isoformat(), "theme_label": theme_name(t, language)} for d, t in res.all()]


async def _lock_day(session: AsyncSession, day: date) -> None:
    # A worker, an API process and a reader can all race at midnight. Pay for just one generation.
    await session.execute(text("SELECT pg_advisory_xact_lock(75610, :day)"), {"day": day.toordinal()})


async def generate_daily_for_date(session: AsyncSession, target_date: date, *, replace: bool = False) -> DailyEntry:
    await _lock_day(session, target_date)
    existing = await session.scalar(select(DailyEntry).where(DailyEntry.entry_date == target_date))
    if existing and not replace:
        raise ValueError(f"Daily entry already exists for {target_date}")

    theme = _theme_for_date(target_date)
    search = dict(
        query_embedding=await embed_text(theme),
        embedding_model=settings.openrouter_embed_model,
        embedding_dim=settings.openrouter_embed_dimensions,
        embedding_version=settings.embedding_version,
    )
    canonical = await search_by_embedding(session, tradition="canonical", chunk_types=("passage",), top_k=16, **search)
    thomas = await search_by_embedding(session, tradition="thomas", chunk_types=("saying",), top_k=12, **search)
    if not canonical or not thomas:
        raise RuntimeError("Insufficient candidates for daily generation")

    history = await session.scalars(
        select(DailyHistoryAntiRepeat)
        .where(DailyHistoryAntiRepeat.entry_date < target_date)
        .order_by(DailyHistoryAntiRepeat.entry_date.desc()).limit(14)
    )
    payload = {
        "theme": theme,
        "theme_sv": theme_name(theme, "sv"),
        "recent_pairs": [[str(row.canonical_id), str(row.thomas_id)] for row in history],
        "canonical": candidates(canonical),
        "thomas": candidates(thomas),
    }
    out, model = await generate_notes(DAILY_SYSTEM, payload, DailyLLMOutput)
    out.check_sources({str(r.id) for r in canonical}, {str(r.id) for r in thomas})
    cid = uuid.UUID(out.selected_canonical_id)
    tid = uuid.UUID(out.selected_thomas_id)

    # Replace atomically only after both languages and both source IDs have validated.
    if existing:
        await session.delete(existing)
        await session.execute(delete(DailyHistoryAntiRepeat).where(DailyHistoryAntiRepeat.entry_date == target_date))
        await session.flush()

    entry = DailyEntry(
        entry_date=target_date,
        theme_label=theme,
        canonical_source_text_id=cid,
        thomas_source_text_id=tid,
        **out.en.model_dump(exclude={"practical_step_text"}),
        generation_model=model,
        generation_prompt_version=settings.prompt_version,
        is_published=True,
    )
    session.add(entry)
    await session.flush()
    session.add(DailySupplement(
        daily_entry_id=entry.id,
        practical_step_en=out.en.practical_step_text,
        notes_sv=out.sv.model_dump(),
        generation_model=model,
        generation_prompt_version=settings.prompt_version,
    ))
    session.add(DailyHistoryAntiRepeat(entry_date=target_date, canonical_id=cid, thomas_id=tid))
    await session.commit()
    return entry


async def daily_notes(session: AsyncSession, entry: DailyEntry, language: Language) -> dict:
    supplement = await session.get(DailySupplement, entry.id)
    english = {
        name: getattr(entry, name) for name in DailyNotes.model_fields if name != "practical_step_text"
    }
    if language == "sv" and not supplement and settings.openrouter_api_key:
        # Legacy archive. Translate the commentary once, without resampling or sending primary texts.
        await _lock_day(session, entry.entry_date)
        supplement = await session.get(DailySupplement, entry.id)
        if not supplement:
            try:
                notes, model = await generate_notes(
                    TRANSLATE_DAILY_SYSTEM,
                    {"theme": theme_name(entry.theme_label, "sv"), "notes": english},
                    DailyNotes,
                )
            except Exception as exc:
                logger.warning("Swedish notes unavailable for %s (%s)", entry.entry_date, type(exc).__name__)
            else:
                supplement = DailySupplement(
                    daily_entry_id=entry.id, notes_sv=notes.model_dump(), generation_model=model,
                    generation_prompt_version=settings.prompt_version,
                )
                session.add(supplement)
                await session.commit()
    if language == "sv" and supplement:
        return {
            "language": "sv",
            **DailyNotes.model_validate(supplement.notes_sv).public_fields(),
            "generation_model": supplement.generation_model,
            "generation_prompt_version": supplement.generation_prompt_version,
        }
    # Keep older English entries readable even if Swedish backfill is temporarily unavailable.
    return {
        "language": "en",
        **{key.removesuffix("_text") + "_ai_assisted": val for key, val in english.items()},
        "practical_step_ai_assisted": supplement.practical_step_en if supplement else None,
        "generation_model": entry.generation_model,
        "generation_prompt_version": entry.generation_prompt_version,
    }


async def ensure_today_daily_if_missing() -> None:
    today = editorial_today()
    async with AsyncSessionLocal() as session:
        if await get_daily(session, entry_date=today):
            return
        try:
            await generate_daily_for_date(session, today)
        except Exception as exc:
            logger.warning("Could not generate daily for %s (%s)", today, type(exc).__name__)
