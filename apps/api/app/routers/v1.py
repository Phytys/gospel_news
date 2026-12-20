from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..models import DailyEntry
from ..services.ask_service import run_ask
from ..services.daily_service import (
    daily_notes,
    editorial_today,
    get_daily,
    list_published_daily_summaries,
)
from ..services.map_service import get_node, list_map_points, map_query_point
from ..settings import settings
from ..rate_limit import client_address, provider_slot
from ..prompts_contracts import Language
from ..readings import reading, theme_name

router = APIRouter()


class AskIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=settings.ask_max_input_chars)
    language: Language = "en"
    model_config = ConfigDict(extra="forbid")


@router.post("/ask")
async def api_ask(payload: AskIn, request: Request, session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="A question or thought is required")
    async with provider_slot(session, "ask", client=client_address(request)) as claim:
        result = await run_ask(session, text=payload.text.strip(), language=payload.language)
        await claim.check(session)
        return result


@router.get("/daily/archive")
async def api_daily_archive(
    language: Language = "en", session: AsyncSession = Depends(get_session)
) -> Dict[str, Any]:
    return {"entries": await list_published_daily_summaries(session, language)}


async def _daily_payload(session: AsyncSession, entry: DailyEntry, language: Language = "en") -> Dict[str, Any]:
    from ..models import SourceText

    canonical = await session.get(SourceText, entry.canonical_source_text_id)
    thomas = await session.get(SourceText, entry.thomas_source_text_id)
    if (not canonical or not canonical.is_active or canonical.tradition != "canonical"
            or not thomas or not thomas.is_active or thomas.tradition != "thomas"):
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
    model_config = ConfigDict(extra="forbid")
    text: str = Field(..., max_length=2000)


@router.post("/map/query")
async def api_map_query(payload: MapQueryIn, request: Request,
                        session: AsyncSession = Depends(get_session)) -> Dict[str, Any]:
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="Text required")
    async with provider_slot(session, "map", client=client_address(request)) as claim:
        result = await map_query_point(session, payload.text.strip())
        await claim.check(session)
        return result
