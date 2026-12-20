"""Offline Thomas source audit. The fresh-corpus verifier checks persisted rows separately."""

import argparse
import sys
from pathlib import Path

from .ingest_pipeline import load_thomas_sayings, read_snapshot, verified_thomas_source

FIXTURE_SHA256 = "cfcf445a2e53c5370f0110bcdbe92053b683bdf0f6f9d606dd43e06521fcd6aa"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", type=Path, help="Local copy of the pinned publisher HTML")
    source.add_argument("--fixture", type=Path, help="Reconstructed layout for tests only")
    args = parser.parse_args(argv)
    try:
        if args.fixture:
            rows = verified_thomas_source(read_snapshot(args.fixture, FIXTURE_SHA256))
            kind = "test fixture only"
        else:
            rows = load_thomas_sayings(args.input)
            kind = "publisher snapshot"
    except (OSError, ValueError) as error:
        print(f"Thomas audit failed: {error}", file=sys.stderr)
        return 1
    print(f"Verified {len(rows)} Thomas sayings in the {kind}. No database inspected.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
