"""Desired state and audit log (PostgreSQL in the cluster, SQLite in tests)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def now() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}


class ModelServer(Base):
    """Where models run: an Ollama server, vLLM deployments we manage, or an
    existing OpenAI-compatible server (for example a vLLM container on the host)."""

    __tablename__ = "model_servers"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    # ollama | vllm-managed | openai
    kind: Mapped[str] = mapped_column(String(20))
    url: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    models: Mapped[list[Model]] = relationship(back_populates="server", cascade="all, delete-orphan")


class Model(Base):
    """A model available on a server, by the name that server serves it under."""

    __tablename__ = "models"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=new_id)
    server_id: Mapped[str] = mapped_column(ForeignKey("model_servers.id"))
    # Ollama tag (qwen3:8b) or Hugging Face repo id (Qwen/Qwen3-8B)
    source: Mapped[str] = mapped_column(String(300))
    # Name the server answers to (Ollama tag, vLLM --served-model-name)
    served_name: Mapped[str] = mapped_column(String(300))
    # chat | embedding
    type: Mapped[str] = mapped_column(String(20), default="chat")
    # requested | deploying | pulling | ready | failed | stopped | removing
    status: Mapped[str] = mapped_column(String(20), default="ready")
    status_detail: Mapped[str] = mapped_column(Text, default="")
    # vLLM: gpu_memory_utilization, max_model_len, quantization, tool_parser, extra_args
    settings: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    server: Mapped[ModelServer] = relationship(back_populates="models")


class Alias(Base):
    """What agents ask for (agent-default, ...). Maps to one or more models
    (load balanced) and falls back to other aliases on failure."""

    __tablename__ = "aliases"
    name: Mapped[str] = mapped_column(String(100), primary_key=True)
    type: Mapped[str] = mapped_column(String(20), default="chat")
    description: Mapped[str] = mapped_column(Text, default="")
    model_ids: Mapped[list[Any]] = mapped_column(default=list)
    fallbacks: Mapped[list[Any]] = mapped_column(default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Agent(Base):
    """A published Studio flow and its own gateway key."""

    __tablename__ = "agents"
    flow_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(300))
    owner: Mapped[str] = mapped_column(String(200))
    owner_sub: Mapped[str] = mapped_column(String(200), default="")
    workspace: Mapped[str] = mapped_column(String(200), default="default")
    # published | retired
    status: Mapped[str] = mapped_column(String(20), default="published")
    key_alias: Mapped[str] = mapped_column(String(200), default="")
    # LiteLLM's hashed key id (what spend logs and /key/info use)
    key_token: Mapped[str] = mapped_column(String(200), default="")
    # The key itself, encrypted (the Loom Model component needs it at run time)
    key_encrypted: Mapped[str] = mapped_column(Text, default="")
    # A Studio API key for the agent's endpoint, encrypted (Loom Agent Call uses it)
    endpoint_key_encrypted: Mapped[str] = mapped_column(Text, default="")
    models: Mapped[list[Any]] = mapped_column(default=list)
    token_budget: Mapped[int] = mapped_column(Integer, default=0)
    budget_duration: Mapped[str] = mapped_column(String(20), default="30d")
    tpm_limit: Mapped[int] = mapped_column(Integer, default=0)
    rpm_limit: Mapped[int] = mapped_column(Integer, default=0)
    endpoint: Mapped[str] = mapped_column(String(500), default="")
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    actor: Mapped[str] = mapped_column(String(200))
    action: Mapped[str] = mapped_column(String(100))
    target: Mapped[str] = mapped_column(String(300), default="")
    # ok | failed
    outcome: Mapped[str] = mapped_column(String(20), default="ok")
    detail: Mapped[dict[str, Any]] = mapped_column(default=dict)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    flag: Mapped[bool] = mapped_column(Boolean, default=False)
    number: Mapped[float] = mapped_column(Float, default=0.0)


# ---------------------------------------------------------------------------
# Legal discovery: the system of record for prompts and responses
# ---------------------------------------------------------------------------


class PromptRecord(Base):
    """One model call through the gateway, as the gateway saw it.

    Append-only and hash-chained: content_sha256 covers the record's identity
    and content fields, and chain_sha256 = sha256(prev_chain_sha256 +
    content_sha256), in id order. Retention blanks the content of expired,
    unheld records (purged_at) but keeps the row and its hashes, so the chain
    still verifies after a purge."""

    __tablename__ = "prompt_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    record_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    request_id: Mapped[str] = mapped_column(String(200), default="", index=True)
    call_type: Mapped[str] = mapped_column(String(60), default="")
    # ok | failed
    status: Mapped[str] = mapped_column(String(20), default="ok")
    # Who: the person (Keycloak username) when known, and the key used
    user: Mapped[str] = mapped_column(String(200), default="", index=True)
    key_alias: Mapped[str] = mapped_column(String(200), default="", index=True)
    key_hash: Mapped[str] = mapped_column(String(200), default="", index=True)
    # Loom key record id: stays the same when a key is rotated
    loom_key_id: Mapped[str] = mapped_column(String(100), default="", index=True)
    key_owner_type: Mapped[str] = mapped_column(String(20), default="")
    # What: agent (Studio flow) and workspace
    agent_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    agent_name: Mapped[str] = mapped_column(String(300), default="")
    workspace: Mapped[str] = mapped_column(String(200), default="", index=True)
    session_id: Mapped[str] = mapped_column(String(200), default="")
    model_alias: Mapped[str] = mapped_column(String(200), default="")
    model: Mapped[str] = mapped_column(String(300), default="")
    provider: Mapped[str] = mapped_column(String(100), default="")
    prompt: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    response: Mapped[str] = mapped_column(Text, default="")
    # Prompt and response flattened to text, for keyword search
    search_text: Mapped[str] = mapped_column(Text, default="")
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost: Mapped[float] = mapped_column(Float, default=0.0)
    error: Mapped[str] = mapped_column(Text, default="")
    meta: Mapped[dict[str, Any]] = mapped_column(default=dict)
    content_sha256: Mapped[str] = mapped_column(String(64), default="")
    prev_chain_sha256: Mapped[str] = mapped_column(String(64), default="")
    chain_sha256: Mapped[str] = mapped_column(String(64), default="")
    embedded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)


class PromptEmbedding(Base):
    """Topic search vector for a record. On PostgreSQL with pgvector the
    vector lives in a 'vec' column added at startup and 'vector' stays empty;
    elsewhere it is kept here as JSON and compared in Python."""

    __tablename__ = "prompt_embeddings"
    record_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    model: Mapped[str] = mapped_column(String(200), default="")
    dims: Mapped[int] = mapped_column(Integer, default=0)
    vector: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class LegalHold(Base):
    """Records matching the criteria (or listed by id) are never purged by
    retention while the hold is active."""

    __tablename__ = "legal_holds"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200))
    matter: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    # Same filters as a search, minus topic (holds must be deterministic)
    criteria: Mapped[dict[str, Any]] = mapped_column(default=dict)
    record_ids: Mapped[list[Any]] = mapped_column(default=list)
    custodians: Mapped[list[Any]] = mapped_column(default=list)
    # active | released
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    released_by: Mapped[str] = mapped_column(String(200), default="")
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    release_reason: Mapped[str] = mapped_column(Text, default="")


class DiscoveryExport(Base):
    """Every export produced, with the hashes it was produced with."""

    __tablename__ = "discovery_exports"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=new_id)
    matter: Mapped[str] = mapped_column(String(200))
    created_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    criteria: Mapped[dict[str, Any]] = mapped_column(default=dict)
    record_count: Mapped[int] = mapped_column(Integer, default=0)
    manifest_sha256: Mapped[str] = mapped_column(String(64), default="")
    archive_sha256: Mapped[str] = mapped_column(String(64), default="")
    redacted: Mapped[bool] = mapped_column(Boolean, default=False)


_engine: AsyncEngine | None = None
_sessions: async_sessionmaker[AsyncSession] | None = None


def init_engine(url: str) -> AsyncEngine:
    global _engine, _sessions
    _engine = create_async_engine(url, pool_pre_ping=True)
    _sessions = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


async def create_schema() -> None:
    assert _engine is not None
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


def sessions() -> async_sessionmaker[AsyncSession]:
    assert _sessions is not None, "database not initialised"
    return _sessions


async def get_session() -> AsyncIterator[AsyncSession]:
    async with sessions()() as session:
        yield session
