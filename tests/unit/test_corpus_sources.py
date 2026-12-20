"""Offline regression for the publisher layout that mislabelled 57 Thomas sayings."""

import asyncio
import hashlib
import io
import re
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

from bs4 import BeautifulSoup

from app import check_thomas
from app import ingest_pipeline as sources
from app.models import SourceText

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/fixtures/Thomas-parser-fixture.html"
FIXTURE_SHA256 = "cfcf445a2e53c5370f0110bcdbe92053b683bdf0f6f9d606dd43e06521fcd6aa"


def fingerprint(title, body):
    # The independent SQL report normalizes each field, then joins them with U+001F.
    value = " ".join(title.split()) + "\x1f" + " ".join(body.split())
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def legacy_parser(html):
    # Reproduce 9f627cb on the same bytes, without fetching or executing old code.
    text = BeautifulSoup(html, "html.parser").get_text("\n").replace("\r", "")
    pattern = re.compile(
        r"^Saying\s+(\d+):\s*(.+?)\n\s*\n(.+?)(?=\nSaying\s+\d+:|\Z)", re.MULTILINE | re.DOTALL
    )
    return [(int(m[1]), m[2].strip(), " ".join(m[3].split())) for m in pattern.finditer(text)]


class ThomasSnapshots(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = FIXTURE.read_bytes()
        cls.html = cls.raw.decode("utf-8")
        cls.clean = sources.parse_thomas_sayings(cls.html)
        report = (ROOT / "docs/Thomas-preflight.sql").read_text(encoding="utf-8")
        cls.pins = {
            int(n): (current, old)
            for n, current, old in re.findall(
                r"^  \( *(\d+), '([0-9a-f]{64})', (?:'([0-9a-f]{64})'|NULL),", report, re.MULTILINE
            )
        }

    def test_all_114_rows_match_the_reviewed_fingerprints(self):
        self.assertEqual(hashlib.sha256(self.raw).hexdigest(), FIXTURE_SHA256)
        self.assertEqual(list(self.pins), list(range(1, 115)))
        self.assertEqual(len(self.clean), 114)
        for n, (book, ref, body, meta, kind) in enumerate(self.clean, 1):
            with self.subTest(saying=n):
                self.assertEqual((book, ref, meta["saying_number"], kind), ("Thomas", f"Thomas {n}", n, "saying"))
                self.assertEqual(fingerprint(meta["title"], body), self.pins[n][0])
        self.assertIn("treasure [hidden]", self.clean[108][2])
        self.assertIn("renounce the world", self.clean[109][2])
        self.assertIn("kingdom is already spread", self.clean[112][2])
        self.assertIn("Simon Peter", self.clean[113][2])
        self.assertNotIn("Synthetic trailing notes", self.clean[113][2])

    def test_legacy_parser_swallowed_the_even_sayings(self):
        old = legacy_parser(self.html)
        self.assertEqual([n for n, _, _ in old], list(range(1, 114, 2)))
        for n, title, body in old[:-1]:
            with self.subTest(saying=n):
                self.assertEqual(fingerprint(title, body), self.pins[n][1])
                following = self.clean[n]
                self.assertEqual(body, f"Saying {n + 1}: {following[3]['title']} {following[2]}")
        # The reconstructed fixture deliberately uses synthetic trailing notes.
        self.assertIn("Synthetic trailing notes", old[-1][2])
        self.assertNotEqual(fingerprint(*old[-1][1:]), self.pins[113][1])

    def test_malformed_layouts_rejected(self):
        for change in (
            self.html.replace("Saying 110:", "Saying 109:"),
            self.html.replace("Saying 109:", "Missing:"),
            self.html.replace("The Gospel According to Thomas", "Missing end"),
            re.sub(r"(Saying 110: [^<]+</p><p>)[^<]+", r"\1", self.html),
            self.html.replace("Riches and Renunciation (2)", "  "),
        ):
            with self.assertRaises(ValueError):
                sources.parse_thomas_sayings(change)

    def test_database_verifier_handles_unsorted_rows_and_rejects_drift(self):
        rows = [
            SourceText(
                book=book, ref_label=ref, text=body, title=meta["title"], chunk_type=kind,
                tradition="thomas", source_translation=sources.SOURCE_THOMAS,
                saying_number=meta["saying_number"], sort_key=f"thomas/Thomas/{ref}", is_active=True,
            )
            for book, ref, body, meta, kind in self.clean
        ]
        sources.validate_thomas_rows(list(reversed(rows)))
        for invalid in (rows[::2], rows[:-1], rows + [rows[-1]], rows[:-1] + [rows[0]]):
            with self.assertRaises(ValueError):
                sources.validate_thomas_rows(invalid)
        for field, value in {
            "book": "John", "ref_label": "Thomas 110", "title": "Changed",
            "text": rows[109].text, "is_active": False, "sort_key": "wrong",
            "saying_number": 110, "chunk_type": "verse", "source_translation": "Unknown",
            "tradition": "canonical",
        }.items():
            with self.subTest(field=field):
                original = getattr(rows[108], field)
                setattr(rows[108], field, value)
                with self.assertRaises(ValueError):
                    sources.validate_thomas_rows(rows)
                setattr(rows[108], field, original)

    def test_fixture_cannot_be_substituted_for_a_source_snapshot(self):
        with self.assertRaises(ValueError):
            sources.load_thomas_sayings(FIXTURE)
        with self.assertRaises(ValueError):
            sources.load_web_gospels(FIXTURE)
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
            self.assertEqual(check_thomas.main(["--fixture", str(FIXTURE)]), 0)
            self.assertIn("114", out.getvalue())
            self.assertIn("fixture", out.getvalue())
            self.assertEqual(check_thomas.main(["--input", str(FIXTURE)]), 1)
            self.assertEqual(check_thomas.main(["--input", str(ROOT / "missing.html")]), 1)

    def test_legacy_ingest_fails_closed(self):
        self.assertFalse(hasattr(sources, "run_ingest"))
        with self.assertRaises(SystemExit) as result:
            asyncio.run(sources.main())
        self.assertNotEqual(result.exception.code, 0)


class WebSnapshots(unittest.TestCase):
    def test_chapter_boundaries_and_footnote_only_verse(self):
        usfm = r"""
\id LUK Local sample
\c 17
\v 31 First.
\v 32 Second.
\v 33 Third.
\v 34 Fourth.
\v 35 One \w word|strong="G1"\w* remains.
\v 36 \f + \fr 17:36 \ft Only a manuscript note.\f*
\v 37 Another line.
\c 18
\v 1 New chapter.
"""
        verses = sources.parse_usfm_book(usfm, "LUK")
        self.assertEqual([(v.chapter, v.verse_raw) for v in verses[4:]], [(17, "35"), (17, "37"), (18, "1")])
        self.assertEqual(verses[4].text, "One word remains.")
        passages = sources.chunk_passages("Luke", verses)
        self.assertEqual([row[0] for row in passages], ["Luke 17:31-35", "Luke 17:37", "Luke 18:1"])
        self.assertEqual(passages[-1][2], {"chapter_start": 18, "chapter_end": 18, "verse_start": 1, "verse_end": 1})
