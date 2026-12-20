"""Rehearse a trusted, offline local test against disposable PostgreSQL fixtures.

    python scripts/test_isolation.py --db-image "$DB_IMAGE" -- python -m unittest discover -s tests/integration -v
    python scripts/test_isolation.py --db-image "$DB_IMAGE" --restore-drill

--restore-drill runs the fixed integration suite, then pg_dump and pg_restore
inside separate disposable clusters. The custom-format archive stays in memory.
No existing database, backup file or destination can be passed in.

Requires asyncpg and the reviewed prebuilt image ID on the local engine. The test
process runs directly on the development machine. Keep it offline with
provider doubles. No application services, host ports or existing DBs are used.
--fixture-only allows correctness tests on rootless engines without delegated
cgroups. It never certifies resource isolation, even when the tests pass.
"""
from __future__ import annotations

import argparse
import asyncio
from contextlib import AsyncExitStack, ExitStack, contextmanager
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import time

import asyncpg

ROOT = Path(__file__).resolve().parents[1]
SOCKET = Path("/var/run/docker.sock")
ROLES = ("gospel_builder", "gospel_api", "gospel_worker")
LABEL = "app.gospellens.rehearsal"
PERIOD = 0.1
MIN_SAMPLES = 20
MAX_SECONDS = 300
P95_MS = 100
MEMORY = 768 * 1024**2
PIDS = 64
DB_AND_WAL_MIB = 400
MAX_CLIENTS = 15  # Includes the observer. Preserve three recovery connections.
DOCKER_KEYS = ("DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def docker(*args, env=None, binary=False, payload=None):
    clean = {k: v for k, v in os.environ.items() if k not in DOCKER_KEYS}
    # Never echo docker inspect output or put credentials on the command line.
    result = subprocess.run(
        ["docker", f"--host=unix://{SOCKET}", *args], env={**clean, **(env or {})},
        check=True, capture_output=True, text=not binary, input=payload, timeout=40,
    )
    return result.stdout if binary else result.stdout.strip()


def preflight(fixture_only, image=""):
    forbidden = (*DOCKER_KEYS, "COMPOSE_FILE", "COMPOSE_PROJECT_NAME", "DATABASE_URL",
                 "API_DATABASE_URL", "WORKER_DATABASE_URL", "PGHOST", "PGSERVICE")
    require(not any(os.environ.get(k) for k in forbidden), "Clear inherited Docker/DB settings")
    require(not (ROOT / ".env").exists(), "Use a clean checkout without .env")
    require(SOCKET.is_socket(), "Local Docker socket is unavailable")
    info = json.loads(docker("info", "--format", "{{json .}}"))
    if not fixture_only:
        # Docker 29 reports CpuCfsQuota. Older clients use CPUCfsQuota.
        # Missing, conflicting or non-boolean capabilities must still fail closed.
        quota_flags = [info[k] for k in ("CpuCfsQuota", "CPUCfsQuota") if k in info]
        require(quota_flags and all(flag is True for flag in quota_flags)
                and info.get("MemoryLimit") is True and info.get("PidsLimit") is True
                and info.get("CgroupVersion") == "2" and info.get("CgroupDriver") in ("systemd", "cgroupfs"),
                "Enforced cgroup v2 CPU, memory and PID limits unavailable. "
                "Only --fixture-only correctness tests are possible here.")
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", image), "Use the full reviewed local database image ID")
    require(docker("image", "inspect", image, "--format", "{{.Id}}") == image,
            "Database image identity mismatch")
    print(f"Engine {info['ServerVersion']}, cgroup driver {info['CgroupDriver']}. "
          f"Requested per DB: 1 CPU, {MEMORY >> 20} MiB, {PIDS} PIDs. "
          f"Candidate budget: {DB_AND_WAL_MIB} MiB DB + WAL, {MAX_CLIENTS} connections. "
          f"Neighbor budget: p95 <= {P95_MS}ms, 0 errors/restarts, "
          f">= {MIN_SAMPLES} samples/phase every {PERIOD}s, {MAX_SECONDS}s test limit.", flush=True)
    if fixture_only:
        print("FIXTURES ONLY. Container resource isolation unverified. Release remains blocked.", flush=True)
    return {"version": info["ServerVersion"], "cgroup_driver": info["CgroupDriver"]}


class Fixture:
    def __init__(self, base: Path, run: str, kind: str, image: str):
        self.image = image
        self.db = f"gospel_{kind}_{run}"
        self.socket = base / kind
        self.password = secrets.token_hex(18)
        self.id = None
        self.run = run
        self.core = min(os.sched_getaffinity(0))

    def inspect(self):
        data = json.loads(docker("inspect", "--type=container", self.id))[0]
        require(data["Id"] == self.id and data["Config"]["Labels"].get(LABEL) == self.run,
                "Container ownership changed")
        return data

    @contextmanager
    def start(self):
        # The parent directory is private. The container's unprivileged user
        # must be able to create a Unix socket in this otherwise empty directory.
        self.socket.mkdir()
        self.socket.chmod(0o777)
        self.id = docker(
            "run", "--detach", "--rm", "--pull=never", "--name", self.db,
            "--label", f"{LABEL}={self.run}", "--network=none", "--read-only",
            "--user=postgres", "--cap-drop=ALL", "--security-opt=no-new-privileges:true",
            "--memory", str(MEMORY), "--cpus=1", "--pids-limit", str(PIDS),
            "--ulimit=nofile=256:256", "--ulimit=core=0", "--ulimit=nproc=128:128",
            "--log-driver=local", "--log-opt=max-size=1m", "--log-opt=max-file=2",
            "--tmpfs=/var/lib/postgresql/data:rw,nosuid,nodev,noexec,size=512M,uid=999,gid=999,mode=0700",
            "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=8M",
            "--mount", f"type=bind,source={self.socket},target=/var/run/postgresql",
            "--env=POSTGRES_PASSWORD", f"--env=POSTGRES_DB={self.db}",
            "--env=POSTGRES_INITDB_ARGS=--auth-local=scram-sha-256 --auth-host=scram-sha-256",
            "--entrypoint=/usr/bin/prlimit", self.image, "--as=536870912:536870912", "--",
            "taskset", "--cpu-list", str(self.core), "docker-entrypoint.sh", "postgres",
            "-c", "listen_addresses=", "-c", "max_wal_size=128MB", "-c", "min_wal_size=32MB",
            "-c", "max_connections=18", "-c", "shared_buffers=32MB", "-c", "work_mem=2MB",
            "-c", "max_worker_processes=2", "-c", "max_parallel_workers=0",
            "-c", "temp_file_limit=64MB", "-c", "log_min_error_statement=panic",
            env={"POSTGRES_PASSWORD": self.password},
        )
        require(re.fullmatch(r"[a-f0-9]{64}", self.id), "Unexpected container ID")
        try:
            yield self
        finally:
            self.inspect()
            docker("stop", "--time=5", self.id)
            for _ in range(50):
                if not docker("ps", "--all", "--quiet", "--filter", f"id={self.id}"):
                    break
                time.sleep(.1)
            else:
                raise RuntimeError("Disposable container cleanup failed")

    def verify(self, fixture_only):
        data = self.inspect()
        cfg, host, state = data["Config"], data["HostConfig"], data["State"]
        mounts = data["Mounts"]
        require(data["Image"] == self.image, "Unexpected running database image")
        require(state["Running"] and not state["OOMKilled"] and data["RestartCount"] == 0,
                "Rehearsal database restarted or unavailable")
        require(cfg["User"] == "postgres" and not host["Privileged"] and host["ReadonlyRootfs"]
                and host["NetworkMode"] == "none" and not host["PortBindings"]
                and host["CapDrop"] == ["ALL"] and "no-new-privileges:true" in host["SecurityOpt"]
                and host["LogConfig"]["Config"].get("max-size") == "1m",
                "Unsafe container settings")
        require([(m["Source"], m["Destination"]) for m in mounts if m["Type"] != "tmpfs"]
                == [(str(self.socket), "/var/run/postgresql")], "Unexpected mount")
        # Process guards supplement but cannot replace per-container cgroups.
        limits = docker("exec", self.id, "cat", "/proc/1/status", "/proc/1/limits")
        require(re.search(rf"(?m)^Cpus_allowed_list:\s+{self.core}$", limits)
                and re.search(r"Max address space\s+536870912\s+536870912", limits),
                "Missing per-process safeguards")
        if not fixture_only:
            cpu, mem, pids = docker("exec", self.id, "cat", "/sys/fs/cgroup/cpu.max",
                                   "/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/pids.max").splitlines()
            quota, period = cpu.split()
            require(quota != "max" and 0 < int(quota) <= int(period) and mem == str(MEMORY)
                    and pids == str(PIDS), "Missing effective cgroup bounds")

    async def connect(self, user="postgres", password=None):
        return await asyncpg.connect(host=str(self.socket), database=self.db, user=user,
                                     password=password or self.password, ssl=False,
                                     timeout=2, command_timeout=2)

    async def ready(self):
        for _ in range(60):
            try:
                # The final postmaster takes over PID 1 after initdb stops its temporary server.
                if docker("exec", self.id, "cat", "/proc/1/comm") == "postgres":
                    return await self.connect()
            except (OSError, asyncpg.CannotConnectNowError):
                pass
            await asyncio.sleep(.2)
        raise RuntimeError("Database startup timed out")


async def bootstrap(db, conn, others):
    marker = "gospel-lens-local:" + db.run
    await conn.execute(f"""
        CREATE EXTENSION vector;
        CREATE EXTENSION pgcrypto;
        REVOKE ALL ON DATABASE postgres, template1, {db.db} FROM PUBLIC;
        REVOKE ALL ON SCHEMA public FROM PUBLIC;
        COMMENT ON DATABASE {db.db} IS '{marker}';
    """)
    db.postgres_version = await conn.fetchval("SHOW server_version")
    db.vector_version = await conn.fetchval("SELECT extversion FROM pg_extension WHERE extname='vector'")
    require(db.postgres_version.startswith("16.") and db.vector_version == "1.0.0",
            "Wrong PostgreSQL or pgvector version")
    require(await conn.fetchval("SELECT '[1,2]'::vector <-> '[4,6]'::vector") == 5,
            "Unexpected pgvector distance")
    env = {"CANDIDATE_DATABASE": db.db, "CANDIDATE_MARKER": marker}
    keys = ("DATABASE_URL", "API_DATABASE_URL", "WORKER_DATABASE_URL")
    passwords = {role: secrets.token_hex(18) for role in ROLES}
    db.builder_password = passwords["gospel_builder"]
    for key, (user, password) in zip(keys, passwords.items(), strict=True):
        await conn.execute(f"CREATE ROLE {user} LOGIN PASSWORD '{password}'")
        env[key] = f"postgresql+asyncpg://{user}:{password}@/{db.db}?host={db.socket}"
    await conn.execute(f"""
        ALTER DATABASE {db.db} OWNER TO gospel_builder;
        ALTER SCHEMA public OWNER TO gospel_builder;
        GRANT CONNECT ON DATABASE {db.db} TO gospel_api, gospel_worker;
        GRANT USAGE ON SCHEMA public TO gospel_api, gospel_worker;
    """)
    for user, password in passwords.items():
        client = await db.connect(user, password)
        try:
            privileges = await client.fetchrow("""
                SELECT has_schema_privilege('public','CREATE') AS ddl,
                       rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication AS elevated,
                       EXISTS (SELECT FROM pg_database WHERE datname <> current_database()
                               AND datallowconn AND has_database_privilege(datname, 'CONNECT')) AS other
                FROM pg_roles WHERE rolname=current_user
            """)
            require(tuple(privileges) == (user == "gospel_builder", False, False),
                    "Unexpected fixture permissions")
        finally:
            await client.close()
        for other in others:
            try:
                leaked = await other.connect(user, password)
            except asyncpg.InvalidPasswordError:
                continue
            await leaked.close()
            raise RuntimeError("Candidate credentials accepted outside candidate")
    return env


async def observe(conn):
    start = time.monotonic()
    rows = await conn.fetch("SELECT label, body FROM sentinel ORDER BY label")
    elapsed = (time.monotonic() - start) * 1000
    return hashlib.sha256(repr([tuple(r) for r in rows]).encode()).hexdigest(), elapsed


TABLES = {
    "corpus", "source_texts", "text_embeddings", "map_points", "daily_entries",
    "daily_supplements", "daily_selection_history", "provider_attempts",
}


async def snapshot(conn, fixture, *, empty=False):
    """Fingerprint all fields including vectors, notes, IDs and timestamps."""
    valid = await conn.fetchval("""
        SELECT current_database()=$1 AND inet_server_addr() IS NULL
           AND shobj_description(oid, 'pg_database')=$2
        FROM pg_database WHERE datname=current_database()
    """, fixture.db, "gospel-lens-local:" + fixture.run)
    require(valid, "Wrong fixture identity")
    tables = await conn.fetch("SELECT tablename FROM pg_tables WHERE schemaname='public'")
    require({row[0] for row in tables} == (set() if empty else TABLES), "Unexpected fixture schema")
    if empty:
        return
    require(await conn.fetchval("SELECT synthetic AND ready FROM public.corpus WHERE id=1"),
            "A complete synthetic fixture is required")
    result = {}
    for table in sorted(TABLES):
        digest = hashlib.sha256()

        async def consume(block):
            digest.update(block)

        # All eight tables have a single unique primary key in their first column.
        status = await conn.copy_from_query(f"SELECT * FROM public.{table} ORDER BY 1",
                                            output=consume, format="binary")
        result[table] = {"rows": int(status.split()[1]), "sha256": digest.hexdigest()}
    return result


async def transfer(source, target, report):
    require(source.id != target.id and source.run != target.run and source.socket != target.socket,
            "Restore requires an independent disposable cluster")
    source.inspect()
    target.inspect()
    async with AsyncExitStack() as stack:
        src = await source.connect()
        stack.push_async_callback(src.close)
        dst = await target.connect()
        stack.push_async_callback(dst.close)
        before = await snapshot(src, source)
        await snapshot(dst, target, empty=True)

        def archive(fixture, program, *flags, payload=None):
            return docker("exec", "--interactive", "--env=PGPASSWORD", fixture.id, program,
                          "--host=/var/run/postgresql", "--username=gospel_builder", "--no-password",
                          "--dbname", fixture.db, *flags, env={"PGPASSWORD": fixture.builder_password},
                          binary=True, payload=payload)

        # Only the fresh synthetic application schema is dumped. The target gets
        # new passwords, roles, extensions and database-level grants via bootstrap.
        data = await asyncio.to_thread(archive, source, "pg_dump", "--schema=public", "--format=custom")
        require(data.startswith(b"PGDMP") and len(data) <= 64 * 1024**2, "Invalid synthetic backup")
        # Filter the restore too, so it leaves the pre-provisioned public schema
        # and its owners intact rather than attempting to create it a second time.
        await asyncio.to_thread(archive, target, "pg_restore", "--schema=public",
                                "--single-transaction", "--exit-on-error", payload=data)
        require(before == await snapshot(dst, target), "Restored contents differ from backup source")
        require(before == await snapshot(src, source), "Source changed during backup or restore")
        report.update(archive_bytes=len(data), archive_sha256=hashlib.sha256(data).hexdigest(),
                      matching_binary_copy=before)


async def exercise(command, env, observers, candidate, *, restore=None, metrics=None):
    fingerprints = [(await observe(c))[0] for c in observers]
    print("Legacy and neighbor fingerprints:", *fingerprints, flush=True)

    async def measure(phase, active=lambda: False):
        samples = []
        peak_clients = peak_mib = 0
        start = time.monotonic()
        while len(samples) < MIN_SAMPLES or active():
            require(time.monotonic() - start < MAX_SECONDS, "Local rehearsal timed out")
            for idx, conn in enumerate(observers):
                digest, ms = await observe(conn)
                require(fingerprints[idx] == digest, "Synthetic fixture changed")
            if len(samples) % 5 == 0:
                clients, data_bytes = await candidate.fetchrow("""
                    SELECT (SELECT count(*) FROM pg_stat_activity WHERE backend_type='client backend'),
                           pg_database_size(current_database()) + (SELECT sum(size) FROM pg_ls_waldir())
                """)
                peak_clients = max(peak_clients, clients)
                peak_mib = max(peak_mib, math.ceil(data_bytes / 1024**2))
                require(peak_clients <= MAX_CLIENTS and peak_mib <= DB_AND_WAL_MIB,
                        "Candidate storage or connection budget exceeded")
            samples.append(ms)  # neighbor is the last observer
            p95 = sorted(samples)[math.ceil(len(samples) * .95) - 1]
            require(p95 <= P95_MS, "Neighbor latency budget exceeded")
            await asyncio.sleep(PERIOD)
        if metrics is not None:
            metrics[phase] = dict(neighbor_samples=len(samples), neighbor_p95_ms=round(p95, 2),
                                  peak_clients=peak_clients, peak_db_wal_mib=peak_mib)
        print(f"{phase}: neighbor samples={len(samples)}, p95_ms={p95:.2f}, "
              "errors=0, both fingerprints unchanged. "
              f"Sampled candidate peaks: {peak_clients} clients, {peak_mib} MiB DB + WAL.", flush=True)

    await measure("before")
    if restore:
        async with asyncio.TaskGroup() as group:
            job = group.create_task(transfer(*restore))
            await measure("backup_restore", lambda: not job.done())
    child = subprocess.Popen(command, env=env, cwd=ROOT, start_new_session=True)
    try:
        await measure("during", lambda: child.poll() is None)
    finally:
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGTERM)
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
    await measure("after")
    return child.returncode


async def run(args):
    engine = preflight(args.fixture_only, args.db_image)
    with tempfile.TemporaryDirectory(prefix="gl-", dir=args.scratch) as root, ExitStack() as stack:
        base = Path(root).resolve()
        run_id = secrets.token_hex(8)
        fixtures = [Fixture(base, run_id, kind, args.db_image) for kind in ("candidate", "legacy", "neighbor")]
        for db in fixtures:
            stack.enter_context(db.start())
        async with AsyncExitStack() as clients:
            connections = []
            for db in fixtures:
                conn = await db.ready()
                clients.push_async_callback(conn.close)
                db.verify(args.fixture_only)
                connections.append(conn)
                require(await conn.fetchval("SELECT current_database()") == db.db,
                        "Wrong disposable target")
            candidate, legacy, neighbor = connections
            for conn, count in ((legacy, 57), (neighbor, 1)):
                await conn.execute("CREATE TABLE sentinel(label int PRIMARY KEY, body text)")
                await conn.execute("""
                    INSERT INTO sentinel SELECT 2*i-1, 'Synthetic saying ' || (2*i)
                    FROM generate_series(1, $1::int) i
                """, count)
                await conn.execute("SET default_transaction_read_only = on")
            env = await bootstrap(fixtures[0], candidate, fixtures[1:])
            env.update(PATH=os.environ["PATH"], HOME=str(base), PYTHONPATH=str(ROOT / "apps/api"),
                       APP_ENV="test", PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1",
                       OPENBLAS_NUM_THREADS="1", NUMBA_NUM_THREADS="1", NUMBA_CACHE_DIR=str(base / "jit"))
            for key in ("TEST_WEB_PATH", "TEST_THOMAS_PATH"):
                if key in os.environ:
                    env[key] = str(Path(os.environ[key]).resolve(strict=True))
            command = args.command[1:]
            report = dict(synthetic=True, fixture_only=args.fixture_only, image=args.db_image,
                          postgres=fixtures[0].postgres_version, pgvector=fixtures[0].vector_version,
                          build={}, restore={}, release_ready=False)
            if args.restore_drill:
                command = [sys.executable, "-m", "unittest", "discover", "-s", "tests/integration",
                           "-p", "test_candidate.py", "-v"]
                env["TEST_DRILL_STAGE"] = "source"
            result = await exercise(command, env, (legacy, neighbor), candidate, metrics=report["build"])
            if args.restore_drill and result == 0:
                # The destination has no connection to the source network, data
                # directory or roles. Never restore over the source or a sentinel.
                folder = base / "restore"
                folder.mkdir(mode=0o700)
                target = Fixture(folder, secrets.token_hex(8), "candidate", args.db_image)
                stack.enter_context(target.start())
                target_conn = await target.ready()
                clients.push_async_callback(target_conn.close)
                target.verify(args.fixture_only)
                restored_env = await bootstrap(target, target_conn, fixtures)
                fixtures.append(target)
                result = await exercise(command, {**env, **restored_env, "TEST_DRILL_STAGE": "restored"},
                                        (legacy, neighbor), target_conn,
                                        restore=(fixtures[0], target, report), metrics=report["restore"])
            for db in fixtures:
                db.verify(args.fixture_only)
            print("Fixture restarts=0, OOM kills=0. Cross-fixture authentication denied.", flush=True)
    if args.restore_drill and result == 0:
        report.update(
            finished_at=datetime.now(timezone.utc).isoformat(timespec="seconds"), docker=engine,
            scope="Local synthetic schema backup only. No live archive, volume or shared-host measurement.",
            backup="pg_dump --schema=public --format=custom",
            restore_mode="pg_restore --schema=public --single-transaction --exit-on-error",
            synthetic_source_unchanged=True, sentinel_fingerprints_unchanged=True, resources_removed=True,
            expected_http_status={"test_ready": 200, "production_ready": 503, "after_map_deletion": 503},
            script_sha256={str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                           for path in (Path(__file__).resolve(), ROOT / "tests/integration/test_candidate.py")},
        )
        print("RESTORE_EVIDENCE", json.dumps(report, sort_keys=True), flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db-image", required=True, help="Full approved local image ID, sha256:…")
    parser.add_argument("--fixture-only", action="store_true")
    parser.add_argument("--restore-drill", action="store_true", help="Run the fixed synthetic backup/restore test")
    parser.add_argument("--scratch", type=Path, help="Private temporary parent for Unix sockets")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.restore_drill and args.command:
        parser.error("--restore-drill does not accept a command")
    if not args.restore_drill and (args.command[:1] != ["--"] or len(args.command) < 2):
        parser.error("Provide -- followed by a trusted local test command")
    try:
        sys.exit(asyncio.run(run(args)))
    except (RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
