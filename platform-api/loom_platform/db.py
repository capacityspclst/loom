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


class Connection(Base):
    """A configured connection to a business system (connectors/), with the
    admin's rules for who may use it and how."""

    __tablename__ = "connections"
    id: Mapped[str] = mapped_column(String(60), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    # Connector type: microsoft-graph | servicenow | workday | salesforce | rest | mcp
    type: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(Text, default="")
    # Non-secret settings
    config: Mapped[dict[str, Any]] = mapped_column(default=dict)
    # Secret settings as an encrypted JSON object (never returned by the API)
    secrets_encrypted: Mapped[str] = mapped_column(Text, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    # Actions agents may use. Writes also need allow_write.
    enabled_actions: Mapped[list[Any]] = mapped_column(default=list)
    allow_write: Mapped[bool] = mapped_column(Boolean, default=False)
    # Workspaces whose published agents may use it; empty = every workspace
    workspaces: Mapped[list[Any]] = mapped_column(default=list)
    # What draft (unpublished) flows may do: none | read | full
    draft_access: Mapped[str] = mapped_column(String(10), default="read")
    # Calls per minute across all agents; 0 = no limit
    rate_limit: Mapped[int] = mapped_column(Integer, default=60)
    # Tools discovered from an external MCP server
    discovered: Mapped[list[Any]] = mapped_column(default=list)
    # untested | ok | failed
    status: Mapped[str] = mapped_column(String(20), default="untested")
    status_detail: Mapped[str] = mapped_column(Text, default="")
    tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class ConnectorCall(Base):
    """One action an agent or person ran through the Connector Hub. Records
    who, what and the result, never the data that went in or out."""

    __tablename__ = "connector_calls"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    connection_id: Mapped[str] = mapped_column(String(60), index=True)
    action: Mapped[str] = mapped_column(String(100))
    write: Mapped[bool] = mapped_column(Boolean, default=False)
    # flow | mcp | console
    via: Mapped[str] = mapped_column(String(20), default="flow")
    caller: Mapped[str] = mapped_column(String(200), default="")
    agent: Mapped[str] = mapped_column(String(300), default="")
    workspace: Mapped[str] = mapped_column(String(200), default="")
    # ok | failed | denied
    outcome: Mapped[str] = mapped_column(String(20), default="ok")
    status_code: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    # W3C trace id of the request that made the call (from traceparent)
    trace_id: Mapped[str] = mapped_column(String(32), default="", index=True)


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
