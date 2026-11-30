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
    # Budget in US dollars per budget_duration (0 = none). Replaces token_budget,
    # which counted tokens at a nominal $1 per million.
    budget_usd: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    last_rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    endpoint: Mapped[str] = mapped_column(String(500), default="")
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class ProviderConfig(Base):
    """A cloud LLM provider account (Anthropic, Azure OpenAI, Bedrock, ...).

    One row per ModelServer of kind "cloud". Non-secret settings (endpoint,
    region, project) are in config; secrets are one Fernet-encrypted JSON blob
    that the API never returns. revision goes up on every credential or
    setting change so the gateway's deployments are replaced.
    """

    __tablename__ = "provider_configs"
    server_id: Mapped[str] = mapped_column(ForeignKey("model_servers.id", ondelete="CASCADE"), primary_key=True)
    provider: Mapped[str] = mapped_column(String(40))
    config: Mapped[dict[str, Any]] = mapped_column(default=dict)
    credentials_encrypted: Mapped[str] = mapped_column(Text, default="")
    # Last 4 characters of each secret, for "•••• abcd" hints.
    secret_hints: Mapped[dict[str, Any]] = mapped_column(default=dict)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_test_message: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String(200), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class ApiKey(Base):
    """A gateway key an admin issued to a person, a workspace or a service.

    (Agent keys live on Agent; the key service presents both as one list.)
    The key itself is shown once and never stored, only LiteLLM's hashed id.
    """

    __tablename__ = "api_keys"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    # user | workspace | service
    owner_type: Mapped[str] = mapped_column(String(20))
    # Keycloak username, workspace name, or a free-text service name
    owner: Mapped[str] = mapped_column(String(200))
    # Workspace whose LiteLLM team (and team budget) the key counts against
    workspace: Mapped[str] = mapped_column(String(200), default="")
    key_token: Mapped[str] = mapped_column(String(200), default="", index=True)
    key_hint: Mapped[str] = mapped_column(String(40), default="")
    models: Mapped[list[Any]] = mapped_column(default=list)
    budget_usd: Mapped[float] = mapped_column(Float, default=0.0)
    budget_duration: Mapped[str] = mapped_column(String(20), default="30d")
    tpm_limit: Mapped[int] = mapped_column(Integer, default=0)
    rpm_limit: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # active | blocked | revoked | retiring (replaced by a rotation, ends at revoke_at)
    status: Mapped[str] = mapped_column(String(20), default="active")
    revoke_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by: Mapped[str] = mapped_column(String(40), default="")
    rotated_from: Mapped[str] = mapped_column(String(40), default="")
    # Same for every rotation of a key (the first key's id); LiteLLM metadata loom_key_id
    lineage_id: Mapped[str] = mapped_column(String(40), default="")
    created_by: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TeamPolicy(Base):
    """Budget, limits and allowed aliases for a workspace (a LiteLLM team)."""

    __tablename__ = "team_policies"
    workspace: Mapped[str] = mapped_column(String(200), primary_key=True)
    team_id: Mapped[str] = mapped_column(String(100))
    models: Mapped[list[Any]] = mapped_column(default=list)
    budget_usd: Mapped[float] = mapped_column(Float, default=0.0)
    budget_duration: Mapped[str] = mapped_column(String(20), default="30d")
    tpm_limit: Mapped[int] = mapped_column(Integer, default=0)
    rpm_limit: Mapped[int] = mapped_column(Integer, default=0)
    updated_by: Mapped[str] = mapped_column(String(200), default="")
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
        await conn.run_sync(_add_missing_columns)


def _add_missing_columns(conn: Any) -> None:
    """create_all() makes new tables but never new columns on existing ones.
    Add any column the models have and the database lacks (new columns are
    nullable or have a server default, so this is always safe)."""
    from sqlalchemy import inspect, text

    insp = inspect(conn)
    for table in Base.metadata.sorted_tables:
        if not insp.has_table(table.name):
            continue
        have = {c["name"] for c in insp.get_columns(table.name)}
        for col in table.columns:
            if col.name in have:
                continue
            ddl = f"ALTER TABLE {table.name} ADD COLUMN {col.name} {col.type.compile(dialect=conn.dialect)}"
            if col.server_default is not None:
                ddl += f" DEFAULT {col.server_default.arg}"
            conn.execute(text(ddl))


def sessions() -> async_sessionmaker[AsyncSession]:
    assert _sessions is not None, "database not initialised"
    return _sessions


async def get_session() -> AsyncIterator[AsyncSession]:
    async with sessions()() as session:
        yield session
