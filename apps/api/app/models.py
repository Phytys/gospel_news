from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, List, Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text as sql_text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class SourceText(Base):
    __tablename__ = "source_texts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tradition: Mapped[str] = mapped_column(String(16), index=True)  # canonical | thomas
    chunk_type: Mapped[str] = mapped_column(String(16), index=True)  # verse | passage | saying
    book: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    chapter_start: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    verse_start: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    chapter_end: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    verse_end: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    saying_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    ref_label: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    title: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    plain_gloss: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    theme_tags: Mapped[List[Any]] = mapped_column(JSONB, server_default=sql_text("'[]'::jsonb"))
    source_translation: Mapped[str] = mapped_column(String(128), nullable=False)
    sort_key: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sql_text("now()"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_text("now()"), onupdate=sql_text("now()")
    )

    embeddings: Mapped[List["TextEmbedding"]] = relationship(back_populates="source_text", cascade="all, delete-orphan")
    map_points: Mapped[List["MapPoint"]] = relationship(back_populates="source_text", cascade="all, delete-orphan")


class TextEmbedding(Base):
    __tablename__ = "text_embeddings"
    __table_args__ = (
        UniqueConstraint(
            "source_text_id",
            "embedding_model",
            "embedding_dim",
            "embedding_version",
            name="uq_text_embedding_model_version",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_text_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("source_texts.id", ondelete="CASCADE"), index=True
    )
    embedding_model: Mapped[str] = mapped_column(String(128), nullable=False)
    embedding_dim: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding_version: Mapped[str] = mapped_column(String(64), nullable=False)
    input_sha256: Mapped[str] = mapped_column(String(64))
    embedding: Mapped[List[float]] = mapped_column(Vector, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sql_text("now()"))

    source_text: Mapped["SourceText"] = relationship(back_populates="embeddings")


class MapPoint(Base):
    __tablename__ = "map_points"
    __table_args__ = (UniqueConstraint("source_text_id", "projection_name", name="uq_map_point_projection"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_text_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("source_texts.id", ondelete="CASCADE"), index=True
    )
    projection_name: Mapped[str] = mapped_column(String(64), nullable=False, default="umap_v1")
    x: Mapped[float] = mapped_column(Numeric(20, 10), nullable=False)
    y: Mapped[float] = mapped_column(Numeric(20, 10), nullable=False)
    cluster_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    cluster_label: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sql_text("now()"))

    source_text: Mapped["SourceText"] = relationship(back_populates="map_points")


class DailyEntry(Base):
    __tablename__ = "daily_entries"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entry_date: Mapped[date] = mapped_column(Date, unique=True, nullable=False, index=True)
    theme_label: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    canonical_source_text_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("source_texts.id"))
    thomas_source_text_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("source_texts.id"))
    daily_rationale_text: Mapped[str] = mapped_column(Text, nullable=False)
    interpretation_text: Mapped[str] = mapped_column(Text, nullable=False)
    plain_reading_text: Mapped[str] = mapped_column(Text, nullable=False)
    deeper_reading_text: Mapped[str] = mapped_column(Text, nullable=False)
    why_matched_text: Mapped[str] = mapped_column(Text, nullable=False)
    tension_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reflection_questions: Mapped[List[Any]] = mapped_column(JSONB, nullable=False)
    generation_model: Mapped[str] = mapped_column(String(128), nullable=False)
    generation_prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sql_text("now()"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_text("now()"), onupdate=sql_text("now()")
    )


class DailySupplement(Base):
    """Additive side table so existing daily_entries need no destructive migration."""

    __tablename__ = "daily_supplements"

    daily_entry_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("daily_entries.id", ondelete="CASCADE"), primary_key=True
    )
    practical_step_en: Mapped[Optional[str]] = mapped_column(Text)
    notes_sv: Mapped[dict] = mapped_column(JSONB)
    generation_model: Mapped[str] = mapped_column(String(128))
    generation_prompt_version: Mapped[str] = mapped_column(String(64))


class DailyHistoryAntiRepeat(Base):
    """Tracks recent daily selections for anti-repetition (simplified: dates + ids)."""

    __tablename__ = "daily_selection_history"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    entry_date: Mapped[date] = mapped_column(Date, index=True)
    canonical_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    thomas_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=sql_text("now()"))


class Corpus(Base):
    """One verified, immutable source set per database."""
    __tablename__ = "corpus"
    __table_args__ = (CheckConstraint("id = 1"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    schema_version: Mapped[int] = mapped_column(Integer)
    revision: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(128))
    dimensions: Mapped[int] = mapped_column(Integer)
    version: Mapped[str] = mapped_column(String(64))
    source_count: Mapped[int] = mapped_column(Integer)
    synthetic: Mapped[bool] = mapped_column(Boolean)
    ready: Mapped[bool] = mapped_column(Boolean, default=False)


class ProviderAttempt(Base):
    """Bounded admission ledger. Contains no question, answer, passage or raw IP."""
    __tablename__ = "provider_attempts"
    __table_args__ = (CheckConstraint("calls > 0 AND cents > 0"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    started: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    finished: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    success: Mapped[bool] = mapped_column(Boolean, default=False)
    calls: Mapped[int] = mapped_column(Integer)
    cents: Mapped[int] = mapped_column(Integer)
    client: Mapped[Optional[str]] = mapped_column(String(64))
    daily_date: Mapped[Optional[date]] = mapped_column(Date)
