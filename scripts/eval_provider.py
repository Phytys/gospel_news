"""One-shot OpenRouter transport for the separately approved model evaluation.

No runtime settings, database, retries, redirects, provider fallback or custom URLs.
The operator must use an exclusive test key with a provider-side spending cap.
"""
from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
import json
import os
import time

import httpx

API = "https://openrouter.ai/api/v1"


class EvaluationBlocked(ValueError):
    """Only for static, non-sensitive operator diagnostics."""


def require(condition, reason):
    if not condition:
        raise EvaluationBlocked(reason)


def amount(value):
    require(type(value) in (float, int), "Expected numeric provider accounting")
    number = Decimal(str(value))
    require(number.is_finite() and number >= 0, "Invalid amount")
    return number


def verify_cap(info, reserved_cents, max_cents):
    """Reject missing, renewed, oversized and bypassable provider budgets."""
    limit = amount(info["limit"]) * 100
    available = amount(info["limit_remaining"]) * 100
    require(0 < reserved_cents <= available <= limit <= max_cents
            and info["limit_reset"] is None and info["include_byok_in_limit"] is True,
            "An exclusive, non-resetting key within the approved cap is required")


class Run:
    def __init__(self, client, log, calls, per_call_cents):
        self.client = client
        self.log = log
        self.remaining = calls
        self.per_call_cents = per_call_cents
        self.cost = Decimal(0)

    def send(self, body, validate):
        """Reserve a call first. An ambiguous response ends the run without retry."""
        embed = "input" in body
        require(self.remaining > 0 and self.per_call_cents == (2 if embed else 60), "Call outside plan")
        self.remaining -= 1
        event = {"model": body["model"], "reserved_cents": self.per_call_cents, "status": "incomplete"}
        started = time.monotonic()
        try:
            path = "/embeddings" if embed else "/chat/completions"
            response = self.client.post(API + path, json=body, timeout=20 if embed else 35)
            event["http"] = response.status_code
            response.raise_for_status()
            data = response.json()
            require(isinstance(data, dict) and "error" not in data, "Provider rejected request")
            usage = data["usage"]
            cost = amount(usage["cost"])
            self.cost += cost
            event["cost_usd"] = str(cost)
            require(cost * 100 <= self.per_call_cents, "Reservation exceeded")
            for key in ("prompt_tokens", "total_tokens") + (() if embed else ("completion_tokens",)):
                require(type(usage[key]) is int and usage[key] >= 0, "Missing token count")
                event[key] = usage[key]
            require(data.get("model") == body["model"], "Unconfirmed model")
            if not embed:
                require(data["choices"][0]["finish_reason"] == "stop", "Incomplete answer")
            event["status"] = "invalid_response"
            result = validate(data)
            event["status"] = "validated"
            return result
        finally:
            event["elapsed_ms"] = round((time.monotonic() - started) * 1000)
            self.log.write(json.dumps(event) + "\n")
            self.log.flush()


@contextmanager
def paid_run(directory, calls, per_call_cents, *, authorized, max_cents):
    reserve = calls * per_call_cents
    require(authorized is True and type(max_cents) is int and 0 < reserve <= max_cents,
            "Separate approval and a sufficient explicit budget are required")
    require(not os.getenv("OPENROUTER_API_KEY"), "Remove the runtime provider key")
    key = os.getenv("GOSPEL_EVAL_KEY", "")
    require(len(key) >= 20 and key.isascii() and key.isprintable() and " " not in key,
            "Dedicated evaluation key required")
    with httpx.Client(headers={"Authorization": f"Bearer {key}"}, follow_redirects=False,
                      timeout=10, trust_env=False) as client:
        response = client.get(API + "/key")
        response.raise_for_status()
        verify_cap(response.json()["data"], reserve, max_cents)
        with (directory / "usage.jsonl").open("x", encoding="utf-8") as log:
            run = Run(client, log, calls, per_call_cents)
            yield run
            require(run.remaining == 0, "Incomplete requests")
