"""Explicit offline build for one empty, independently marked local database.

No downloads, model credentials, schema reset, or mutation of an existing corpus.
Use docs/CANDIDATE.md for prerequisites and the isolated integration rehearsal.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import fcntl
import os
import json
import math
from pathlib import Path
import re
import uuid

import numpy as np
from sqlalchemy import func, insert, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from .db import SCHEMA_VERSION, TOTAL, make_engine
from .embeddings import validate_vector
from .ingest_pipeline import (
    SOURCE_THOMAS, SOURCE_WEB, THOMAS_SHA256, WEB_SHA256, load_sources, validate_thomas_rows,
)
from .models import Base, Corpus, MapPoint, SourceText, TextEmbedding
from .readings import reading
from .services.umap_rebuild import build_map
from .settings import settings

FIXTURE_MODEL = "fixture/lexical-hash-v1"
FIXTURE_DIMS = 128


@dataclass(frozen=True)
class Target:
    name: str
    marker: str

    def validate(self, url):
        dsn = make_url(url)
        folder = dsn.query.get("host")
        if (not re.fullmatch(r"gospel_candidate_[a-f0-9]{16}", self.name)
                or self.marker != "gospel-lens-local:" + self.name.removeprefix("gospel_candidate_")
                or dsn.database != self.name or dsn.username != "gospel_builder"
                or dsn.host or dsn.port or set(dsn.query) != {"host"}
                or not isinstance(folder, str) or not Path(folder).is_absolute()
                or not (Path(folder) / ".s.PGSQL.5432").is_socket()):
            raise ValueError("An explicit, independently marked local target is required")

    async def inspect(self, connection):
        valid = await connection.scalar(text("""
            SELECT current_database()=:name AND current_user='gospel_builder'
             AND pg_get_userbyid(datdba)=current_user AND inet_server_addr() IS NULL
             AND shobj_description(d.oid, 'pg_database')=:marker
             AND current_setting('server_version_num')::int BETWEEN 160000 AND 169999
             AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
             AND (SELECT count(*) FROM pg_extension WHERE extname IN ('vector','pgcrypto')
                  AND extnamespace='public'::regnamespace)=2
             AND NOT EXISTS (
                 SELECT FROM pg_proc p WHERE p.pronamespace='public'::regnamespace
                   AND p.proname <> 'invalidate_corpus'
                   AND NOT EXISTS (SELECT FROM pg_depend dep WHERE dep.objid=p.oid
                       AND dep.classid='pg_proc'::regclass AND dep.deptype='e')
             )
             AND (SELECT nspowner=datdba FROM pg_namespace WHERE nspname='public')
             AND NOT EXISTS (SELECT FROM pg_database other WHERE other.datallowconn
                 AND other.datname <> current_database() AND has_database_privilege(other.oid,'CONNECT'))
             AND (SELECT count(*) FROM pg_roles WHERE rolname IN ('gospel_api','gospel_worker')
                 AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
                 AND NOT has_schema_privilege(rolname,'public','CREATE'))=2
            FROM pg_database d JOIN pg_roles ON rolname=current_user WHERE d.datname=current_database()
        """), {"name": self.name, "marker": self.marker})
        if not valid:
            raise ValueError("Target identity, permissions or extensions do not match")
        tables = set((await connection.scalars(text("""
            SELECT relname FROM pg_class WHERE relnamespace='public'::regnamespace
              AND relkind IN ('r','p','v','m','S','f')
        """))).all())
        if tables and tables != set(Base.metadata.tables):
            raise ValueError("Refusing a populated or partial schema")
        return bool(tables)


def source_records(web, thomas):
    rows = []
    for book, label, body, meta, kind in load_sources(web, thomas):
        tradition = "thomas" if kind == "saying" else "canonical"
        key = f"{tradition}/{book}/{label}"
        values = {k: v for k, v in meta.items() if k not in ("book_code", "source_url")}
        # Never reuse an old random ID. A changed text also gets a new identity.
        uid = uuid.uuid5(uuid.NAMESPACE_URL, f"gospel-lens/v1/{kind}/{key}/{body}")
        rows.append(dict(id=uid, tradition=tradition, chunk_type=kind, book=book, ref_label=label,
                         text=body, is_active=True, sort_key=key,
                         source_translation=SOURCE_THOMAS if kind == "saying" else SOURCE_WEB,
                         chapter_start=values.get("chapter_start"), chapter_end=values.get("chapter_end"),
                         verse_start=values.get("verse_start"), verse_end=values.get("verse_end"),
                         title=values.get("title"), saying_number=values.get("saying_number")))
    if len(rows) != TOTAL or len({r["id"] for r in rows}) != TOTAL:
        raise ValueError("Invalid source identity set")
    return rows


def input_hash(row):
    return sha256(row["text"].encode()).hexdigest()


def fixture_vectors(rows):
    # Local, deterministic and explicitly ineligible for a production runtime.
    from sklearn.feature_extraction.text import HashingVectorizer
    transform = HashingVectorizer(n_features=FIXTURE_DIMS, alternate_sign=False, analyzer="char_wb",
                                  ngram_range=(3, 4), dtype=np.float32)
    return transform.transform(row["text"] for row in rows).toarray().tolist()


def imported_vectors(path, digest, rows, *, as_matrix=False):
    """Match an independently approved offline JSONL export by identity, never position."""
    if not re.fullmatch("[a-f0-9]{64}", digest) or settings.openrouter_embed_model.startswith("fixture/"):
        raise ValueError("Explicit vector approval required")
    pending = {str(r["id"]): (i, input_hash(r)) for i, r in enumerate(rows)}
    if len(pending) != len(rows) or len(rows) > TOTAL:
        raise ValueError("Invalid source identity set")
    dims = settings.openrouter_embed_dimensions
    # Evaluation uses float32 throughout. Keep only one JSON row of Python floats in memory.
    data = np.empty((len(rows), dims), dtype=np.float32) if as_matrix else [None] * len(rows)
    actual = sha256()
    with Path(path).open("rb") as stream:
        while line := stream.readline(256_001):
            if len(line) > 256_000 or not pending:
                raise ValueError("Oversize vector export")
            actual.update(line)
            entry = json.loads(line)
            target = pending.pop(entry["id"], None)
            if (target is None or target[1] != entry["input_sha256"]
                    or entry["model"] != settings.openrouter_embed_model
                    or entry["version"] != settings.embedding_version):
                raise ValueError("Unverified vector identity")
            data[target[0]] = validate_vector(entry["embedding"], dims)
    if actual.hexdigest() != digest or pending:
        raise ValueError("Incomplete or changed vector export")
    return data


async def verify(session, rows, revision, model, dims, synthetic):
    manifest = await session.get(Corpus, 1)
    if (not manifest or not manifest.ready or manifest.schema_version != SCHEMA_VERSION
            or manifest.revision != revision or manifest.source_count != TOTAL
            or manifest.synthetic != synthetic or manifest.model != model
            or manifest.dimensions != dims or manifest.version != settings.embedding_version):
        raise ValueError("Manifest is missing or incompatible")
    for table in (SourceText, TextEmbedding, MapPoint):
        if await session.scalar(select(func.count()).select_from(table)) != TOTAL:
            raise ValueError("Incorrect corpus coverage")
    expected = {r["id"]: r for r in rows}
    thomas = []
    coverage = Counter()
    result = await session.stream(select(SourceText, TextEmbedding, MapPoint)
                                  .join(TextEmbedding, TextEmbedding.source_text_id == SourceText.id)
                                  .join(MapPoint, MapPoint.source_text_id == SourceText.id)
                                  .execution_options(yield_per=100))
    async for source, vector, point in result:
        record = expected.pop(source.id, None)
        if record is None or any(getattr(source, key) != value for key, value in record.items()):
            raise ValueError("Stored source does not match the reviewed edition")
        if source.tradition == "thomas":
            thomas.append(source)
        if (vector.input_sha256 != input_hash(record) or vector.embedding_model != model
                or vector.embedding_dim != dims or vector.embedding_version != settings.embedding_version
                or point.projection_name != "umap_v1" or not all(map(math.isfinite, (point.x, point.y)))):
            raise ValueError("Invalid vector provenance or map point")
        validate_vector(list(vector.embedding), dims)
        coverage[(source.chunk_type, reading(source, "sv")["language"])] += 1
    if expected:
        raise ValueError("Missing associations")
    validate_thomas_rows(thomas)
    if coverage != {("verse", "sv"): 3764, ("verse", "en"): 14, ("passage", "sv"): 779,
                    ("passage", "en"): 13, ("saying", "en"): 114}:
        raise ValueError("Unexpected Swedish coverage")
    return dict(sources=TOTAL, thomas=len(thomas), vectors=TOTAL, points=TOTAL,
                swedish_passages=coverage["passage", "sv"], synthetic=synthetic, revision=revision)


async def secure_tables(connection):
    # Mark changed sources, vectors or map data unready even for owner-side edits.
    await connection.execute(text("""
        CREATE FUNCTION public.invalidate_corpus() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM pg_advisory_xact_lock(75610, 1);
            UPDATE public.corpus SET ready=false;
            RETURN NULL;
        END $$;
    """))
    for name in ("source_texts", "text_embeddings", "map_points"):
        await connection.execute(text(f"""
            CREATE TRIGGER invalidate BEFORE INSERT OR DELETE OR UPDATE OR TRUNCATE ON public.{name}
            FOR EACH STATEMENT EXECUTE FUNCTION public.invalidate_corpus()
        """))
    for sql in (
        "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC",
        "GRANT SELECT ON corpus,source_texts,text_embeddings,map_points,daily_entries,daily_supplements "
        "TO gospel_api,gospel_worker",
        "GRANT SELECT ON daily_selection_history TO gospel_worker",
        "GRANT INSERT ON daily_entries,daily_supplements,daily_selection_history TO gospel_worker",
        "GRANT SELECT, INSERT, UPDATE(finished,success), DELETE ON provider_attempts TO gospel_api,gospel_worker",
        "ALTER TABLE provider_attempts ENABLE ROW LEVEL SECURITY",
        "CREATE POLICY quota_read ON provider_attempts FOR SELECT USING (true)",
        "CREATE POLICY quota_write ON provider_attempts FOR INSERT WITH CHECK (true)",
        "CREATE POLICY quota_finish ON provider_attempts FOR UPDATE USING (finished IS NULL) WITH CHECK (finished IS NOT NULL)",
        "CREATE POLICY quota_expire ON provider_attempts FOR DELETE USING (started < now()-interval '24 hours')",
    ):
        await connection.execute(text(sql))


async def candidate(*, url, target, web, thomas, build=False, synthetic=False, vectors=None, digest=""):
    """Read-only by default. Never write an initialized schema, even on a repeat build."""
    target.validate(url)
    if synthetic and (settings.app_env != "test" or vectors or digest):
        raise ValueError("Fixture vectors are restricted to test mode")
    if not synthetic and (not vectors or not digest):
        raise ValueError("A pinned export is required")
    if not synthetic:
        from hashlib import file_digest
        if not Path(vectors).is_file() or Path(vectors).stat().st_size > 256_000 * TOTAL:
            raise ValueError("Invalid vector export")
        with Path(vectors).open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("Vector file digest does not match approval")
    rows = source_records(web, thomas)
    model = FIXTURE_MODEL if synthetic else settings.openrouter_embed_model
    dims = FIXTURE_DIMS if synthetic else settings.openrouter_embed_dimensions
    revision = sha256(json.dumps([SCHEMA_VERSION, WEB_SHA256, THOMAS_SHA256, model, dims,
                                  settings.embedding_version, digest, "umap_v1"]).encode()).hexdigest()
    engine = make_engine(url)
    # The disposable target has its own private socket directory. Serialise
    # local builders before projection without holding a DB session open.
    socket_dir = os.open(make_url(url).query["host"], os.O_RDONLY | os.O_DIRECTORY)
    try:
        if build:
            fcntl.flock(socket_dir, fcntl.LOCK_EX | fcntl.LOCK_NB)
        async with engine.begin() as conn:
            await conn.execute(text("SET TRANSACTION READ ONLY"))
            exists = await target.inspect(conn)
            if exists:
                async with AsyncSession(conn) as session:
                    return await verify(session, rows, revision, model, dims, synthetic)
        if not build:
            raise ValueError("No complete corpus to verify")
        # No DB connection is held while doing CPU-intensive work.
        values = fixture_vectors(rows) if synthetic else imported_vectors(vectors, digest, rows)
        points = build_map(values)
        async with engine.begin() as conn:
            if not await conn.scalar(text("SELECT pg_try_advisory_xact_lock(75610, 1)")):
                raise ValueError("Another builder is active")
            if await target.inspect(conn):
                raise ValueError("Database is no longer empty")
            await conn.execute(text("SET LOCAL search_path TO public"))
            await conn.run_sync(Base.metadata.create_all, checkfirst=False)
            for start in range(0, TOTAL, 128):
                batch = rows[start:start+128]
                await conn.execute(insert(SourceText), batch)
                await conn.execute(insert(TextEmbedding), [
                    dict(source_text_id=r["id"], embedding_model=model, embedding_dim=dims,
                         embedding_version=settings.embedding_version, input_sha256=input_hash(r),
                         embedding=values[i]) for i, r in enumerate(batch, start)])
                await conn.execute(insert(MapPoint), [
                    dict(source_text_id=r["id"], projection_name="umap_v1", x=points[i][0], y=points[i][1])
                    for i, r in enumerate(batch, start)])
            await conn.execute(insert(Corpus).values(
                id=1, ready=True, revision=revision, model=model, dimensions=dims, synthetic=synthetic,
                schema_version=SCHEMA_VERSION, version=settings.embedding_version, source_count=TOTAL))
            await secure_tables(conn)
            async with AsyncSession(conn) as session:
                return await verify(session, rows, revision, model, dims, synthetic)
    finally:
        os.close(socket_dir)
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("database", "marker", "web", "thomas"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--vectors")
    parser.add_argument("--digest", default="")
    parser.add_argument("--synthetic", action="store_true")
    parser.add_argument("--build", action="store_true", help="Allow one atomic write to an empty local target")
    options = vars(parser.parse_args())
    target = Target(options.pop("database"), options.pop("marker"))
    try:
        print(json.dumps(asyncio.run(candidate(url=settings.database_url, target=target, **options))))
    except Exception as exc:
        raise SystemExit(f"Candidate rejected ({type(exc).__name__}). No reset performed.") from None


if __name__ == "__main__":
    main()
