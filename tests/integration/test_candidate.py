"""One disposable instance per run. See scripts/test_isolation.py and docs/CANDIDATE.md."""
import asyncio
from datetime import timedelta
import os
import unittest
from unittest.mock import patch

import httpx
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app import db
from app import candidate as build
from app.main import app
from app.models import ProviderAttempt
from app.rate_limit import RateLimited, provider_slot
from app.services import ask_service, daily_service, map_service
from app.settings import settings


@unittest.skipUnless(os.environ.get("CANDIDATE_MARKER") and settings.app_env == "test",
                     "Requires isolated PostgreSQL rehearsal")
class Candidate(unittest.TestCase):
    def test_isolated_clean_install(self):
        asyncio.run(self.exercise())

    async def exercise(self):
        env = os.environ
        target = build.Target(env["CANDIDATE_DATABASE"], env["CANDIDATE_MARKER"])
        args = dict(url=env["DATABASE_URL"], target=target, web=env["TEST_WEB_PATH"],
                    thomas=env["TEST_THOMAS_PATH"], synthetic=True)
        target.validate(args["url"])
        restored = env.get("TEST_DRILL_STAGE") == "restored"
        if restored:
            # The restored target must pass the full read-only builder verification.
            report = await build.candidate(**args)
        else:
            with self.assertRaises(ValueError):
                await build.candidate(**{**args, "url": env["API_DATABASE_URL"]}, build=True)
            with self.assertRaises(ValueError):
                await build.candidate(**{**args, "target": build.Target(target.name, "wrong")}, build=True)
            with self.assertRaisesRegex(ValueError, "No complete"):
                await build.candidate(**args)
            # Fail after creating the schema and loading rows, before verification.
            with (patch.object(build, "fixture_vectors", return_value=[[1.] * build.FIXTURE_DIMS] * db.TOTAL),
                  patch.object(build, "build_map", return_value=[(1, 2)] * db.TOTAL),
                  patch.object(build, "verify", side_effect=ValueError("injected final failure")),
                  self.assertRaisesRegex(ValueError, "injected final failure")):
                await build.candidate(**args, build=True)
            async with db.engine.connect() as conn:
                self.assertFalse(await target.inspect(conn), "Failed build leaked a partial schema")
            report = await build.candidate(**args, build=True)
            with patch.object(build, "build_map", side_effect=AssertionError("recomputed existing map")):
                self.assertEqual(report, await build.candidate(**args, build=True))
        print("Verified local corpus", report, flush=True)
        self.assertEqual((report["thomas"], report["vectors"], report["points"]), (114, 4684, 4684))
        api = db.make_engine(env["API_DATABASE_URL"])
        worker = db.make_engine(env["WORKER_DATABASE_URL"])
        try:
            with patch.multiple(settings, openrouter_embed_model=build.FIXTURE_MODEL,
                                openrouter_embed_dimensions=build.FIXTURE_DIMS,
                                provider_enabled=True, daily_enabled=True, client_hash_key="x" * 32,
                                provider_daily_calls=30, provider_daily_cents=500, openrouter_api_key="test"):
                for name, engine in [("gospel_api", api), ("gospel_worker", worker)]:
                    with patch.multiple(db, engine=engine, AsyncSessionLocal=async_sessionmaker(engine)):
                        await db.validate_runtime(name)
                    for stmt in ["CREATE TABLE forbidden (x int)", "UPDATE source_texts SET text='x' WHERE false",
                                 "DELETE FROM map_points WHERE false", "DELETE FROM text_embeddings WHERE false",
                                 "UPDATE corpus SET ready=false"]:
                        with self.assertRaises(DBAPIError):
                            async with engine.begin() as conn:
                                await conn.execute(text(stmt))
                with patch.object(db, "AsyncSessionLocal", async_sessionmaker(api, expire_on_commit=False)):
                    if restored:
                        await self.check_restored_archive()
                    else:
                        await self.exercise_http(api, worker)
        finally:
            await api.dispose()
            await worker.dispose()
            await db.engine.dispose()

    async def exercise_http(self, api, worker):
        factory = async_sessionmaker(worker, expire_on_commit=False)
        calls = []

        async def embed(value):
            calls.append("embedding")
            self.assertEqual(api.pool.checkedout() + worker.pool.checkedout(), 0)
            return [1.] * build.FIXTURE_DIMS

        async def generate(system, payload, contract):
            calls.append("chat")
            self.assertEqual(api.pool.checkedout() + worker.pool.checkedout(), 0)
            a, b = [v["id"] for v in payload["canonical"][:2]]
            t = payload["thomas"][0]["id"]
            notes = dict(plain_reading_text="Plain", deeper_reading_text="Deeper", why_matched_text="Link",
                         interpretation_text="Private synthetic marker", tension_text=None,
                         practical_step_text="Act", reflection_questions=["Where?", "When?", "How?"])
            if "reader" in payload:
                notes.update(theme_labels=["test"])
                return contract(en=notes, sv=notes, selected_canonical_ids=[a,b], selected_thomas_id=t,
                                relations=[dict(id=k, relation_label="Grounds") for k in (a,b,t)]), "test"
            notes.update(daily_rationale_text="Synthetic")
            return contract(en=notes, sv=notes, selected_canonical_id=a, selected_thomas_id=t), "test"

        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 42))
        with (patch.object(ask_service, "generate_notes", generate), patch.object(ask_service, "embed_text", embed),
              patch.object(daily_service, "generate_notes", generate), patch.object(daily_service, "embed_text", embed),
              patch.object(map_service, "embed_text", embed),
              patch.object(httpx.AsyncHTTPTransport, "handle_async_request", side_effect=AssertionError("No external HTTP"))):
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                day = daily_service.editorial_today()
                self.assertEqual((await client.get("/ready")).status_code, 200)
                with patch.object(settings, "app_env", "production"):
                    self.assertEqual((await client.get("/ready")).status_code, 503)
                for d in (day, day + timedelta(days=1)):
                    self.assertEqual((await client.get(f"/api/v1/daily?d={d}")).status_code, 404)
                self.assertFalse(calls)
                points = (await client.get("/api/v1/map?tradition=thomas")).json()["points"]
                self.assertEqual({p["ref_label"] for p in points}, {f"Thomas {i}" for i in range(1,115)})
                treasure = next(p for p in points if p["ref_label"] == "Thomas 109")
                url = "/api/v1/map/node/" + treasure["id"]
                node = (await client.get(url + "?language=sv")).json()
                self.assertEqual(node["language"], "en")
                self.assertIn("treasure [hidden]", node["primary_text"])
                async with factory() as s:
                    result = await daily_service.generate_daily_for_date(s, day)
                    self.assertIsNotNone(result)
                    self.assertIsNone(await daily_service.generate_daily_for_date(s, day))
                self.assertEqual(calls, ["embedding", "chat"])
                for lang in ("sv", "en"):
                    self.assertEqual((await client.get("/api/v1/daily?language=" + lang)).json()["language"], lang)
                async with db.engine.begin() as conn:
                    await conn.execute(text("DELETE FROM daily_supplements WHERE daily_entry_id=:id"), {"id": result.id})
                replies = await asyncio.gather(*(client.get("/api/v1/daily?language=sv") for _ in range(3)))
                self.assertEqual([r.json()["language"] for r in replies], ["en"] * 3)
                self.assertEqual(calls, ["embedding", "chat"])
                data = {"language": "sv", "text": "Private synthetic marker"}
                response = await client.post("/api/v1/ask", json=data)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertNotIn("session_id", response.json())
                self.assertEqual(response.json()["alternate"]["language"], "en")
                self.assertEqual(response.headers["cache-control"], "no-store")
                query = await client.post("/api/v1/map/query", json={"text": "care"})
                self.assertEqual(len(query.json()["nearest"]), 5)
                async with db.AsyncSessionLocal() as s:
                    attempts = list((await s.scalars(select(ProviderAttempt))).all())
                    self.assertEqual(sum(r.calls for r in attempts), 5)
                    self.assertTrue(all(r.success and r.finished for r in attempts))
                    self.assertNotIn("Private", str([vars(r) for r in attempts]))
                    self.assertIsNone(await s.scalar(text("SELECT to_regclass('user_sessions_ask')")))
                for key, threshold in (("provider_daily_calls", 5), ("provider_daily_cents", 122)):
                    with patch.object(settings, key, threshold):
                        self.assertEqual((await client.post("/api/v1/ask", json=data)).status_code, 429)
                with patch.object(settings, "maintenance", True):
                    self.assertEqual((await client.get(url)).status_code, 503)
                    self.assertEqual((await client.post("/api/v1/ask", json=data)).status_code, 503)
                self.assertEqual(calls, ["embedding", "chat", "embedding", "chat", "embedding"])
                async with factory() as one, factory() as two:
                    async with provider_slot(one, "daily", day=day):
                        with self.assertRaises(RateLimited):
                            async with provider_slot(two, "daily", day=day):
                                self.fail("Duplicate day lease")
                if os.environ.get("TEST_DRILL_STAGE") == "source":
                    async with factory() as s:
                        self.assertIsNotNone(await daily_service.generate_daily_for_date(s, day - timedelta(days=1)))
                with patch.object(ask_service, "embed_text", side_effect=TimeoutError("Private")):
                    for _ in range(2):
                        response = await client.post("/api/v1/ask", json=data)
                        self.assertEqual(response.status_code, 503)
                        self.assertNotIn("Private", response.text)
                    self.assertEqual((await client.post("/api/v1/ask", json=data)).status_code, 429)
                if os.environ.get("TEST_DRILL_STAGE") != "source":
                    await self.check_invalidation(client, treasure["id"])

    async def check_restored_archive(self):
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 42))
        with (patch.multiple(settings, provider_enabled=False, daily_enabled=False),
              patch.object(httpx.AsyncHTTPTransport, "handle_async_request", side_effect=AssertionError("No external HTTP"))):
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                self.assertEqual((await client.get("/ready")).status_code, 200)
                with patch.object(settings, "app_env", "production"):
                    self.assertEqual((await client.get("/ready")).status_code, 503)
                archive = (await client.get("/api/v1/daily/archive")).json()["entries"]
                self.assertEqual(len(archive), 2)
                for lang, expected in (("en", ["en", "en"]), ("sv", ["en", "sv"])):
                    for entry, edition in zip(archive, expected, strict=True):
                        params = {"language": lang, "d": entry["entry_date"]}
                        data = (await client.get("/api/v1/daily", params=params)).json()
                        self.assertEqual(data["entry_date"], entry["entry_date"])
                        self.assertEqual(data["language"], edition)
                        self.assertEqual(data["generation_model"], "test")
                        self.assertEqual(data["thomas"]["tradition"], "thomas")
                points = (await client.get("/api/v1/map?tradition=thomas")).json()["points"]
                self.assertEqual({p["ref_label"] for p in points}, {f"Thomas {i}" for i in range(1, 115)})
                treasure = next(p for p in points if p["ref_label"] == "Thomas 109")
                node = (await client.get("/api/v1/map/node/" + treasure["id"])).json()
                self.assertIn("treasure [hidden]", node["primary_text"])
                await self.check_invalidation(client, treasure["id"])

    async def check_invalidation(self, client, source_id):
        # Exercise the guard only after verification, on the disposable copy in drill mode.
        async with db.engine.begin() as conn:
            await conn.execute(text("DELETE FROM map_points WHERE source_text_id=:id"), {"id": source_id})
        self.assertEqual((await client.get("/ready")).status_code, 503)
        self.assertEqual((await client.get("/api/v1/map/node/" + source_id)).status_code, 503)
        self.assertEqual((await client.get("/health")).json(), {"ok": True})
