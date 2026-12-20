"""Read-only Daily views and an explicitly enabled, worker-only publisher."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..embeddings import embed_text
from ..models import DailyEntry, DailyHistoryAntiRepeat, DailySupplement, SourceText
from ..openrouter_client import generate_notes
from ..prompts_contracts import DailyLLMOutput, DailyNotes, Language
from ..prompts_messages import DAILY_SYSTEM
from ..rate_limit import provider_slot
from ..readings import candidates, theme_name
from ..retrieval import search_by_embedding
from ..settings import settings

logger = logging.getLogger(__name__)


def editorial_today() -> date:
    tz_name = (settings.daily_timezone_default or "UTC").strip() or "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except (ValueError, KeyError):
        logger.warning("Invalid editorial timezone, using UTC")
        tz = ZoneInfo("UTC")
    return datetime.now(tz).date()


def _theme_for_date(d: date) -> str:
    config = Path(__file__).resolve().parents[2] / "config" / "daily_themes.json"
    themes = json.loads(config.read_text(encoding="utf-8"))["themes"]
    return themes[(d.timetuple().tm_yday - 1) % len(themes)]


def _published(*columns):
    # A withheld source also withholds the reading and its archive listing.
    active = select(SourceText.id).where(SourceText.is_active.is_(True))
    return select(*columns).where(
        DailyEntry.is_published.is_(True),
        DailyEntry.canonical_source_text_id.in_(active.where(SourceText.tradition == "canonical")),
        DailyEntry.thomas_source_text_id.in_(active.where(SourceText.tradition == "thomas")),
    )


async def get_daily(session: AsyncSession, *, entry_date: date | None = None) -> DailyEntry | None:
    return await session.scalar(
        _published(DailyEntry).where(DailyEntry.entry_date == (entry_date or editorial_today()))
    )


async def list_published_daily_summaries(session: AsyncSession, language: Language = "en") -> list[dict]:
    res = await session.execute(
        _published(DailyEntry.entry_date, DailyEntry.theme_label).order_by(DailyEntry.entry_date.desc())
    )
    return [{"entry_date": d.isoformat(), "theme_label": theme_name(t, language)} for d, t in res.all()]


async def daily_notes(session: AsyncSession, entry: DailyEntry, language: Language) -> dict:
    """Never start generation, backfill, or acquire a job lease on a reader request."""
    supplement = await session.get(DailySupplement, entry.id)
    if language == "sv" and supplement:
        try:
            notes = DailyNotes.model_validate(supplement.notes_sv)
        except ValidationError:
            logger.warning("Invalid Swedish edition, using English")
        else:
            return {
                "language": "sv",
                **notes.public_fields(),
                "generation_model": supplement.generation_model,
                "generation_prompt_version": supplement.generation_prompt_version,
            }
    return {
        "language": "en",
        **{
            name.removesuffix("_text") + "_ai_assisted": getattr(entry, name)
            for name in DailyNotes.model_fields if name != "practical_step_text"
        },
        "practical_step_ai_assisted": supplement.practical_step_en if supplement else None,
        "generation_model": entry.generation_model,
        "generation_prompt_version": entry.generation_prompt_version,
    }


def generation_enabled() -> bool:
    return settings.daily_enabled and settings.provider_enabled and not settings.maintenance


async def generate_daily_for_date(session: AsyncSession, target_date: date) -> DailyEntry | None:
    """Publish both editions together. Never overwrite an existing or withheld date."""
    if not generation_enabled():
        return None

    existing = select(DailyEntry.id).where(DailyEntry.entry_date == target_date)
    async with session.begin():
        if await session.scalar(select(func.current_user())) != "gospel_worker":
            raise PermissionError("Daily publication requires the worker role")
        if await session.scalar(existing) is not None:
            return None

    async with provider_slot(session, "daily", day=target_date) as claim:
        # Another worker may have finished between the first check and lease acquisition.
        already_written = await session.scalar(existing)
        await session.commit()
        if already_written is not None:
            return None

        theme = _theme_for_date(target_date)
        search = dict(
            query_embedding=await embed_text(theme),
            embedding_model=settings.openrouter_embed_model,
            embedding_dim=settings.openrouter_embed_dimensions,
            embedding_version=settings.embedding_version,
        )
        canonical = await search_by_embedding(
            session, tradition="canonical", chunk_types=("passage",), top_k=16, **search
        )
        thomas = await search_by_embedding(
            session, tradition="thomas", chunk_types=("saying",), top_k=12, **search
        )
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
        await session.commit()
        out, model = await generate_notes(DAILY_SYSTEM, payload, DailyLLMOutput)
        out.check_sources({str(r.id) for r in canonical}, {str(r.id) for r in thomas})
        cid = uuid.UUID(out.selected_canonical_id)
        tid = uuid.UUID(out.selected_thomas_id)

        async with session.begin():
            if not generation_enabled():
                raise RuntimeError("Publication disabled during generation")
            await claim.check(session)
            # Select columns to bypass stale ORM objects retained across the provider call.
            actual = await session.execute(
                select(SourceText.id, SourceText.tradition, SourceText.ref_label, SourceText.text, SourceText.updated_at)
                .where(SourceText.id.in_([cid, tid]), SourceText.is_active.is_(True))
            )
            expected = {
                (r.id, r.tradition, r.ref_label, r.text, r.updated_at)
                for r in canonical + thomas if r.id in (cid, tid)
            }
            if len(expected) != 2 or set(actual) != expected:
                raise RuntimeError("Daily sources changed during generation")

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
        return entry
