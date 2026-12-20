"""Render only the checked-in stack with synthetic settings. No Docker resources started."""
import copy
import json
import os
import re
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


def render(*, source="docker-compose.yml", project="fixture", **overrides):
    env = {k: os.environ[k] for k in ("PATH", "HOME", "DOCKER_CONFIG") if k in os.environ}
    env.update(FIXTURE)
    env.update(overrides)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "compose.yaml"
        path.write_bytes((ROOT / source).read_bytes())
        cmd = ["docker", "--host=unix:///var/run/docker.sock", "compose",
               *(["--project-name", project] if project else []),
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


class SwitchTest(unittest.TestCase):
    manifest = "infrastructure/gospellens114.compose.yml"
    secrets = dict(GL114_DB_PASSWORD="bootstrap114", GL114_API_PASSWORD="reader114",
                   GL114_WORKER_PASSWORD="scheduler114", GL114_CLIENT_HASH_KEY="a" * 64,
                   GL114_EMBEDDING_VERSION="v1")

    def test_pinned_switch_preserves_service_policies_and_ignores_legacy_settings(self):
        actual = render(
            source=self.manifest, project=None, **self.secrets, API_PUBLISH_PORT="8080",
            PROVIDER_ENABLED="true", WORKER_PROVIDER_ENABLED="true", DAILY_ENABLED="true",
            PROVIDER_DAILY_CALLS="100", PROVIDER_DAILY_CENTS="100", APP_ENV="dev",
            OPENROUTER_CHAT_MODEL="legacy", OPENROUTER_DAILY_MODEL="legacy", PROMPT_VERSION="v3",
        )
        self.assertEqual(actual["name"], "gospellens114")
        self.assertEqual(actual["volumes"], {"pgdata": {"name": "gospellens114_pgdata", "external": True}})
        self.assertNotIn("gospellens_pgdata", json.dumps(actual))

        table = (ROOT / "docs/CONTAINERS.md").read_text().split("## WSL candidate checks")[1].split("## Image scan")[0]
        images = {name.lower(): digest for name, digest in re.findall(
            r"\| (API|Web|Worker|Database) \| .(sha256:[a-f0-9]{64}). \|", table)}
        self.assertEqual(len(set(images.values())), 4)
        reference = render(
            project="gospellens114", API_IMAGE=images["api"], WORKER_IMAGE=images["worker"],
            WEB_IMAGE=images["web"], API_PUBLISH_PORT="8010", POSTGRES_DB="gospellens114",
            POSTGRES_USER="gospel_bootstrap", POSTGRES_PASSWORD="bootstrap114",
            API_DATABASE_URL="postgresql+asyncpg://gospel_api:reader114@db:5432/gospellens114",
            WORKER_DATABASE_URL="postgresql+asyncpg://gospel_worker:scheduler114@db:5432/gospellens114",
            CLIENT_HASH_KEY="a" * 64, TRUSTED_HOSTS="127.0.0.1,gospellens.resonancehub.app",
            CORS_ORIGINS="https://gospellens.resonancehub.app",
            API_OPENROUTER_API_KEY="", WORKER_OPENROUTER_API_KEY="",
        )
        reference["services"]["db"]["image"] = images["database"]
        self.assertEqual(actual["services"], reference["services"])
        self.assertEqual(actual["networks"], reference["networks"])
        for service in ("api", "worker"):
            env = actual["services"][service]["environment"]
            self.assertEqual(env["OPENROUTER_API_KEY"], "")
            self.assertEqual(env["PROVIDER_ENABLED"], "false")
            self.assertEqual((env["PROVIDER_DAILY_CALLS"], env["PROVIDER_DAILY_CENTS"]), ("0", "0"))
        self.assertEqual(actual["services"]["worker"]["environment"]["DAILY_ENABLED"], "false")

    def test_switch_refuses_missing_inputs_even_with_old_database_settings(self):
        for name in self.secrets:
            with self.subTest(name=name), self.assertRaises(subprocess.CalledProcessError):
                render(source=self.manifest, project=None, **{**self.secrets, name: ""})
