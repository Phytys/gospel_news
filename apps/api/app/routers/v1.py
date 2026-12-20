from __future__ import annotations

import logging
import uuid
from datetime import date, timedelta
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..models import DailyEntry, UserSessionAsk
from ..services.ask_service import run_ask
from ..services.daily_service import (
    daily_notes,
    editorial_today,
    generate_daily_for_date,
    get_daily,
    list_published_daily_summaries,
)
from ..services.map_service import get_node, list_map_points, map_query_point
from ..settings import settings
from ..rate_limit import ask_limiter
from ..prompts_contracts import Language
from ..readings import reading, theme_name

logger = logging.getLogger(__name__)

router = APIRouter()


class AskIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=settings.ask_max_input_chars)
    language: Language = "en"
    timezone: str = "UTC"
    save_prompt: bool = False


@router.post("/ask")
async def api_ask(payload: AskIn, request: Request, session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    client_ip = request.client.host if request.client else "unknown"
    allowed, wait = ask_limiter.check(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Too many requests. Please wait {wait}s.",
            headers={"Retry-After": str(wait)},
        )
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="A question or thought is required")
    try:
        return await run_ask(
            session, text=payload.text.strip(), save_prompt=payload.save_prompt, language=payload.language
        )
    except Exception as exc:
        # Never echo validation failures, model responses or provider details to the browser.
        logger.warning("Ask failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Reflection unavailable") from exc


@router.get("/daily/archive")
async def api_daily_archive(
    language: Language = "en", session: AsyncSession = Depends(get_session)
) -> Dict[str, Any]:
    return {"entries": await list_published_daily_summaries(session, language)}


async def _daily_payload(session: AsyncSession, entry: DailyEntry, language: Language = "en") -> Dict[str, Any]:
    from ..models import SourceText

    canonical = await session.get(SourceText, entry.canonical_source_text_id)
    thomas = await session.get(SourceText, entry.thomas_source_text_id)
    if not canonical or canonical.tradition != "canonical" or not thomas or thomas.tradition != "thomas":
        raise HTTPException(status_code=500, detail="Reading unavailable")
    return {
        "entry_date": entry.entry_date.isoformat(),
        "theme_label": theme_name(entry.theme_label, language),
        "canonical": reading(canonical, language),
        "thomas": reading(thomas, language),
        **await daily_notes(session, entry, language),
    }


@router.get("/daily")
async def api_daily(
    language: Language = "en",
    d: Optional[str] = None,
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    digest_date = editorial_today()
    if d:
        try:
            digest_date = date.fromisoformat(d)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid date YYYY-MM-DD")
    entry = await get_daily(session, entry_date=digest_date)
    if not entry:
        # Close the "midnight gap": create today or "tomorrow" (editorial) on first read so the new day appears
        # as soon as someone opens Daily, without waiting only on the worker cron.
        et = editorial_today()
        if digest_date == et or digest_date == et + timedelta(days=1):
            try:
                await generate_daily_for_date(session, digest_date)
                logger.info("api_daily: generated missing daily for %s on demand", digest_date)
            except Exception as e:
                await session.rollback()
                logger.warning("Daily unavailable for %s (%s)", digest_date, type(e).__name__)
            entry = await get_daily(session, entry_date=digest_date)
    if not entry:
        raise HTTPException(status_code=404, detail="No daily entry for this date")
    return await _daily_payload(session, entry, language)


@router.get("/map")
async def api_map(
    tradition: Optional[str] = Query(None, description="canonical | thomas | all"),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    t = None if not tradition or tradition == "all" else tradition
    points = await list_map_points(session, tradition=t)
    return {"projection": "umap_v1", "points": points}


@router.get("/map/node/{node_id}")
async def api_map_node(
    node_id: str, language: Language = "en", session: AsyncSession = Depends(get_session)
) -> Dict[str, Any]:
    try:
        uid = uuid.UUID(node_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid id")
    node = await get_node(session, uid, language)
    if not node:
        raise HTTPException(status_code=404, detail="Not found")
    return node


class MapQueryIn(BaseModel):
    text: str = Field(..., max_length=2000)


@router.post("/map/query")
async def api_map_query(payload: MapQueryIn, session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    return await map_query_point(session, payload.text.strip())


@router.post("/save/session/{session_id}")
async def api_save_session(session_id: str, session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    try:
        uid = uuid.UUID(session_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid session id")
    res = await session.execute(select(UserSessionAsk).where(UserSessionAsk.id == uid))
    row = res.scalars().first()
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")
    row.is_saved = True
    await session.commit()
    return {"ok": True, "session_id": session_id}


def _admin(token: Optional[str]) -> None:
    if not token or token != settings.admin_token:
        raise HTTPException(status_code=401, detail="Unauthorized")


@router.post("/admin/ingest-texts")
async def admin_ingest(
    x_admin_token: Optional[str] = Header(None, alias="X-Admin-Token"),
) -> Dict[str, Any]:
    _admin(x_admin_token)
    from ..ingest_pipeline import run_ingest

    n = await run_ingest()
    return {"ok": True, "source_texts": n}


@router.post("/admin/generate-daily")
async def admin_gen_daily(
    d: Optional[str] = None,
    replace: bool = Query(False, description="If true, delete existing daily for this date and regenerate"),
    x_admin_token: Optional[str] = Header(None, alias="X-Admin-Token"),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    _admin(x_admin_token)
    target = editorial_today()
    if d:
        try:
            target = date.fromisoformat(d)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid date")
    try:
        entry = await generate_daily_for_date(session, target, replace=replace)
        return {"ok": True, "entry_date": entry.entry_date.isoformat(), "id": str(entry.id), "replaced": replace}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.post("/admin/rebuild-map")
async def admin_rebuild_map(x_admin_token: Optional[str] = Header(None, alias="X-Admin-Token")) -> Dict[str, Any]:
    _admin(x_admin_token)
    from ..services.umap_rebuild import run_rebuild_umap

    try:
        n = await run_rebuild_umap()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    return {"ok": True, "map_points": n}
