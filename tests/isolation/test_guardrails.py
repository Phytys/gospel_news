"""Offline negative cases for scripts/test_isolation.py. No Docker or DB required."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from scripts import test_isolation as runner


IMAGE = "sha256:" + "1" * 64


class Preflight(unittest.TestCase):
    def test_inherited_settings_rejected_even_for_fixtures(self):
        for key in ("DOCKER_HOST", "DOCKER_CONTEXT", "COMPOSE_FILE", "DATABASE_URL", "PGHOST"):
            with self.subTest(key=key), patch.dict(os.environ, {key: "unexpected"}, clear=True):
                with patch.object(runner, "docker") as docker:
                    with self.assertRaisesRegex(RuntimeError, "inherited"):
                        runner.preflight(fixture_only=True)
                    docker.assert_not_called()

    @patch.dict(os.environ, {}, clear=True)
    @patch.object(runner, "ROOT")
    @patch.object(runner, "SOCKET")
    @patch.object(runner, "docker")
    def test_no_delegation_fails_before_container_creation(self, docker, socket, root):
        root.__truediv__.return_value.exists.return_value = False
        socket.is_socket.return_value = True
        docker.return_value = json.dumps({"CgroupVersion": "2", "MemoryLimit": False})
        with self.assertRaisesRegex(RuntimeError, "cgroup"):
            runner.preflight(fixture_only=False)
        self.assertEqual(docker.call_count, 1)
        self.assertEqual(docker.call_args.args[0], "info")

    @patch.dict(os.environ, {}, clear=True)
    @patch.object(runner, "ROOT")
    @patch.object(runner, "SOCKET")
    @patch.object(runner, "docker")
    def test_tag_and_wrong_image_fail_before_container_creation(self, docker, socket, root):
        root.__truediv__.return_value.exists.return_value = False
        socket.is_socket.return_value = True
        docker.side_effect = ["{}", "{}", "sha256:" + "2" * 64]
        with self.assertRaisesRegex(RuntimeError, "full reviewed"):
            runner.preflight(True, "db:latest")
        with self.assertRaisesRegex(RuntimeError, "identity mismatch"):
            runner.preflight(True, IMAGE)
        self.assertEqual([call.args[0] for call in docker.call_args_list], ["info", "info", "image"])

    def test_reject_foreign_container_on_cleanup(self):
        fixture = runner.Fixture(Path("/unused"), "fixture", "candidate", IMAGE)
        fixture.id = "123"
        metadata = [{"Id": fixture.id, "Config": {"Labels": {runner.LABEL: "other-run"}}}]
        with patch.object(runner, "docker", return_value=json.dumps(metadata)):
            with self.assertRaisesRegex(RuntimeError, "ownership"):
                fixture.inspect()


class Baseline(unittest.IsolatedAsyncioTestCase):
    async def verify_stop(self, *, match, latency=0.1, fingerprint="neighbor", clients=1):
        observer = AsyncMock(side_effect=[
            ("legacy", 0.1), ("neighbor", 0.1), ("legacy", 0.1), (fingerprint, latency)
        ])
        candidate = MagicMock(fetchrow=AsyncMock(return_value=(clients, 1024)))
        with patch.object(runner, "observe", observer), patch.object(runner.subprocess, "Popen") as run:
            with self.assertRaisesRegex(RuntimeError, match):
                await runner.exercise(["unused"], {}, (None, None), candidate)
            run.assert_not_called()

    async def test_slow_neighbor_blocks_build(self):
        await self.verify_stop(match="latency", latency=runner.P95_MS + 1)

    async def test_changed_fingerprint_blocks_build(self):
        await self.verify_stop(match="fixture changed", fingerprint="changed")

    async def test_excess_connections_block_build(self):
        await self.verify_stop(match="connection budget", clients=runner.MAX_CLIENTS + 1)


class RestoreDrill(unittest.IsolatedAsyncioTestCase):
    async def test_source_can_never_be_the_restore_target(self):
        fixture = runner.Fixture(Path("/unused"), "run", "candidate", IMAGE)
        with patch.object(runner, "docker") as command:
            with self.assertRaisesRegex(RuntimeError, "independent"):
                await runner.transfer(fixture, fixture, {})
            command.assert_not_called()

    async def test_reject_foreign_nonempty_and_nonsynthetic_fixtures(self):
        fixture = runner.Fixture(Path("/unused"), "run", "candidate", IMAGE)
        conn = AsyncMock()
        conn.fetchval.return_value = False
        with self.assertRaisesRegex(RuntimeError, "identity"):
            await runner.snapshot(conn, fixture)
        conn.fetchval.return_value = True
        conn.fetch.return_value = [(name,) for name in runner.TABLES]
        with self.assertRaisesRegex(RuntimeError, "schema"):
            await runner.snapshot(conn, fixture, empty=True)
        conn.fetchval.side_effect = [True, False]
        with self.assertRaisesRegex(RuntimeError, "synthetic"):
            await runner.snapshot(conn, fixture)
        conn.copy_from_query.assert_not_called()

    async def test_archive_failure_never_reports_success(self):
        src = MagicMock(id="one", run="source", socket="/a", connect=AsyncMock())
        dst = MagicMock(id="two", run="target", socket="/b", connect=AsyncMock())
        for archive, snapshots, message in (
            (b"bad", ["data", None], "Invalid synthetic"),
            (b"PGDMP", ["data", None, "corrupt"], "Restored contents"),
            (b"PGDMP", ["data", None, "data", "changed"], "Source changed"),
        ):
            with (self.subTest(message=message), patch.object(runner, "docker", return_value=archive) as cmd,
                  patch.object(runner, "snapshot", side_effect=snapshots)):
                report = {}
                with self.assertRaisesRegex(RuntimeError, message):
                    await runner.transfer(src, dst, report)
                self.assertEqual(report, {})
                self.assertEqual(cmd.call_count, 1 if archive == b"bad" else 2)
