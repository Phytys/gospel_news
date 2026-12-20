"""Run after the production build with Python Playwright and local Chromium.

Serve only a temporary copy of the standalone output. Every API call is a
browser fixture, with no email, model, payment or database access.
"""

import os
import shutil
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright


WEB = Path(__file__).resolve().parents[2] / "apps/web"
BUILD = WEB / ".next"


@contextmanager
def local_server():
    with tempfile.TemporaryDirectory(dir=BUILD) as directory:
        root = Path(directory) / "app"
        shutil.copytree(BUILD / "standalone", root)
        shutil.copytree(WEB / "public", root / "public", dirs_exist_ok=True)
        shutil.copytree(BUILD / "static", root / ".next/static", dirs_exist_ok=True)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            host, port = sock.getsockname()
        env = dict(PATH=os.environ["PATH"], HOSTNAME=host, PORT=str(port),
                   NEXT_TELEMETRY_DISABLED="1", NODE_ENV="production")
        process = subprocess.Popen(["node", "server.js"], cwd=root, env=env)
        try:
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError("Standalone web server exited")
                try:
                    with socket.create_connection((host, port), timeout=0.1):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                raise TimeoutError("Standalone web server did not start")
            yield f"http://{host}:{port}"
        finally:
            process.terminate()
            process.wait(timeout=10)


def edition(lang):
    return {
        "language": lang, "theme_labels": ["TEST_THEME"],
        "canonical": [{"ref_label": "Matthew 1", "source_translation": "Fixture",
                       "language": lang, "tradition": "canonical", "primary_text": "TEST_PASSAGE", "id": "a"}],
        "thomas": {"ref_label": "Thomas 109", "source_translation": "Fixture",
                   "language": "en", "tradition": "thomas", "primary_text": "TEST_SAYING", "id": "b"},
        "interpretation_ai_assisted": "PRIVATE_NOTE_" + lang,
        "practical_step_ai_assisted": "PRIVATE_STEP",
        "reflection_questions_ai_assisted": ["PRIVATE_FIRST", "PRIVATE_SECOND", "PRIVATE_THIRD"],
        "generation_model": "TEST_MODEL",
    }


def check(browser, base, native):
    asks, errors = [], []
    width = 1280 if native else 320
    page = browser.new_page(viewport={"width": width, "height": 800}, locale="en-GB")
    page.set_default_timeout(5000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if "Content Security Policy" in m.text else None)
    page.add_init_script("""
        window.shared = [];
        window.copied = [];
        Object.defineProperty(navigator, 'clipboard', {value: {writeText: async t => window.copied.push(t)}});
        Object.defineProperty(navigator, 'share', {value: %s ? async ({text}) => {
            if (window.cancelShare) throw new DOMException('Canceled', 'AbortError');
            window.shared.push(text);
        } : undefined});
    """ % ("true" if native else "false"))

    def route_local(route):
        req = route.request
        path = urlparse(req.url).path
        if not req.url.startswith(base + "/"):
            errors.append("Unexpected outbound request")
            return route.abort()
        if path == "/api/v1/ask":
            asks.append(req.post_data_json)
            if asks[-1]["text"] == "paused":
                return route.fulfill(status=503, json={"detail": "TEST_ERROR"})
            return route.fulfill(json={**edition("en"), "alternate": edition("sv")})
        if path == "/api/v1/daily":
            return route.fulfill(status=404, json={})
        if path.startswith("/api/"):
            errors.append("Unexpected API route")
            return route.abort()
        return route.continue_()

    page.route("**/*", route_local)
    headers = page.goto(base, wait_until="networkidle").headers
    csp = headers["content-security-policy"]
    assert "'nonce-" in csp and "frame-ancestors 'none'" in csp and "connect-src 'self'" in csp
    assert headers["referrer-policy"] == "no-referrer" and "no-store" in headers["cache-control"]
    assert page.reload(wait_until="networkidle").headers["content-security-policy"] != csp

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    draft = page.get_by_role("textbox")
    draft.fill("TEST_DRAFT")
    page.locator("form button[type=submit]").click()
    expect(page.locator("article")).to_contain_text("PRIVATE_NOTE_en")
    click("Svenska")
    expect(draft).to_have_value("TEST_DRAFT")
    expect(page.locator("article")).to_contain_text("PRIVATE_NOTE_sv")
    assert asks == [{"text": "TEST_DRAFT", "language": "en"}]
    click("Nästa fråga")
    click("Dela")
    dialog = page.get_by_role("dialog")
    preview = dialog.locator("pre")
    expect(dialog).to_be_visible()
    text = preview.text_content()
    assert "TEST_PASSAGE" in text and "TEST_SAYING" in text
    assert not any(token in text for token in ("PRIVATE_", "TEST_DRAFT", "TEST_MODEL", "TEST_THEME"))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert dialog.evaluate("e => e.scrollWidth <= e.clientWidth")
    dialog.get_by_role("checkbox", name="Frågan som visas nu").check()
    text = preview.text_content()
    assert "PRIVATE_SECOND" in text and text.count("PRIVATE_") == 1
    page.keyboard.press("Escape")
    expect(dialog).not_to_be_visible()
    assert page.evaluate("shared.length + copied.length") == 0
    click("Dela")
    expect(preview).not_to_contain_text("PRIVATE_")
    dialog.get_by_role("checkbox", name="Reflektionen").check()
    text = preview.text_content()
    assert "PRIVATE_NOTE_sv" in text and text.count("PRIVATE_") == 1
    click("Dela texten" if native else "Kopiera text")
    expect(dialog).not_to_be_visible()
    assert page.evaluate("shared" if native else "copied") == [text]
    if native:
        page.evaluate("window.cancelShare = true")
        click("Dela")
        click("Dela texten")
        expect(dialog).not_to_be_visible()
        assert page.evaluate("copied.length") == 0
    assert page.evaluate("Object.keys(localStorage)") == ["gospel-lens.language"]
    assert page.evaluate("sessionStorage.length") == 0
    click("English")
    click("Clear text")
    expect(page.locator("article")).to_have_count(0)
    draft.fill("paused")
    page.locator("form button[type=submit]").click()
    expect(page.locator("main").get_by_role("alert")).to_contain_text("paused")
    expect(draft).to_have_value("paused")
    click("Daily")
    expect(page.locator("main").get_by_role("alert")).to_contain_text("published")
    assert len(asks) == 2 and not errors, errors
    page.close()
    print(f"{width}px bilingual sharing, privacy and availability checks passed")


if __name__ == "__main__":
    with local_server() as base, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            check(browser, base, native=True)
            check(browser, base, native=False)
        finally:
            browser.close()
