"""Runtime access only. Schema provisioning is an explicit, offline operation."""
from __future__ import annotations

from fastapi import Request
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from .models import Corpus
from .settings import settings

SCHEMA_VERSION = 1
TOTAL = 3778 + 792 + 114


class NotReady(RuntimeError):
    pass


def make_engine(url: str):
    if not url.startswith("postgresql+asyncpg://"):
        raise ValueError("An explicit PostgreSQL asyncpg URL is required")
    return create_async_engine(
        url, pool_size=3, max_overflow=0, pool_timeout=3, pool_pre_ping=True, hide_parameters=True,
        connect_args={"timeout": 5, "command_timeout": 12, "server_settings": {
            "statement_timeout": "10000", "lock_timeout": "2000",
            "idle_in_transaction_session_timeout": "15000", "search_path": "pg_catalog,public",
        }},
    )


engine = make_engine(settings.database_url) if settings.database_url else None
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def ready_revision(session, *, lock=False):
    if settings.maintenance:
        raise NotReady
    stmt = select(Corpus.revision).where(
        Corpus.id == 1, Corpus.schema_version == SCHEMA_VERSION, Corpus.ready.is_(True),
        Corpus.source_count == TOTAL, Corpus.model == settings.openrouter_embed_model,
        Corpus.dimensions == settings.openrouter_embed_dimensions, Corpus.version == settings.embedding_version,
    )
    if settings.app_env != "test":
        stmt = stmt.where(Corpus.synthetic.is_(False))
    if lock:
        # Paired with the invalidation triggers. Held only during the final checks.
        await session.execute(text("SELECT pg_advisory_xact_lock_shared(75610, 1)"))
    revision = await session.scalar(stmt)
    if revision is None:
        raise NotReady
    return revision


async def validate_runtime(role: str):
    if not engine:
        raise NotReady("DATABASE_URL required")
    url = engine.url
    if settings.app_env == "production" and (
        url.username != role or not url.database or not url.host or not url.password
        or url.password.lower().startswith(("change", "replace", "example"))
    ):
        raise NotReady("An explicit service-specific production database is required")
    if role == "gospel_api":
        if settings.app_env == "production" and (not settings.origins or "testserver" in settings.hosts):
            raise NotReady("Exact production host and HTTPS origin required")
        if settings.app_env == "production" and settings.provider_enabled and not settings.proxies:
            raise NotReady("An explicit final proxy address is required")
        if settings.provider_enabled and (len(settings.client_hash_key) < 32
                                          or settings.client_hash_key.lower().startswith(("change", "replace"))):
            raise NotReady("An independent client hashing secret is required")
    async with AsyncSessionLocal() as session:
        restricted = await session.scalar(text("""
            SELECT current_user = :role AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
               AND NOT has_schema_privilege('public','CREATE')
               AND NOT has_database_privilege(current_database(), 'CREATE')
               AND NOT EXISTS (SELECT FROM pg_database other WHERE other.datallowconn
                   AND other.datname <> current_database() AND has_database_privilege(other.oid, 'CONNECT'))
               AND NOT has_table_privilege('corpus', 'INSERT,UPDATE,DELETE,TRUNCATE')
               AND NOT has_table_privilege('source_texts', 'INSERT,UPDATE,DELETE,TRUNCATE')
               AND NOT has_table_privilege('text_embeddings', 'INSERT,UPDATE,DELETE,TRUNCATE')
               AND NOT has_table_privilege('map_points', 'INSERT,UPDATE,DELETE,TRUNCATE')
            FROM pg_roles WHERE rolname=current_user
        """), {"role": role})
        if not restricted:
            raise NotReady("Runtime role failed isolation checks")


async def get_session(request: Request):
    async with AsyncSessionLocal() as session:
        if request.method in ("GET", "HEAD"):
            # Read both the manifest and content from one consistent, read-only snapshot.
            await session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        await ready_revision(session)
        yield session
