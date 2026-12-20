"""One PostgreSQL admission ledger for all API and scheduled provider work."""
from __future__ import annotations

import asyncio
import hmac
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date, timedelta
from ipaddress import ip_address
from uuid import UUID

from sqlalchemy import delete, func, select, text, update

from .db import ready_revision
from .models import ProviderAttempt as Attempt
from .settings import settings

# Pessimistic reservations per job, including failures. See request size and
# routing price caps in embeddings.py and openrouter_client.py.
COST = {"map": (1, 2), "ask": (2, 60), "daily": (2, 60)}
LEASE = timedelta(seconds=90)


class ProviderUnavailable(RuntimeError):
    pass


class RateLimited(ProviderUnavailable):
    pass


def client_address(request):
    """Only a configured final proxy may supply a single rewritten address."""
    if request.client is None:
        raise ProviderUnavailable
    try:
        peer = ip_address(request.client.host)
        if peer in settings.proxies:
            values = request.headers.getlist("x-forwarded-for")
            if len(values) != 1:
                raise ProviderUnavailable
            return str(ip_address(values[0].strip()))
        if settings.app_env == "production":
            raise ProviderUnavailable
        return str(peer)
    except ValueError:
        raise ProviderUnavailable from None


@dataclass(frozen=True)
class Claim:
    id: UUID
    revision: str

    async def check(self, session):
        if not settings.provider_enabled or self.revision != await ready_revision(session, lock=True):
            raise ProviderUnavailable
        active = await session.scalar(select(Attempt.id).where(
            Attempt.id == self.id, Attempt.finished.is_(None), Attempt.started > func.now() - LEASE,
        ))
        if not active:
            raise ProviderUnavailable


async def reserve(session, kind, client, day):
    if (not settings.provider_enabled or settings.maintenance or not settings.openrouter_api_key
            or (kind == "daily" and (not settings.daily_enabled or day is None))
            or (kind != "daily" and (not client or len(settings.client_hash_key) < 32))):
        raise ProviderUnavailable
    calls, cents = COST[kind]
    # Serialize only the short quota decision, not retrieval or remote I/O.
    await session.execute(text("SELECT pg_advisory_xact_lock(75610, 2)"))
    revision = await ready_revision(session)
    now = await session.scalar(select(func.clock_timestamp()))
    minute = now - timedelta(minutes=1)
    # A rolling 24-hour window bounds bursts at UTC midnight as well.
    cutoff = now - timedelta(days=1)
    await session.execute(delete(Attempt).where(Attempt.started < cutoff))
    bucket = hmac.digest(settings.client_hash_key.encode(), client.encode(), "sha256").hex() if client else None
    active = Attempt.finished.is_(None) & (Attempt.started > now - LEASE)
    recent = Attempt.started > minute
    spent, used, inflight, burst, personal, busy, failures = (await session.execute(select(
        func.coalesce(func.sum(Attempt.cents), 0), func.coalesce(func.sum(Attempt.calls), 0),
        func.count().filter(active), func.count().filter(recent),
        func.count().filter(recent, Attempt.client == bucket),
        func.count().filter(active, Attempt.daily_date == day),
        func.count().filter(Attempt.finished > minute, Attempt.success.is_(False)),
    ).where(Attempt.started >= cutoff))).one()
    if (spent + cents > settings.provider_daily_cents or used + calls > settings.provider_daily_calls
            or inflight >= 2 or burst >= 20 or (bucket and personal >= 6)
            or (day and busy) or failures >= 2):
        raise RateLimited
    row = Attempt(started=now, cents=cents, calls=calls, client=bucket, daily_date=day)
    session.add(row)
    await session.flush()
    claim = Claim(row.id, revision)
    await session.commit()
    return claim


@asynccontextmanager
async def provider_slot(session, kind: str, *, client: str | None = None, day: date | None = None):
    try:
        claim = await reserve(session, kind, client, day)
    except BaseException:
        await session.rollback()
        raise
    success = False
    try:
        async with asyncio.timeout(70):
            yield claim
        success = True
    finally:
        # Never publish a partial Daily in the lease cleanup transaction.
        await session.rollback()
        async with session.begin():
            await session.execute(update(Attempt).where(Attempt.id == claim.id).values(
                finished=func.clock_timestamp(), success=success))
