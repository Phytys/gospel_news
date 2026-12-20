"""Read and validate local Gospel Lens source snapshots. No database or provider access."""

from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from .text_sanitize import strip_stray_usfm_asterisks

if TYPE_CHECKING:
    from .models import SourceText

SourceRow = tuple[str, str, str, dict[str, Any], str]

WEB_USFM_ZIP_URL = "https://ebible.org/Scriptures/eng-web_usfm.zip"
THOMAS_URL = "https://www.luminescence-llc.net/gospels/thomas"
BOOK_MAP = {"MAT": "Matthew", "MRK": "Mark", "LUK": "Luke", "JHN": "John"}
SOURCE_WEB = "World English Bible"
SOURCE_THOMAS = "Mark M. Mattison (Gospel of Thomas, noncanonical source text)"


# Snapshot identities are fixed in the reviewed code, never supplied by a caller.
WEB_SHA256 = "dfae528874483d02110abf8e3e78a1a9ae395870ba529f461bbdd9bb74374414"
THOMAS_SHA256 = "e779861de9f3fdb64263616ed5b3de3c3dd16114f6cb2712e5ab1c58bb85afd7"
# Exact publisher HTML from the first saying through the colophon, excluding site furniture.
THOMAS_ARTICLE_SHA256 = "bb1fe2c45c8bb87a7f4235487bfdd3f6db93551a39fa02025c4bf86f8d7f2558"
# Independent parser output checks. WEB covers ordered labels, ranges, kinds and bodies.
WEB_ROWS_SHA256 = "c9aa342f56948066416b91d824f979260e3a25ab7f16cf4ab03c7653dbf6c489"
# SHA-256 of the 114 current_sha hex values in docs/Thomas-preflight.sql, joined by LF.
THOMAS_ROWS_SHA256 = "66a11c4d7d3eae502834c830f2dd25c84d476b6b270abc004810dd668101b7f8"


@dataclass
class Verse:
    chapter: int
    verse_raw: str
    text: str

    @property
    def verse_start(self) -> int:
        m = re.match(r"(\d+)", self.verse_raw)
        return int(m.group(1)) if m else 0

    @property
    def verse_end(self) -> int:
        m = re.match(r"(\d+)(?:-(\d+))?$", self.verse_raw)
        if not m:
            return self.verse_start
        return int(m.group(2)) if m.group(2) else int(m.group(1))


def _clean_usfm(s: str) -> str:
    s = s.replace("\n", " ")
    s = re.sub(r"\\f\s+.*?\\f\*", " ", s, flags=re.DOTALL)
    s = re.sub(r"\\x\s+.*?\\x\*", " ", s, flags=re.DOTALL)
    s = re.sub(r'\|\s*strong\s*=\s*["\'][^"\']*["\']', "", s)
    paired = ["add", "wj", "bd", "it", "em", "sc", "sig", "nd", "pn", "qt", "tl", "k", "qs"]
    for tag in paired:
        s = s.replace(f"\\{tag} ", " ").replace(f"\\{tag}*", " ")
    s = re.sub(r"\\[a-zA-Z0-9+]+\s*", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return strip_stray_usfm_asterisks(s)


def parse_usfm_book(usfm_text: str, book_code: str) -> List[Verse]:
    lines = usfm_text.splitlines()
    chapter: Optional[int] = None
    current_verse: Optional[str] = None
    buf: List[str] = []
    verses: List[Verse] = []

    def flush():
        nonlocal buf, current_verse, chapter
        if chapter is None or current_verse is None:
            buf = []
            return
        text = _clean_usfm(" ".join(buf))
        if text:
            verses.append(Verse(chapter=chapter, verse_raw=current_verse, text=text))
        buf = []

    verse_re = re.compile(r"(\\v\s+\d+(?:-\d+)?)")
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("\\c "):
            flush()
            try:
                chapter = int(line.split()[1])
            except Exception:
                chapter = None
            current_verse = None
            buf = []
            continue
        if "\\v " in line:
            parts = verse_re.split(line)
            i = 0
            while i < len(parts):
                seg = parts[i]
                if seg.startswith("\\v"):
                    flush()
                    toks = seg.split()
                    current_verse = toks[1] if len(toks) > 1 else None
                    buf = []
                    if i + 1 < len(parts):
                        buf.append(parts[i + 1])
                    i += 2
                else:
                    if current_verse is not None:
                        buf.append(seg)
                    i += 1
            continue
        if current_verse is not None:
            buf.append(line)
    flush()
    return verses


def chunk_passages(book: str, verses: List[Verse], chunk_size: int = 5) -> List[Tuple[str, str, Dict[str, Any]]]:
    by_ch: Dict[int, List[Verse]] = {}
    for v in verses:
        by_ch.setdefault(v.chapter, []).append(v)
    chunks: List[Tuple[str, str, Dict[str, Any]]] = []
    for ch in sorted(by_ch.keys()):
        vs = sorted(by_ch[ch], key=lambda x: x.verse_start)
        for i in range(0, len(vs), chunk_size):
            group = vs[i : i + chunk_size]
            if not group:
                continue
            start = group[0].verse_start
            end = group[-1].verse_end
            ref = f"{book} {ch}:{start}-{end}" if start != end else f"{book} {ch}:{start}"
            text = " ".join(v.text for v in group).strip()
            meta = {
                "chapter_start": ch,
                "verse_start": start,
                "chapter_end": ch,
                "verse_end": end,
            }
            chunks.append((ref, text, meta))
    return chunks


def read_snapshot(path: str | Path, expected_sha256: str, *alternatives: str) -> bytes:
    """Bound input size and check the same bytes we parse, before unzipping or decoding."""
    source = Path(path)
    if not source.is_file():
        raise ValueError("Expected a regular local source file")
    with source.open("rb") as stream:
        limit = 8 * 1024 * 1024
        data = stream.read(limit + 1)
    if len(data) > limit or hashlib.sha256(data).hexdigest() not in (expected_sha256, *alternatives):
        raise ValueError("Source snapshot does not match the reviewed SHA-256")
    return data


def load_web_gospels(path: str | Path) -> list[SourceRow]:
    data = read_snapshot(path, WEB_SHA256)
    rows: list[SourceRow] = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for code, book in BOOK_MAP.items():
            names = [name for name in archive.namelist() if re.fullmatch(rf"\d+-{code}eng-web\.usfm", name)]
            if len(names) != 1:
                raise ValueError(f"Expected exactly one WEB file for {book}")
            usfm = archive.read(names[0]).decode("utf-8-sig")
            if not usfm.startswith(f"\\id {code} "):
                raise ValueError(f"Unexpected WEB book identity for {book}")
            verses = parse_usfm_book(usfm, code)
            for verse in verses:
                meta = {
                    "chapter_start": verse.chapter,
                    "verse_start": verse.verse_start,
                    "chapter_end": verse.chapter,
                    "verse_end": verse.verse_end,
                    "book_code": code,
                }
                ref = f"{book} {verse.chapter}:{verse.verse_raw}"
                rows.append((book, ref, verse.text, meta, "verse"))
            for ref, text, meta in chunk_passages(book, verses):
                rows.append((book, ref, text, {**meta, "book_code": code}, "passage"))

    # Luke 17:36 is footnote-only in this edition. Never fill gaps with invented text.
    counts = {kind: sum(row[4] == kind for row in rows) for kind in ("verse", "passage")}
    if counts != {"verse": 3778, "passage": 792} or len({(r[1], r[4]) for r in rows}) != len(rows):
        raise ValueError("Incomplete or duplicate WEB coverage")
    manifest = json.dumps(rows, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    if hashlib.sha256(manifest.encode("utf-8")).hexdigest() != WEB_ROWS_SHA256:
        raise ValueError("Parsed WEB references or content differ from the pinned edition")
    return rows


def pinned_thomas_article(data: bytes) -> bytes:
    """Keep only the exact reviewed HTML. Never parse new site scripts or markup."""
    first = b"<strong>Saying 1:"
    last = b"The Gospel<br>According to Thomas</p>"
    if data.count(first) != 1 or data.count(last) != 1:
        raise ValueError("Missing or ambiguous Thomas article boundaries")
    start = data.rfind(b"<p ", 0, data.index(first))
    article = data[start:data.index(last) + len(last)]
    if start < 0 or hashlib.sha256(article).hexdigest() != THOMAS_ARTICLE_SHA256:
        raise ValueError("Thomas article differs from the reviewed SHA-256")
    return article


def load_thomas_sayings(path: str | Path) -> list[SourceRow]:
    data = read_snapshot(path, THOMAS_SHA256, THOMAS_ARTICLE_SHA256)
    return verified_thomas_source(pinned_thomas_article(data))


def load_sources(web_path: str | Path, thomas_path: str | Path) -> list[SourceRow]:
    """Accept only the two pinned publisher snapshots. Fixtures have no build path."""
    return load_web_gospels(web_path) + load_thomas_sayings(thomas_path)


def parse_thomas_sayings(html: str) -> list[SourceRow]:
    """Read from each numbered heading up to the next, excluding the colophon and notes."""
    from bs4 import BeautifulSoup  # Offline dependency, absent in runtime images.

    text = BeautifulSoup(html, "html.parser").get_text("\n").replace("\r", "")
    colophon = re.search(r"(?m)^The Gospel\s+According to Thomas\s*$", text)
    if not colophon:
        raise ValueError("Missing end marker for the Gospel of Thomas")
    text = text[:colophon.start()]
    headings = list(re.finditer(r"(?m)^Saying[ \t]+(\d+):[ \t]*([^\n]+)$", text))
    if [int(m[1]) for m in headings] != list(range(1, 115)):
        raise ValueError("Expected 114 consecutively numbered sayings of Thomas")

    rows = []
    for number, heading in enumerate(headings, start=1):
        end = headings[number].start() if number < len(headings) else len(text)
        body = " ".join(text[heading.end():end].split())
        if not body or not heading[2].strip():
            raise ValueError(f"Missing title or body of Thomas {number}")
        meta = {"saying_number": number, "title": heading[2].strip(), "source_url": THOMAS_URL}
        rows.append(("Thomas", f"Thomas {number}", body, meta, "saying"))
    return rows


def _check_thomas_fingerprints(entries: list[tuple[str, str]]) -> None:
    if len(entries) != 114:
        raise ValueError("Expected 114 Thomas records")
    hashes = []
    for title, body in entries:
        if not title or not body:
            raise ValueError("Missing Thomas title or body")
        normalized = " ".join(title.split()) + "\x1f" + " ".join(body.split())
        hashes.append(hashlib.sha256(normalized.encode("utf-8")).hexdigest())
    if hashlib.sha256("\n".join(hashes).encode("ascii")).hexdigest() != THOMAS_ROWS_SHA256:
        raise ValueError("Thomas titles or bodies differ from the reviewed edition")


def verified_thomas_source(data: bytes) -> list[SourceRow]:
    rows = parse_thomas_sayings(data.decode("utf-8"))
    for n, (book, ref, _, meta, kind) in enumerate(rows, 1):
        if (book, ref, meta["saying_number"], kind) != ("Thomas", f"Thomas {n}", n, "saying"):
            raise ValueError(f"Incorrect heading or label for Thomas {n}")
    _check_thomas_fingerprints([(meta["title"], body) for _, _, body, meta, _ in rows])
    return rows


def validate_thomas_rows(rows: list[SourceText]) -> None:
    """Audit the complete Thomas subset, including any inactive records, without SQL."""
    if len(rows) != 114 or {row.saying_number for row in rows} != set(range(1, 115)):
        raise ValueError("Expected every Thomas number from 1 to 114 exactly once")
    ordered = sorted(rows, key=lambda row: row.saying_number)
    for n, row in enumerate(ordered, 1):
        if (
            row.is_active is not True or row.tradition != "thomas"
            or row.book != "Thomas" or row.chunk_type != "saying"
            or row.ref_label != f"Thomas {n}" or row.sort_key != f"thomas/Thomas/Thomas {n}"
            or row.source_translation != SOURCE_THOMAS
        ):
            raise ValueError(f"Invalid Thomas metadata at {n}")
    _check_thomas_fingerprints([(row.title, row.text) for row in ordered])


async def main() -> None:
    raise SystemExit("Legacy ingest is disabled. Use the verified fresh-corpus workflow.")


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
