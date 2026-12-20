"""Read-only comparison of the active Thomas corpus with the publisher's edition."""

import asyncio

from sqlalchemy import select

from .db import AsyncSessionLocal
from .ingest_pipeline import load_thomas_sayings
from .models import SourceText


async def main() -> None:
    expected = {meta["saying_number"]: body for _, _, body, meta, _ in load_thomas_sayings()}
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(SourceText.saying_number, SourceText.text)
            .where(SourceText.tradition == "thomas", SourceText.is_active.is_(True))
        )
        rows = result.all()
    missing = set(expected) - {n for n, _ in rows}
    changed = [n for n, body in rows if expected.get(n) != " ".join(body.split())]
    print(f"{len(rows)} active sayings, {len(expected)} in the published edition")
    print("Missing numbers:", sorted(missing))
    print("Different or unknown numbers:", changed)
    if missing or changed or len(rows) != len(expected):
        raise SystemExit("Check these sources before rebuilding. No data has been changed.")


if __name__ == "__main__":
    asyncio.run(main())
