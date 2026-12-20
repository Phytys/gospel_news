"""Render only the checked-in stack with synthetic settings. No Docker resources started."""
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = {
    "API_IMAGE": "gospel-api:local",
    "WORKER_IMAGE": "gospel-worker:local",
    "WEB_IMAGE": "gospel-web:local",
    "POSTGRES_DB": "candidate_test",
    "POSTGRES_USER": "fixture_owner",
    "POSTGRES_PASSWORD": "fixture_bootstrap",
    "API_DATABASE_URL": "postgresql+asyncpg://gospel_api:reader@db/candidate_test",
    "WORKER_DATABASE_URL": "postgresql+asyncpg://gospel_worker:scheduler@db/candidate_test",
    "API_OPENROUTER_API_KEY": "fixture_api",
    "WORKER_OPENROUTER_API_KEY": "fixture_worker",
    "CLIENT_HASH_KEY": "local-testing-only-0123456789abcdef",
    "TRUSTED_HOSTS": "127.0.0.1,gospel.test",
    "CORS_ORIGINS": "https://gospel.test",
    # Existing shared values must never spill into the runtime containers.
    "ADMIN_TOKEN": "fixture_legacy_token",
    "OPENROUTER_API_KEY": "fixture_legacy_provider",
    "DATABASE_URL": "fixture_legacy_database",
}


def render(**overrides):
    env = {k: os.environ[k] for k in ("PATH", "HOME", "DOCKER_CONFIG") if k in os.environ}
    env.update(FIXTURE)
    env.update(overrides)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "compose.yaml"
        path.write_bytes((ROOT / "docker-compose.yml").read_bytes())
        cmd = ["docker", "--host=unix:///var/run/docker.sock", "compose", "--project-name", "fixture",
               "--env-file", os.devnull, "--file", str(path), "config", "--format", "json"]
        result = subprocess.run(cmd, check=True, capture_output=True, cwd=directory, env=env, timeout=20)
        return json.loads(result.stdout)


class ComposeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = render()

    def check_policy(self, cfg, api_port=8000):
        self.assertEqual(cfg["name"], "fixture")
        self.assertEqual(cfg["volumes"], {"pgdata": {"name": "fixture_pgdata"}})
        self.assertEqual(set(cfg["networks"]), {"database", "web_edge", "worker_edge", "api_edge"})
        self.assertTrue(cfg["networks"]["database"]["internal"])
        for name, network in cfg["networks"].items():
            self.assertEqual(network["name"], "fixture_" + name)
            self.assertFalse(network.get("external"))
        services = cfg["services"]
        self.assertEqual(set(services), {"api", "worker", "web", "db"})
        for name, service in services.items():
            self.assertFalse(set(service).intersection({
                "build", "privileged", "cap_add", "devices", "network_mode", "pid", "ipc", "uts",
                "volumes_from", "container_name", "env_file", "external_links", "extra_hosts",
            }))
            self.assertNotIn(service["user"].split(":")[0], {"", "0", "root"})
            self.assertEqual(service["security_opt"], ["no-new-privileges:true"])
            self.assertEqual(service["cap_drop"], ["ALL"])
            self.assertTrue(service["read_only"])
            self.assertEqual(service["restart"], "unless-stopped")
            self.assertEqual(service["pull_policy"], "never")
            self.assertTrue(service["healthcheck"]["test"])
            self.assertTrue(0 < float(service["cpus"]) <= 0.75)
            self.assertTrue(0 < int(service["mem_limit"]) <= 512 * 1024**2)
            self.assertEqual(service["mem_limit"], service["memswap_limit"])
            self.assertTrue(0 < service["pids_limit"] <= 64)
            self.assertEqual(service["logging"], {
                "driver": "local", "options": {"max-file": "3", "max-size": "5m"},
            })
            networks = set() if name == "web" else {"database"}
            if name != "db":
                networks.add(name + "_edge")
                self.assertEqual(service["image"], FIXTURE[name.upper() + "_IMAGE"])
                self.assertFalse(service.get("volumes"))
            else:
                evidence = json.loads((ROOT / "docs/evidence/images.json").read_text())
                self.assertRegex(service["image"], r"^sha256:[0-9a-f]{64}$")
                self.assertEqual(service["image"], evidence["images"]["db"]["image_id"])
                self.assertEqual(len(service["volumes"]), 1)
                mount = service["volumes"][0]
                self.assertEqual((mount["type"], mount["source"], mount["target"]),
                                 ("volume", "pgdata", "/var/lib/postgresql/data"))
            self.assertEqual(set(service["networks"]), networks)
            ports = [(p["host_ip"], int(p["published"]), p["target"]) for p in service.get("ports", [])]
            expected = {"api": [("127.0.0.1", api_port, 8000)], "web": [("127.0.0.1", 3000, 3000)]}
            self.assertEqual(ports, expected.get(name, []))
        self.assertFalse(services["web"].get("environment"))
        self.assertEqual(set(services["db"]["environment"]), {"POSTGRES_DB", "POSTGRES_USER",
                                                               "POSTGRES_PASSWORD", "POSTGRES_INITDB_ARGS"})
        for name in ("api", "worker"):
            env = services[name]["environment"]
            self.assertFalse(set(env).intersection({"POSTGRES_USER", "POSTGRES_PASSWORD", "ADMIN_TOKEN"}))
            self.assertEqual(env["DATABASE_URL"], FIXTURE[name.upper() + "_DATABASE_URL"])
            self.assertEqual(env["OPENROUTER_API_KEY"], FIXTURE[name.upper() + "_OPENROUTER_API_KEY"])
            self.assertEqual(env["PROVIDER_ENABLED"], "false")
            self.assertEqual(env["PROVIDER_DAILY_CALLS"], "0")
            self.assertEqual(env["PROVIDER_DAILY_CENTS"], "0")
            self.assertEqual("CLIENT_HASH_KEY" in env, name == "api")
        self.assertEqual(services["worker"]["environment"]["DAILY_ENABLED"], "false")

    def test_scoped_resources_separate_credentials_and_loopback(self):
        self.check_policy(self.config)
        self.check_policy(render(API_PUBLISH_PORT="18010", POSTGRES_PUBLISH_PORT="15433"), 18010)

    def test_rejects_unsafe_rendered_overrides_before_run(self):
        for host in ("::", "0.0.0.0", ""):
            self.reject_api_change({"ports": [{"host_ip": host, "published": "8000", "target": 8000}]})
        for change in ({"privileged": True}, {"network_mode": "host"}, {"read_only": False},
                       {"cpus": 0}, {"volumes": [{"source": "/var/run/docker.sock"}]},
                       {"networks": {"default": {}, "neighbor": {}}}, {"restart": "no"}):
            self.reject_api_change(change)

    def reject_api_change(self, change):
        with self.subTest(change=change):
            cfg = copy.deepcopy(self.config)
            cfg["services"]["api"].update(change)
            with self.assertRaises(AssertionError):
                self.check_policy(cfg)

    def test_no_fallback_to_admin_settings_or_missing_artifacts(self):
        for key in ("API_DATABASE_URL", "WORKER_DATABASE_URL", "POSTGRES_PASSWORD", "API_IMAGE"):
            with self.subTest(key=key), self.assertRaises(subprocess.CalledProcessError):
                render(**{key: ""})

    def test_independent_provider_switches(self):
        services = render(PROVIDER_ENABLED="true")["services"]
        self.assertEqual(services["api"]["environment"]["PROVIDER_ENABLED"], "true")
        self.assertEqual(services["worker"]["environment"]["PROVIDER_ENABLED"], "false")

    def test_bilingual_writing_models(self):
        for config in (self.config, render(OPENROUTER_CHAT_MODEL="", OPENROUTER_DAILY_MODEL="")):
            services = config["services"]
            self.assertEqual(services["api"]["environment"]["OPENROUTER_CHAT_MODEL"], "openai/gpt-5.6-terra")
            self.assertEqual(services["worker"]["environment"]["OPENROUTER_DAILY_MODEL"], "openai/gpt-5.6-sol")
        services = render(OPENROUTER_CHAT_MODEL="test/reflect", OPENROUTER_DAILY_MODEL="test/daily")["services"]
        self.assertEqual(services["api"]["environment"]["OPENROUTER_CHAT_MODEL"], "test/reflect")
        self.assertEqual(services["worker"]["environment"]["OPENROUTER_DAILY_MODEL"], "test/daily")
