"""Offline negative cases for scripts/test_isolation.py. No Docker or DB required."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from scripts import test_isolation as runner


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

    def test_reject_foreign_container_on_cleanup(self):
        fixture = runner.Fixture(Path("/unused"), "fixture", "candidate")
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
