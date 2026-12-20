"""Public HTTP and configuration boundaries, without PostgreSQL or external traffic."""
from __future__ import annotations

import os
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from pydantic import ValidationError
from starlette.requests import Request

from app import db
from app.main import app
from app.rate_limit import ProviderUnavailable, client_address
from app.settings import Settings, settings


class Config(unittest.TestCase):
    def test_explicit_config_fails_closed(self):
        for inputs in ({"trusted_hosts": "*"}, {"cors_origins": "*"}, {"trusted_proxies": "*"},
                       {"cors_origins": "http://localhost", "app_env": "production"},
                       {"openrouter_base_url": "https://another.test"}, {"provider_enabled": True},
                       {"provider_daily_calls": -1}):
            with self.subTest(inputs=inputs), patch.dict(os.environ, {}, clear=True), self.assertRaises(ValidationError):
                Settings(**inputs)
        with patch.dict(os.environ, {}, clear=True):
            defaults = Settings()
            self.assertFalse(defaults.provider_enabled or defaults.daily_enabled or defaults.database_url)
            self.assertEqual(defaults.provider_daily_cents, 0)
            self.assertEqual(defaults.origins, [])

    def test_forwarded_address_only_from_a_known_peer(self):
        def request(peer, forwarded):
            return Request({"type": "http", "client": (peer, 1),
                            "headers": [(b"x-forwarded-for", h.encode()) for h in forwarded]})
        claimed = ["192.0.2.1"]
        with patch.multiple(settings, trusted_proxies="127.0.0.1", app_env="production"):
            self.assertEqual(client_address(request("127.0.0.1", claimed)), claimed[0])
            self.assertEqual(client_address(request("127.0.0.1", ["192.0.2.2"])), "192.0.2.2")
            for peer, values in (("192.0.2.5", claimed), ("127.0.0.1", []),
                                 ("127.0.0.1", ["192.0.2.1, 192.0.2.2"]), ("127.0.0.1", claimed * 2)):
                with self.assertRaises(ProviderUnavailable):
                    client_address(request(peer, values))


class Public(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.session = AsyncMock()
        async def fake_session():
            yield self.session
        app.dependency_overrides[db.get_session] = fake_session
        self.addCleanup(app.dependency_overrides.pop, db.get_session)
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"))

    async def test_admin_session_and_openapi_removed(self):
        for path in ("admin/ingest-texts", "admin/rebuild-map", "admin/generate-daily", "save/session/example"):
            result = await self.client.post("/api/v1/" + path, json={}, headers={"X-Admin-Token": "change_me"})
            self.assertEqual(result.status_code, 404)
        for path in ("/docs", "/openapi.json", "/redoc"):
            self.assertEqual((await self.client.get(path)).status_code, 404)
        self.assertEqual((await self.client.get("/health")).json(), {"ok": True})
        self.assertFalse(self.session.mock_calls)

    async def test_private_post_rejected_without_leaks(self):
        url = "/api/v1/ask"
        secret = "private fake text"
        for data in ({"text": secret, "save_prompt": True}, {"text": secret, "language": "invalid"}):
            result = await self.client.post(url, json=data)
            self.assertEqual(result.status_code, 422)
            self.assertNotIn(secret, result.text)
            self.assertEqual(result.headers["cache-control"], "no-store")
        self.assertEqual((await self.client.post(url, content=secret)).status_code, 415)
        self.assertEqual((await self.client.post(url, json={"text": "a"*33000})).status_code, 413)
        self.assertEqual((await self.client.post(url, json={"text": secret})).status_code, 503)
        self.session.execute.assert_not_called()

    async def test_sibling_origin_and_host_rejected(self):
        headers = {"origin": "https://sibling.example.test"}
        response = await self.client.post("/api/v1/ask", headers=headers, json={"text": "test"})
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("access-control-allow-origin", response.headers)
        self.assertEqual((await self.client.get("/health", headers={"host": "sibling.example.test"})).status_code, 400)
