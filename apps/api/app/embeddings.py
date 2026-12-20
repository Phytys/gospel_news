"""Validate OpenRouter vectors before associating them with any source or query."""

from __future__ import annotations

import math
from array import array

import httpx

from .settings import settings

# pgvector's vector type stores at most 16,000 single-precision components.
MAX_DIMENSIONS = 16_000
MAX_BATCH_SIZE = 128


def embedding_model_matches(requested: str, reported: object) -> bool:
    """Only this OpenRouter ID may also be returned as its native OpenAI name."""
    return isinstance(reported, str) and bool(reported.strip()) and (
        reported == requested
        or (requested == "openai/text-embedding-3-large" and reported == "text-embedding-3-large")
    )


def _check_dimensions(dimensions: int) -> None:
    if type(dimensions) is not int or not 1 <= dimensions <= MAX_DIMENSIONS:
        raise ValueError("Invalid embedding dimensions")


def validate_vector(vector: object, dimensions: int) -> list[float]:
    """Return original magnitudes as Python floats, checking pgvector compatibility."""
    _check_dimensions(dimensions)
    if not isinstance(vector, list) or len(vector) != dimensions:
        raise ValueError("Unexpected embedding shape")
    # JSON booleans are ints in Python. Never coerce them or numeric strings.
    if any(type(x) not in (int, float) for x in vector):
        raise ValueError("Invalid embedding component")
    try:
        values = [float(x) for x in vector]
        stored = array("f", values)
    except OverflowError:
        raise ValueError("Embedding component out of range") from None
    if not all(map(math.isfinite, stored)) or not any(stored):
        raise ValueError("Expected a finite, nonzero embedding")
    return values


async def embed_text(text: str) -> list[float]:
    return (await embed_texts([text]))[0]


def embedding_request(texts: list[str], model: str, dimensions: int) -> dict:
    if not isinstance(texts, list) or not 1 <= len(texts) <= MAX_BATCH_SIZE:
        raise ValueError("Invalid embedding batch size")
    if any(not isinstance(text, str) or not text.strip() for text in texts):
        raise ValueError("Expected nonempty embedding input")
    _check_dimensions(dimensions)
    body = {"model": model, "input": texts, "dimensions": dimensions}
    if sum(len(item.encode()) for item in texts) > 16000:
        raise ValueError("Embedding request exceeds reserved allowance")
    body["provider"] = {"allow_fallbacks": False, "max_price": {"prompt": 1, "request": 0}}
    return body


async def embed_texts(texts: list[str]) -> list[list[float]]:
    model = settings.openrouter_embed_model
    dimensions = settings.openrouter_embed_dimensions
    body = embedding_request(texts, model, dimensions)
    if settings.maintenance or not settings.provider_enabled or not settings.openrouter_api_key:
        raise RuntimeError("Embedding provider unavailable")
    url = f"{settings.openrouter_base_url.rstrip('/')}/embeddings"
    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
    }
    if settings.openrouter_site_url:
        headers["HTTP-Referer"] = settings.openrouter_site_url
    if settings.openrouter_app_title:
        headers["X-Title"] = settings.openrouter_app_title
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=False, trust_env=False) as client:
        response = await client.post(url, headers=headers, json=body)
        response.raise_for_status()
        payload = response.json()
    return parse_embeddings(payload, body)


def parse_embeddings(payload: dict, request: dict) -> list[list[float]]:
    model, texts, dimensions = request["model"], request["input"], request["dimensions"]

    if not isinstance(payload, dict) or "error" in payload:
        raise ValueError("Unexpected embedding response")
    if not embedding_model_matches(model, payload.get("model")):
        raise ValueError("Unconfirmed embedding model")
    items = payload.get("data")
    if not isinstance(items, list) or len(items) != len(texts):
        raise ValueError("Embedding count mismatch")
    indexed: dict[int, list[float]] = {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Malformed embedding item")
        index = item.get("index")
        if type(index) is not int or not 0 <= index < len(texts) or index in indexed:
            raise ValueError("Invalid or duplicate embedding index")
        indexed[index] = validate_vector(item.get("embedding"), dimensions)
    return [indexed[i] for i in range(len(texts))]
