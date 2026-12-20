"""One-shot OpenRouter transport for the separately approved model evaluation.

No runtime settings, database, retries, redirects, provider fallback or custom URLs.
The operator must use an exclusive test key with a provider-side spending cap.
"""
from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
import getpass
import json
import os
import re
import sys
import time
import warnings

import httpx

from app.embeddings import embedding_model_matches

API = "https://openrouter.ai/api/v1"
# Specific canonical_slug values from OpenRouter's public model catalog.
CHAT_SNAPSHOTS = {
    "openai/gpt-5.6-terra": "openai/gpt-5.6-terra-20260709",
    "openai/gpt-5.6-sol": "openai/gpt-5.6-sol-20260709",
    "x-ai/grok-4.3": "x-ai/grok-4.3-20260430",
}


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


def verify_cap(info, reserved_cents, max_cents, *, full_run=False):
    """Check current headroom. A periodic key reset never adds calls to a full run."""
    require(isinstance(info, dict) and 0 < reserved_cents <= max_cents, "Invalid budget check")
    require(info.get("is_management_key") is False and info.get("is_provisioning_key") is False,
            "Use a dedicated inference key without management access")
    limit = amount(info.get("limit")) * 100
    available = amount(info.get("limit_remaining")) * 100
    require(0 < limit <= max_cents and available <= limit,
            f"Use a key with a credit limit at or below ${max_cents / 100:.2f}")
    require(reserved_cents <= available,
            f"Insufficient remaining credit for the planned requests (${reserved_cents / 100:.2f} needed)")
    reset = info.get("limit_reset", "missing")
    byok = info.get("include_byok_in_limit")
    if full_run:
        # The toggle controls which charges count towards the OpenRouter key.
        # It does not activate a BYOK route. Stop on any reported BYOK billing.
        require(reset in (None, "daily", "weekly", "monthly") and type(byok) is bool,
                "Unrecognized key accounting settings")
        if not byok:
            require(amount(info.get("byok_usage", 0)) == 0, "Use a dedicated key without BYOK usage")
    else:
        require(reset is None and byok is True, "Individual stages require a non-resetting key with BYOK counted")


def evaluation_key(prompt=False):
    """Read only a dedicated evaluation credential. Refuse visible input fallbacks."""
    require(not os.getenv("OPENROUTER_API_KEY"), "Remove the runtime provider key")
    key = os.getenv("GOSPEL_EVAL_KEY", "")
    if prompt:
        require(not key and sys.stdin.isatty() and sys.stderr.isatty(),
                "Use a private interactive terminal with GOSPEL_EVAL_KEY unset")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            key = getpass.getpass("Dedicated OpenRouter evaluation key (hidden): ")
    require(len(key) >= 20 and key.isascii() and key.isprintable() and " " not in key,
            "Dedicated evaluation key required")
    return key


class Run:
    def __init__(self, client, log, calls, per_call_cents):
        self.client = client
        self.log = log
        self.remaining = calls
        self.per_call_cents = per_call_cents
        self.cost = Decimal(0)
        self.by_model = {}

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
            require(isinstance(usage, dict) and "cost" in usage,
                    "Provider cost unavailable. Check usage before any further request")
            cost = amount(usage["cost"])
            self.cost += cost
            event["cost_usd"] = str(cost)
            require(usage.get("is_byok", False) is False, "Unexpected BYOK billing route")
            require(cost * 100 <= self.per_call_cents, "Reservation exceeded")
            for key in ("prompt_tokens", "total_tokens") + (() if embed else ("completion_tokens",)):
                require(type(usage[key]) is int and usage[key] >= 0, "Missing token count")
                event[key] = usage[key]
            reported = data.get("model")
            if not isinstance(reported, str) or not reported.strip():
                event["model_check"] = "missing" if "model" not in data else "invalid"
                raise EvaluationBlocked("Provider omitted a valid model name")
            expected = body["model"]
            if embed:
                matches = embedding_model_matches(expected, reported)
            else:
                matches = reported in (expected, CHAT_SNAPSHOTS.get(expected))
            # Never log arbitrary provider text, even on an HTTP 200 mismatch.
            if matches or re.fullmatch(
                r"(?:(?:openai|x-ai)/)?(?:text-embedding|gpt|grok)-[0-9][a-z0-9.-]{0,48}", reported
            ):
                event["reported_model"] = reported
            event["model_check"] = "confirmed" if matches else "mismatch"
            require(matches, "Unexpected model name. Check the private usage log")
            if not embed:
                require(data["choices"][0]["finish_reason"] == "stop", "Incomplete answer")
            event["status"] = "invalid_response"
            result = validate(data)
            event["status"] = "validated"
            return result
        finally:
            event["elapsed_ms"] = round((time.monotonic() - started) * 1000)
            if event["status"] == "validated":
                totals = self.by_model.setdefault(body["model"], {
                    "calls": 0, "prompt_tokens": 0, "completion_tokens": 0,
                    "total_tokens": 0, "elapsed_ms": 0, "cost_usd": "0",
                })
                totals["calls"] += 1
                totals["cost_usd"] = str(Decimal(totals["cost_usd"]) + cost)
                for field in ("prompt_tokens", "completion_tokens", "total_tokens", "elapsed_ms"):
                    totals[field] += event.get(field, 0)
            self.log.write(json.dumps(event) + "\n")
            self.log.flush()


@contextmanager
def paid_run(directory, calls, per_call_cents, *, authorized, max_cents, key=None, pending_cents=0,
             full_run=False):
    require(type(pending_cents) is int and pending_cents >= 0, "Invalid future reservations")
    reserve = calls * per_call_cents + pending_cents
    require(authorized is True and type(max_cents) is int and 0 < reserve <= max_cents,
            "Separate approval and a sufficient explicit budget are required")
    if key is None:
        key = evaluation_key()
    with httpx.Client(headers={"Authorization": f"Bearer {key}"}, follow_redirects=False,
                      timeout=10, trust_env=False) as client:
        response = client.get(API + "/key")
        response.raise_for_status()
        verify_cap(response.json()["data"], reserve, max_cents, full_run=full_run)
        with (directory / "usage.jsonl").open("x", encoding="utf-8") as log:
            run = Run(client, log, calls, per_call_cents)
            yield run
            require(run.remaining == 0, "Incomplete requests")
