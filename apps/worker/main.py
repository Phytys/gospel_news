"""Generate one reading at the scheduled UTC time, without startup jobs or schema changes."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app import db
from app.services.daily_service import editorial_today, generate_daily_for_date, generation_enabled
from app.settings import settings

logger = logging.getLogger(__name__)


async def run_daily() -> None:
    if not generation_enabled():
        return
    try:
        await db.validate_runtime("gospel_worker")
        async with db.AsyncSessionLocal() as session:
            await generate_daily_for_date(session, editorial_today())
    except Exception as exc:
        # Avoid disclosing SQL parameters, provider payloads or credentials.
        logger.warning("Daily job unavailable (%s)", type(exc).__name__)


async def heartbeat() -> None:
    """Event-loop liveness only. Database readiness is checked before work."""
    marker = Path("/tmp/worker-ready")
    while True:
        marker.touch(mode=0o600)
        await asyncio.sleep(30)


async def main() -> None:
    if not generation_enabled():
        logger.info("Daily scheduling disabled")
        # Remain idle under the restart policy without starting a scheduler.
        await heartbeat()
        return

    await db.validate_runtime("gospel_worker")
    hour, minute = map(int, settings.digest_time_utc.split(":"))
    utc = ZoneInfo("UTC")
    scheduler = AsyncIOScheduler(timezone=utc)
    scheduler.add_job(
        run_daily,
        CronTrigger(hour=hour, minute=minute, timezone=utc),
        id="daily",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    try:
        await heartbeat()
    finally:
        scheduler.shutdown(wait=False)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        logger.error("Worker startup failed (%s)", type(exc).__name__)
        raise SystemExit(1) from None
