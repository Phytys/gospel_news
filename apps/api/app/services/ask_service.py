from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from ..embeddings import embed_text
from ..models import UserSessionAsk
from ..openrouter_client import generate_notes
from ..prompts_contracts import AskLLMOutput, Language
from ..prompts_messages import ASK_SYSTEM
from ..readings import candidates, reading
from ..retrieval import search_by_embedding
from ..settings import settings


async def run_ask(
    session: AsyncSession,
    *,
    text: str,
    save_prompt: bool,
    language: Language = "en",
) -> dict:
    if not text.strip() or len(text) > settings.ask_max_input_chars:
        raise ValueError("Invalid input length")

    q_emb = await embed_text(text)
    search = dict(
        query_embedding=q_emb,
        embedding_model=settings.openrouter_embed_model,
        embedding_dim=settings.openrouter_embed_dimensions,
        embedding_version=settings.embedding_version,
    )
    canonical = await search_by_embedding(
        session, tradition="canonical", chunk_types=("passage",), top_k=settings.ask_canonical_candidates, **search
    )
    if len(canonical) < 2:
        canonical = await search_by_embedding(
            session, tradition="canonical", top_k=settings.ask_canonical_candidates, **search
        )
    thomas = await search_by_embedding(
        session, tradition="thomas", chunk_types=("saying",), top_k=settings.ask_thomas_candidates, **search
    )
    if len(canonical) < 2 or not thomas:
        raise RuntimeError("Insufficient reading candidates")

    payload = {
        "reader": text,
        "language": language,
        "canonical": candidates(canonical),
        "thomas": candidates(thomas),
    }
    out, model = await generate_notes(ASK_SYSTEM, payload, AskLLMOutput)
    gospel_rows = {str(r.id): r for r in canonical}
    thomas_rows = {str(r.id): r for r in thomas}
    out.check_sources(set(gospel_rows), set(thomas_rows))

    notes = out.sv if language == "sv" else out.en
    relations = [r.model_dump() for r in out.relations]
    sess = UserSessionAsk(
        input_text=text if save_prompt else None,
        store_prompt_text=save_prompt,
        input_embedding_model=settings.openrouter_embed_model,
        input_embedding_dim=settings.openrouter_embed_dimensions,
        input_embedding=q_emb if save_prompt else None,
        selected_canonical_ids=out.selected_canonical_ids,
        selected_thomas_id=uuid.UUID(out.selected_thomas_id),
        theme_labels=notes.theme_labels,
        interpretation_text=notes.interpretation_text,
        plain_reading_text=notes.plain_reading_text,
        deeper_reading_text=notes.deeper_reading_text,
        why_matched_text=notes.why_matched_text,
        tension_text=notes.tension_text,
        reflection_questions=notes.reflection_questions,
        relations=relations,
        is_saved=False,
    )
    session.add(sess)
    await session.commit()

    def edition(lang: Language) -> dict:
        return {
            "language": lang,
            "canonical": [reading(gospel_rows[i], lang) for i in out.selected_canonical_ids],
            "thomas": reading(thomas_rows[out.selected_thomas_id], lang),
            **(out.sv if lang == "sv" else out.en).public_fields(),
            "generation_model": model,
            "generation_prompt_version": settings.prompt_version,
        }

    # Keep the existing top-level response for clients that only use English.
    return {
        "session_id": str(sess.id),
        **edition(language),
        "alternate": edition("sv" if language == "en" else "en"),
        "relations": relations,
        "confidence_notes": None,
    }
