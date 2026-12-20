"""Test source acquisition with an offline opener. Never contact a publisher."""

import hashlib
import io
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import prepare_snapshots as snapshots


class Response(io.BytesIO):
    status = 200

    def __init__(self, data, url):
        super().__init__(data)
        self.url = url

    def geturl(self):
        return self.url


class SnapshotCopy(unittest.TestCase):
    def test_only_exact_article_survives_page_changes(self):
        article = b"<p class='start'><strong>Saying 1: Title</strong>Text</p><p>The Gospel<br>According to Thomas</p>"
        page = b"<script>new wrapper</script>" + article + b"<footer>today</footer>"
        with patch("app.ingest_pipeline.THOMAS_ARTICLE_SHA256", hashlib.sha256(article).hexdigest()):
            self.assertEqual(snapshots.pinned_thomas_article(page), article)
            for bad in (page.replace(b"Text", b"Edit"), page.replace(b"1:", b"2:"), page + article,
                        page.replace(b"According", b"Unknown"), article[1:]):
                with self.assertRaises(ValueError):
                    snapshots.pinned_thomas_article(bad)

    def test_explicit_download_rejects_redirects_drift_and_unsafe_paths(self):
        web = "https://ebible.org/Scriptures/eng-web_usfm.zip"
        thomas = "https://www.luminescence-llc.net/gospels/thomas"
        with (
            TemporaryDirectory() as work,
            patch.object(snapshots, "build_opener") as factory,
            patch.object(snapshots, "WEB_SHA256", hashlib.sha256(b"zip").hexdigest()),
            patch.object(snapshots, "THOMAS_SHA256", hashlib.sha256(b"html").hexdigest()),
            redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()),
        ):
            target = Path(work) / "new"
            args = ["--download", "--output", str(target)]
            with self.assertRaises(SystemExit):
                snapshots.main(args[1:])
            alias = Path(work) / "indirect"
            alias.symlink_to(snapshots.ROOT, target_is_directory=True)
            for invalid in (Path("relative"), Path(work), snapshots.ROOT / "snapshots", alias / "new"):
                self.assertEqual(snapshots.main([*args[:2], str(invalid)]), 1)
            factory.assert_not_called()

            request = factory.return_value.open
            for responses in (
                [Response(b"drift", web)],
                [Response(b"zip", web), Response(b"drift", thomas)],
                [Response(b"zip", web), Response(b"html", "https://other.invalid/")],
            ):
                request.side_effect = responses
                self.assertEqual(snapshots.main(args), 1)
                self.assertFalse(target.exists())

            handler = factory.call_args.args[0]
            with self.assertRaises(ValueError):
                handler.redirect_request(None, io.BytesIO(), 302, "", {}, "https://other.invalid/")

            request.reset_mock()
            request.side_effect = [Response(b"zip", web), Response(b"html", thomas)]
            self.assertEqual(snapshots.main(args), 0)
            self.assertEqual([call.args[0].full_url for call in request.call_args_list], [web, thomas])
            self.assertEqual({p.name: p.read_bytes() for p in target.iterdir()},
                             {"web.zip": b"zip", "mattison.html": b"html"})
            self.assertEqual(snapshots.main(args), 1)
            self.assertEqual(request.call_count, 2)
