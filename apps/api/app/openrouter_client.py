from __future__ import annotations

import json
from typing import TypeVar

import httpx
from pydantic import BaseModel

from .prompts_contracts import AskLLMOutput, DailyLLMOutput
from .settings import settings

Output = TypeVar("Output", bound=BaseModel)


def response_schema(contract: type[Output], payload: dict) -> dict:
    """Constrain UUID generation to the individual retrieval pools, including relation IDs."""
    schema = contract.model_json_schema()
    if contract in (AskLLMOutput, DailyLLMOutput):
        canon = [c["id"] for c in payload["canonical"]]
        thomas = [t["id"] for t in payload["thomas"]]
        props = schema["properties"]
        props["selected_thomas_id"]["enum"] = thomas
        if contract is AskLLMOutput:
            props["selected_canonical_ids"]["items"]["enum"] = canon
            schema["$defs"]["AskRelationItem"]["properties"]["id"]["enum"] = canon + thomas
        else:
            props["selected_canonical_id"]["enum"] = canon
    return schema


def notes_request(system: str, payload: dict, contract: type[Output], model: str) -> dict:
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": contract.__name__, "strict": True, "schema": response_schema(contract, payload)},
        },
        "provider": {"require_parameters": True, "allow_fallbacks": False,
                     "max_price": {"prompt": 5, "completion": 30, "request": 0}},
        "max_tokens": 4000,
    }
    # Leave room for both language editions within the completion budget.
    if model in {"openai/gpt-5.6-terra", "openai/gpt-5.6-sol", "openai/gpt-5.4", "openai/gpt-5.4-mini"}:
        body["reasoning"] = {"effort": "low"}
    # Reserve for at most 64k input bytes and 4k output tokens before admitting a job.
    if len(json.dumps(body).encode()) > 64_000:
        raise ValueError("Request exceeds reserved allowance")
    return body


async def generate_notes(system: str, payload: dict, contract: type[Output]) -> tuple[Output, str]:
    """The provider constrains the response shape. We still verify the selected IDs locally."""
    if not settings.provider_enabled or settings.maintenance or not settings.openrouter_api_key:
        raise RuntimeError("Generation disabled")
    headers = {"Authorization": f"Bearer {settings.openrouter_api_key}"}
    if settings.openrouter_site_url:
        headers["HTTP-Referer"] = settings.openrouter_site_url
    if settings.openrouter_app_title:
        headers["X-Title"] = settings.openrouter_app_title
    model = settings.openrouter_chat_model
    if contract is DailyLLMOutput:
        # Only new shared readings use the override. Archive translations use the chat model.
        model = (settings.openrouter_daily_model or "").strip() or model
    body = notes_request(system, payload, contract, model)
    url = f"{settings.openrouter_base_url.rstrip('/')}/chat/completions"
    async with httpx.AsyncClient(timeout=35.0, follow_redirects=False, trust_env=False) as client:
        response = await client.post(url, headers=headers, json=body)
        response.raise_for_status()
        data = response.json()
    return parse_notes(data, contract), data.get("model") or model


def parse_notes(data: dict, contract: type[Output]) -> Output:
    choice = data["choices"][0]
    if choice.get("finish_reason") == "length" or not choice["message"].get("content"):
        raise ValueError("Incomplete reflection")
    return contract.model_validate_json(choice["message"]["content"])
