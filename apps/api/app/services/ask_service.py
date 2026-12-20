from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ..embeddings import embed_text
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
    language: Language = "en",
) -> dict:
    if not text.strip() or len(text) > settings.ask_max_input_chars:
        raise ValueError("Invalid input length")

    # Close any admission transaction before provider I/O.
    await session.commit()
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
    await session.commit()
    out, model = await generate_notes(ASK_SYSTEM, payload, AskLLMOutput)
    gospel_rows = {str(r.id): r for r in canonical}
    thomas_rows = {str(r.id): r for r in thomas}
    out.check_sources(set(gospel_rows), set(thomas_rows))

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
        **edition(language),
        "alternate": edition("sv" if language == "en" else "en"),
        "relations": [relation.model_dump() for relation in out.relations],
        "confidence_notes": None,
    }
