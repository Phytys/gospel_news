"""Offline Daily, Reflect and worker invariants. No database or provider required."""

import unittest
from contextlib import asynccontextmanager
from datetime import date
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DailyEntry, DailyHistoryAntiRepeat, DailySupplement, SourceText
from app.prompts_contracts import AskLLMOutput, DailyLLMOutput, DailyNotes
from app.services import ask_service, daily_service
from app.settings import settings
from apps.worker import main as worker

DAY = date(2026, 1, 1)


def notes(lang):
    return dict(
        interpretation_text="Reflection", plain_reading_text="Plain", deeper_reading_text="Deeper",
        why_matched_text="Connection", tension_text=None, reflection_questions=["Where?", "How?", "When?"],
        practical_step_text=lang,
    )


def source(tradition):
    return SourceText(
        id=uuid4(), text="Published", ref_label="Fixture", source_translation="Fixture",
        tradition=tradition, is_active=True,
    )


class ServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.c1, self.c2, self.t = source("canonical"), source("canonical"), source("thomas")
        self.output = DailyLLMOutput(
            selected_canonical_id=str(self.c1.id), selected_thomas_id=str(self.t.id),
            en=dict(**notes("en"), daily_rationale_text="Today"),
            sv=dict(**notes("sv"), daily_rationale_text="Idag"),
        )
        self.session = AsyncSession(expire_on_commit=False)
        self.addAsyncCleanup(self.session.close)

    def fake_providers(self, module, output):
        async def embed(_text):
            self.assertFalse(self.session.in_transaction())
            return [0.1]

        async def search(session, *, tradition, **_kwargs):
            if not session.in_transaction():
                await session.begin()
            return [self.c1, self.c2] if tradition == "canonical" else [self.t]

        async def generate(_system, _payload, _contract):
            self.assertFalse(self.session.in_transaction())
            return output, "fixture"

        self.embed = self.enterContext(patch.object(module, "embed_text", side_effect=embed))
        self.enterContext(patch.object(module, "search_by_embedding", side_effect=search))
        self.chat = self.enterContext(patch.object(module, "generate_notes", side_effect=generate))

    async def test_private_reflection_without_persistence_or_session_identifier(self):
        ids = [str(r.id) for r in (self.c1, self.c2, self.t)]
        output = AskLLMOutput(
            selected_canonical_ids=ids[:2], selected_thomas_id=ids[2],
            relations=[dict(id=k, relation_label="Grounds") for k in ids],
            en=dict(**notes("en"), theme_labels=["Joy"]), sv=dict(**notes("sv"), theme_labels=["Glädje"]),
        )
        self.fake_providers(ask_service, output)
        await self.session.begin()
        with patch.object(self.session, "add") as add:
            result = await ask_service.run_ask(self.session, text="Private marker", language="sv")
        add.assert_not_called()
        self.assertNotIn("session_id", result)
        self.assertNotIn("Private marker", str(result))
        self.assertEqual(result["language"], "sv")
        self.assertEqual(result["alternate"]["language"], "en")
        self.assertEqual(result["thomas"]["id"], result["alternate"]["thomas"]["id"])
        self.assertFalse(self.session.in_transaction())
        self.chat.assert_awaited_once()

    async def test_daily_view_uses_only_cached_notes_or_labelled_fallback(self):
        entry = DailyEntry(
            id=uuid4(), **self.output.en.model_dump(exclude={"practical_step_text"}),
            generation_model="fixture", generation_prompt_version="v4",
        )
        supplement = DailySupplement(
            daily_entry_id=entry.id, notes_sv=self.output.sv.model_dump(), practical_step_en="en",
            generation_model="fixture", generation_prompt_version="v4",
        )
        session = Mock(spec=AsyncSession)
        with patch.object(daily_service, "generate_notes") as model, patch.object(daily_service, "provider_slot") as slot:
            session.get.return_value = None
            for _ in range(3):
                result = await daily_service.daily_notes(session, entry, "sv")
                self.assertEqual(result["language"], "en")
                self.assertIsNone(result["practical_step_ai_assisted"])
            session.get.return_value = supplement
            for lang in ("sv", "en"):
                result = await daily_service.daily_notes(session, entry, lang)
                self.assertEqual(result["language"], lang)
                self.assertEqual(result["practical_step_ai_assisted"], lang)
            supplement.notes_sv = {}
            with self.assertLogs(daily_service.logger, level="WARNING"):
                self.assertEqual((await daily_service.daily_notes(session, entry, "sv"))["language"], "en")
            model.assert_not_called()
            slot.assert_not_called()
        self.assertEqual({call[0] for call in session.mock_calls}, {"get"})

    def publisher(self, *, role="gospel_worker", existing=None, raced=None):
        self.enterContext(patch.multiple(settings, daily_enabled=True, provider_enabled=True, maintenance=False))
        self.fake_providers(daily_service, self.output)
        self.claim = Mock(check=AsyncMock())

        @asynccontextmanager
        async def slot(session, operation, *, day):
            self.assertEqual((session, operation, day), (self.session, "daily", DAY))
            self.assertFalse(session.in_transaction())
            yield self.claim

        self.slot = self.enterContext(patch.object(daily_service, "provider_slot", side_effect=slot))
        self.enterContext(patch.object(self.session, "scalar", side_effect=[role, existing, raced]))
        self.enterContext(patch.object(self.session, "scalars", return_value=[]))
        rows = [(r.id, r.tradition, r.ref_label, r.text, r.updated_at) for r in (self.c1, self.t)]
        self.current = self.enterContext(patch.object(self.session, "execute", return_value=rows))
        self.add = self.enterContext(patch.object(self.session, "add"))

        async def flush():
            self.assertTrue(self.session.in_transaction())
            self.claim.check.assert_awaited_once_with(self.session)
            self.add.call_args.args[0].id = uuid4()

        self.enterContext(patch.object(self.session, "flush", side_effect=flush))

    async def test_both_editions_and_history_in_one_publication(self):
        self.publisher()
        entry = await daily_service.generate_daily_for_date(self.session, DAY)
        self.assertFalse(self.session.in_transaction())
        written, supplement, history = (call.args[0] for call in self.add.call_args_list)
        self.assertIs(written, entry)
        self.assertEqual(supplement.daily_entry_id, entry.id)
        self.assertEqual(DailyNotes.model_validate(supplement.notes_sv), self.output.sv)
        self.assertIsInstance(history, DailyHistoryAntiRepeat)
        self.assertEqual((history.entry_date, history.thomas_id), (DAY, self.t.id))

    async def test_existing_or_concurrently_completed_day_remains_untouched(self):
        self.publisher(existing=uuid4())
        self.assertIsNone(await daily_service.generate_daily_for_date(self.session, DAY))
        self.slot.assert_not_called()
        self.session.scalar.side_effect = ["gospel_worker", None, uuid4()]
        self.assertIsNone(await daily_service.generate_daily_for_date(self.session, DAY))
        self.embed.assert_not_called()
        self.chat.assert_not_called()
        self.add.assert_not_called()

    async def test_wrong_role_cannot_publish_or_trigger_generation(self):
        self.publisher(role="gospel_api")
        with self.assertRaises(PermissionError):
            await daily_service.generate_daily_for_date(self.session, DAY)
        self.slot.assert_not_called()
        self.embed.assert_not_called()

    async def test_lost_claim_blocks_publication(self):
        self.publisher()
        self.claim.check.side_effect = RuntimeError("expired")
        with self.assertRaises(RuntimeError):
            await daily_service.generate_daily_for_date(self.session, DAY)
        self.assertFalse(self.session.in_transaction())
        self.add.assert_not_called()

    async def test_provider_timeout_leaves_no_partial_reading(self):
        self.publisher()
        self.chat.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            await daily_service.generate_daily_for_date(self.session, DAY)
        self.add.assert_not_called()
        self.assertFalse(self.session.in_transaction())

    async def test_disabled_during_generation_cannot_publish(self):
        self.publisher()

        async def disable(*_args):
            settings.daily_enabled = False
            return self.output, "fixture"

        self.chat.side_effect = disable
        with self.assertRaisesRegex(RuntimeError, "Publication disabled"):
            await daily_service.generate_daily_for_date(self.session, DAY)
        self.add.assert_not_called()
        self.assertFalse(self.session.in_transaction())

    async def test_source_withdrawn_during_generation(self):
        self.publisher()
        self.current.return_value = self.current.return_value[:1]
        with self.assertRaisesRegex(RuntimeError, "sources changed"):
            await daily_service.generate_daily_for_date(self.session, DAY)
        self.add.assert_not_called()
        self.assertFalse(self.session.in_transaction())


class WorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_disabled_or_maintenance_is_idle(self):
        with (
            patch.object(worker, "heartbeat") as heartbeat,
            patch.object(worker, "AsyncIOScheduler") as scheduler,
            patch.object(worker.db, "validate_runtime") as validate,
            patch.object(worker, "generate_daily_for_date") as generate,
        ):
            for daily, providers, maintenance in [(False, True, False), (True, False, False), (True, True, True)]:
                with patch.multiple(settings, daily_enabled=daily, provider_enabled=providers, maintenance=maintenance):
                    await worker.main()
                    await worker.run_daily()
            self.assertEqual(heartbeat.await_count, 3)
            scheduler.assert_not_called()
            validate.assert_not_called()
            generate.assert_not_called()

    async def test_enabled_schedules_once_without_startup_generation(self):
        with (
            patch.multiple(settings, daily_enabled=True, provider_enabled=True, maintenance=False),
            patch.object(worker, "heartbeat"),
            patch.object(worker, "AsyncIOScheduler") as scheduler,
            patch.object(worker.db, "validate_runtime") as validate,
            patch.object(worker, "generate_daily_for_date") as generate,
        ):
            await worker.main()
            validate.assert_awaited_once_with("gospel_worker")
            scheduler.return_value.add_job.assert_called_once()
            self.assertIs(scheduler.return_value.add_job.call_args.args[0], worker.run_daily)
            scheduler.return_value.start.assert_called_once()
            generate.assert_not_called()

    async def test_runtime_failure_logs_no_sensitive_details(self):
        with (
            patch.multiple(settings, daily_enabled=True, provider_enabled=True, maintenance=False),
            patch.object(worker.db, "validate_runtime", side_effect=RuntimeError("secret value")),
            patch.object(worker, "generate_daily_for_date") as generate,
            self.assertLogs(worker.logger, level="WARNING") as logs,
        ):
            await worker.run_daily()
            generate.assert_not_called()
            self.assertNotIn("secret value", str(logs.output))
