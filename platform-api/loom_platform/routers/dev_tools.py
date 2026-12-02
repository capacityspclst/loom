"""Coding tools through Posterra: a developer's own key for Cline, Continue,
Cursor, Claude Code and other coding agents.

Builders create the key themselves on My AI. It reaches the gateway's
approved aliases, so every call gets the same policies, budget, ledger and
prompt record as the rest of Posterra, and it also signs them in to the
Connector Hub's MCP server with their own workspaces. Creating a new key
revokes the old one; an admin can block or revoke it on the Keys page like
any other key (docs/coding-tools.md).
"""

from __future__ import annotations

import hashlib
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import audit
from ..adapters.litellm import GatewayError
from ..auth import Principal, require_builder
from ..config import Settings, get_settings
from ..db import Alias, ApiKey, PromptRecord, get_session, new_id, now
from ..deps import adapters
from .keys import _aware, _detail, _issue

router = APIRouter(prefix="/api/my-ai", tags=["my-ai"])
KEY_NAME = "coding tools"


def key_token(key: str) -> str:
    """LiteLLM's id for a key: the SHA-256 of the key itself."""
    return hashlib.sha256(key.encode()).hexdigest()


async def _models(session: AsyncSession, settings: Settings) -> list[str]:
    aliases = (await session.scalars(select(Alias).where(Alias.type == "chat"))).all()
    names = {a.name for a in (await session.scalars(select(Alias))).all()}
    wanted = [m for m in settings.dev_key_models if m in names]
    return wanted or sorted(a.name for a in aliases)


async def _mine(session: AsyncSession, who: Principal) -> list[ApiKey]:
    return list(
        (
            await session.scalars(
                select(ApiKey).where(
                    ApiKey.owner_type == "user",
                    func.lower(ApiKey.owner) == who.username.lower(),
                    ApiKey.name == KEY_NAME,
                    ApiKey.status.in_(("active", "blocked", "retiring")),
                )
            )
        ).all()
    )


async def _revoke(keys: list[ApiKey]) -> None:
    tokens = [k.key_token for k in keys if k.key_token]
    if tokens:
        await adapters().gateway.delete_keys(tokens)
    for k in keys:
        k.status, k.revoked_at = "revoked", now()


def _setup(settings: Settings, models: list[str]) -> dict[str, Any]:
    gateway = settings.gateway_public_url.rstrip("/")
    return {
        "gateway_url": gateway,
        "openai_base_url": f"{gateway}/v1",
        "mcp_url": f"{settings.connectors_public_url.rstrip('/')}/mcp",
        "models": models,
        "chat_models": [m for m in models if not m.startswith("embed")],
    }


@router.get("/coding-tools")
async def coding_tools(
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    who: Principal = Depends(require_builder),
) -> dict[str, Any]:
    keys = await _mine(session, who)
    k = max(keys, key=lambda x: x.created_at) if keys else None
    spent = 0.0
    if k:
        spent = float(
            (
                await session.execute(
                    select(func.coalesce(func.sum(PromptRecord.cost), 0.0)).where(
                        PromptRecord.loom_key_id == (k.lineage_id or k.id),
                        PromptRecord.received_at >= now() - timedelta(days=30),
                    )
                )
            ).scalar()
            or 0.0
        )
    return {
        **_setup(settings, await _models(session, settings)),
        "key": None
        if k is None
        else {
            "hint": k.key_hint,
            "status": k.status,
            "created_at": k.created_at,
            "expires_at": k.expires_at,
            "budget_usd": k.budget_usd,
            "budget_duration": k.budget_duration,
            "spent_30d_usd": round(spent, 2),
        },
    }


@router.post("/coding-tools/key")
async def create_key(
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    who: Principal = Depends(require_builder),
) -> dict[str, Any]:
    """Create the person's coding-tool key, replacing any they had. Shown once."""
    models = await _models(session, settings)
    if not models:
        raise HTTPException(409, "No model aliases are set up yet. Ask a platform admin to add one.")
    old = await _mine(session, who)
    if any(x.status == "blocked" for x in old):
        raise HTTPException(403, "Your coding-tools key is blocked. Ask a platform admin to unblock it.")
    k = ApiKey(
        id=new_id(),
        name=KEY_NAME,
        description="Created on My AI for Cline, Continue, Cursor, Claude Code and other coding tools",
        owner_type="user",
        owner=who.username.lower(),
        workspace="",
        models=models,
        budget_usd=settings.dev_key_budget_usd,
        budget_duration=settings.dev_key_budget_duration,
        expires_at=now() + timedelta(days=settings.dev_key_days) if settings.dev_key_days else None,
        created_by=who.username,
        groups=sorted(who.groups),
    )
    k.lineage_id = k.id
    try:
        await _revoke(old)
        key = await _issue(adapters().gateway, k)
    except GatewayError as exc:
        await audit.record(who.username, "keys.issue", f"user:{k.owner}", _detail(k, coding_tools=True), "failed")
        raise HTTPException(502, f"The gateway did not create the key: {exc}") from exc
    session.add(k)
    await session.commit()
    await audit.record(
        who.username, "keys.issue", f"user:{k.owner}", _detail(k, coding_tools=True, replaced=[x.id for x in old])
    )
    return {**_setup(settings, models), "key": key, "hint": k.key_hint, "expires_at": k.expires_at}


@router.delete("/coding-tools/key")
async def revoke_key(
    session: AsyncSession = Depends(get_session),
    who: Principal = Depends(require_builder),
) -> dict[str, Any]:
    old = [k for k in await _mine(session, who) if k.status != "blocked"]
    if not old:
        raise HTTPException(404, "You don't have a coding-tools key.")
    try:
        await _revoke(old)
    except GatewayError as exc:
        raise HTTPException(502, str(exc)) from exc
    await session.commit()
    for k in old:
        await audit.record(who.username, "keys.revoke", f"user:{k.owner}", _detail(k, coding_tools=True))
    return {"revoked": len(old)}


async def principal_for_key(session: AsyncSession, settings: Settings, key: str) -> Principal | None:
    """Who a coding-tools key belongs to, for the Connector Hub's MCP server.
    Only live, unexpired coding-tools keys count."""
    k = (
        await session.scalars(
            select(ApiKey).where(
                ApiKey.key_token == key_token(key), ApiKey.owner_type == "user", ApiKey.name == KEY_NAME
            )
        )
    ).first()
    exp = _aware(k.expires_at) if k else None
    if k is None or k.status != "active" or (exp and exp <= now()):
        return None
    return Principal(
        sub=f"key:{k.lineage_id or k.id}",
        username=k.owner,
        email="",
        name="",
        roles=frozenset({settings.builder_role}),
        groups=frozenset(k.groups or []),
        token="",
    )
