"""Explicit, standalone acquisition of the two pinned source snapshots.

Never invoked by startup, the offline builder or the test harness. Run separately
only when permitted to contact both publishers. A changed release needs review.
"""
from __future__ import annotations

import argparse
import hashlib
from http.client import HTTPException
from pathlib import Path
import sys
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))

from app.ingest_pipeline import (  # noqa: E402
    THOMAS_SHA256, THOMAS_URL, WEB_SHA256, WEB_USFM_ZIP_URL, pinned_thomas_article,
)

MAX_BYTES = 8 * 1024 * 1024


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        fp.close()
        raise ValueError("Publisher redirect refused")


def external_folder(output: Path) -> Path:
    if not output.is_absolute() or output.name in ("", ".."):
        raise ValueError("Specify a new absolute directory outside the repository")
    folder = output.parent.resolve(strict=True) / output.name
    if not folder.parent.is_dir():
        raise ValueError("Parent directory must exist")
    if folder.exists() or folder.is_symlink():
        raise ValueError("Output directory must not already exist")
    for parent in folder.parents:
        git = parent / ".git"
        if parent == ROOT or parent.name == ".git" or git.is_file() or (git / "HEAD").exists():
            raise ValueError("Refusing to store snapshots in a Git checkout")
    return folder


def prepare(output: Path) -> None:
    folder = external_folder(output)
    opener = build_opener(NoRedirects())
    snapshots = {}
    for filename, url, expected in (
        ("web.zip", WEB_USFM_ZIP_URL, WEB_SHA256),
        ("mattison.html", THOMAS_URL, THOMAS_SHA256),
    ):
        request = Request(url, headers={"User-Agent": "GospelLens/1.0"})
        with opener.open(request, timeout=45) as response:
            if response.status != 200 or response.geturl() != url:
                raise ValueError(f"Unexpected publisher response for {filename}")
            data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError(f"{filename} exceeds the snapshot size limit")
        if hashlib.sha256(data).hexdigest() != expected:
            if filename != "mattison.html":
                raise ValueError(f"{filename} differs from the pinned SHA-256. Review the edition before use.")
            data = pinned_thomas_article(data)
        snapshots[filename] = data

    # No directory or file is created until both inputs pass. Never replace a target.
    if external_folder(output) != folder:
        raise ValueError("Output path changed during download")
    folder.mkdir(mode=0o700)
    for name, data in snapshots.items():
        with (folder / name).open("xb") as target:
            target.write(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", required=True, help="Contact both publishers")
    parser.add_argument("--output", type=Path, required=True, help="Absolute path of a new external directory")
    args = parser.parse_args(argv)
    try:
        prepare(args.output)
    except (OSError, ValueError, HTTPException, RuntimeError) as error:
        print(f"Snapshot preparation failed: {error}", file=sys.stderr)
        return 1
    print("Both snapshots match the pinned hashes. No database work performed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
