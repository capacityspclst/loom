"""Gateway: model aliases, fallback chains, agent keys, budgets and spend."""

from __future__ import annotations

import re
import time
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import audit
from ..adapters.litellm import GatewayError, spend_to_tokens, tokens_to_budget
from ..auth import Principal, require_admin
from ..config import Settings, get_settings
from ..db import Agent, Alias, Model, get_session
from ..deps import adapters
from ..gateway import reconcile

router = APIRouter(prefix="/api/gateway", tags=["gateway"])

ALIAS_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")


class AliasIn(BaseModel):
    type: str = Field(default="chat", pattern="^(chat|embedding)$")
    description: str = ""
    model_ids: list[str] = Field(default_factory=list)
    fallbacks: list[str] = Field(default_factory=list)


class KeyLimitsIn(BaseModel):
    token_budget: int | None = Field(default=None, ge=0)
    budget_duration: str | None = Field(default=None, pattern=r"^\d+[smhd]$")
    tpm_limit: int | None = Field(default=None, ge=0)
    rpm_limit: int | None = Field(default=None, ge=0)
    models: list[str] | None = None
    blocked: bool | None = None


def _alias_out(a: Alias, models: dict[str, Model], live: dict[str, int]) -> dict[str, Any]:
    targets = []
    for mid in a.model_ids or []:
        m = models.get(mid)
        targets.append(
            {
                "id": mid,
                "name": m.served_name if m else "(removed model)",
                "server": m.server.name if m else "",
                "status": m.status if m else "missing",
            }
        )
    return {
        "name": a.name,
        "type": a.type,
        "description": a.description,
        "models": targets,
        "fallbacks": a.fallbacks or [],
        "live_deployments": live.get(a.name, 0),
        "updated_at": a.updated_at,
    }


async def _models(session: AsyncSession) -> dict[str, Model]:
    from sqlalchemy.orm import selectinload

    return {m.id: m for m in (await session.scalars(select(Model).options(selectinload(Model.server)))).all()}


@router.get("")
async def overview(
    session: AsyncSession = Depends(get_session), _: Principal = Depends(require_admin)
) -> dict[str, Any]:
    aliases = (await session.scalars(select(Alias).order_by(Alias.name))).all()
    models = await _models(session)
    live: dict[str, int] = {}
    gateway_ok, gateway_error = True, ""
    try:
        for d in await adapters().gateway.managed_deployments():
            live[d["model_name"]] = live.get(d["model_name"], 0) + 1
    except GatewayError as exc:
        gateway_ok, gateway_error = False, str(exc)
    return {
        "gateway": {"reachable": gateway_ok, "error": gateway_error},
        "aliases": [_alias_out(a, models, live) for a in aliases],
    }


@router.put("/aliases/{name}")
async def upsert_alias(
    name: str,
    body: AliasIn,
    session: AsyncSession = Depends(get_session),
    who: Principal = Depends(require_admin),
) -> dict[str, Any]:
    if not ALIAS_RE.match(name):
        raise HTTPException(400, "Alias names use lowercase letters, numbers and dashes, like agent-default.")
    models = await _models(session)
    unknown = [m for m in body.model_ids if m not in models]
    if unknown:
        raise HTTPException(400, f"Unknown model: {', '.join(unknown)}")
    wrong_type = [models[m].served_name for m in body.model_ids if models[m].type != body.type]
    if wrong_type:
        raise HTTPException(400, f"These models are not {body.type} models: {', '.join(wrong_type)}")
    if name in body.fallbacks:
        raise HTTPException(400, "An alias cannot fall back to itself.")
    alias = await session.get(Alias, name)
    before = None if alias is None else {"model_ids": alias.model_ids, "fallbacks": alias.fallbacks}
    if alias is None:
        alias = Alias(name=name)
        session.add(alias)
    alias.type, alias.description = body.type, body.description
    alias.model_ids, alias.fallbacks = list(body.model_ids), list(body.fallbacks)
    await session.commit()
    try:
        result = await reconcile(session, adapters().gateway)
    except GatewayError as exc:
        await audit.record(
            who.username,
            "gateway.alias.update",
            name,
            {"before": before, "after": body.model_dump(), "error": str(exc)},
            "failed",
        )
        raise HTTPException(502, f"Saved, but the gateway did not take the change yet: {exc}") from exc
    await audit.record(
        who.username, "gateway.alias.update", name, {"before": before, "after": body.model_dump(), "applied": result}
    )
    live = {name: sum(1 for _ in alias.model_ids)}
    return _alias_out(alias, models, live)


@router.delete("/aliases/{name}")
async def delete_alias(
    name: str, session: AsyncSession = Depends(get_session), who: Principal = Depends(require_admin)
) -> dict[str, Any]:
    alias = await session.get(Alias, name)
    if alias is None:
        raise HTTPException(404, "No such alias.")
    users = [
        a.name for a in (await session.scalars(select(Alias))).all() if name in (a.fallbacks or []) and a.name != name
    ]
    if users:
        raise HTTPException(409, f"Other aliases fall back to {name}: {', '.join(users)}. Change them first.")
    await session.delete(alias)
    await session.commit()
    result = await reconcile(session, adapters().gateway)
    await audit.record(who.username, "gateway.alias.delete", name, {"applied": result})
    return {"deleted": name}


@router.post("/reconcile")
async def apply_now(
    session: AsyncSession = Depends(get_session), who: Principal = Depends(require_admin)
) -> dict[str, Any]:
    try:
        result = await reconcile(session, adapters().gateway)
    except GatewayError as exc:
        raise HTTPException(502, str(exc)) from exc
    await audit.record(who.username, "gateway.reconcile", "", {"applied": result})
    return result


@router.post("/aliases/{name}/test")
async def test_alias(
    name: str,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    who: Principal = Depends(require_admin),
) -> dict[str, Any]:
    """Send one short request through the gateway, as an agent would."""
    alias = await session.get(Alias, name)
    if alias is None:
        raise HTTPException(404, "No such alias.")
    headers = {"Authorization": f"Bearer {settings.litellm_master_key}"}
    started = time.monotonic()
    async with httpx.AsyncClient(base_url=settings.litellm_url, timeout=180) as c:
        if alias.type == "embedding":
            r = await c.post("/v1/embeddings", headers=headers, json={"model": name, "input": "Loom test"})
        else:
            r = await c.post(
                "/v1/chat/completions",
                headers=headers,
                json={
                    "model": name,
                    "messages": [{"role": "user", "content": "Reply with one short friendly sentence."}],
                    "max_tokens": 60,
                    "metadata": {"loom_test": True, "tags": ["loom-console-test"]},
                },
            )
    elapsed = round((time.monotonic() - started) * 1000)
    ok = r.status_code == 200
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    answer = ""
    if ok and alias.type != "embedding":
        answer = ((body.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    served_by = r.headers.get("x-litellm-model-api-base", "") or body.get("model", "")
    await audit.record(
        who.username, "gateway.alias.test", name, {"status": r.status_code, "ms": elapsed}, "ok" if ok else "failed"
    )
    return {
        "ok": ok,
        "status": r.status_code,
        "latency_ms": elapsed,
        "answer": answer.strip()[:500],
        "model": body.get("model", ""),
        "served_by": served_by,
        "error": "" if ok else (body.get("error") or {}).get("message", r.text[:300]),
    }


# ---------------------------------------------------------------- agent keys
@router.get("/keys")
async def keys(
    session: AsyncSession = Depends(get_session), _: Principal = Depends(require_admin)
) -> list[dict[str, Any]]:
    agents = (await session.scalars(select(Agent).order_by(Agent.published_at.desc()))).all()
    out = []
    gw = adapters().gateway
    for a in agents:
        info: dict[str, Any] = {}
        if a.key_token and a.status == "published":
            try:
                info = await gw.key_info(a.key_token)
            except GatewayError:
                info = {}
        out.append(
            {
                "flow_id": a.flow_id,
                "agent": a.name,
                "owner": a.owner,
                "workspace": a.workspace,
                "status": a.status,
                "key_alias": a.key_alias,
                "models": a.models,
                "tokens_used": spend_to_tokens(info.get("spend")),
                "token_budget": a.token_budget,
                "budget_duration": a.budget_duration,
                "budget_resets_at": info.get("budget_reset_at"),
                "tpm_limit": a.tpm_limit,
                "rpm_limit": a.rpm_limit,
                "blocked": bool(info.get("blocked")),
                "published_at": a.published_at,
            }
        )
    return out


@router.patch("/keys/{flow_id}")
async def update_key(
    flow_id: str,
    body: KeyLimitsIn,
    session: AsyncSession = Depends(get_session),
    who: Principal = Depends(require_admin),
) -> dict[str, Any]:
    agent = await session.get(Agent, flow_id)
    if agent is None or not agent.key_token:
        raise HTTPException(404, "This agent has no gateway key.")
    update: dict[str, Any] = {"key": agent.key_token}
    if body.token_budget is not None:
        agent.token_budget = body.token_budget
        update["max_budget"] = tokens_to_budget(body.token_budget)
    if body.budget_duration is not None:
        agent.budget_duration = body.budget_duration
        update["budget_duration"] = body.budget_duration
    if body.tpm_limit is not None:
        agent.tpm_limit = body.tpm_limit
        update["tpm_limit"] = body.tpm_limit or None
    if body.rpm_limit is not None:
        agent.rpm_limit = body.rpm_limit
        update["rpm_limit"] = body.rpm_limit or None
    if body.models is not None:
        agent.models = body.models
        update["models"] = body.models
    if body.blocked is not None:
        update["blocked"] = body.blocked
    try:
        await adapters().gateway.update_key(update)
    except GatewayError as exc:
        await audit.record(who.username, "gateway.key.update", agent.name, body.model_dump(exclude_none=True), "failed")
        raise HTTPException(502, str(exc)) from exc
    await session.commit()
    await audit.record(who.username, "gateway.key.update", agent.name, body.model_dump(exclude_none=True))
    return {"updated": flow_id}


@router.get("/spend")
async def spend(
    flow_id: str | None = None,
    session: AsyncSession = Depends(get_session),
    _: Principal = Depends(require_admin),
) -> list[dict[str, Any]]:
    key = None
    if flow_id:
        agent = await session.get(Agent, flow_id)
        if agent is None:
            raise HTTPException(404, "No such agent.")
        key = agent.key_token
    try:
        rows = await adapters().gateway.spend_logs(key, limit=100)
    except GatewayError as exc:
        raise HTTPException(502, str(exc)) from exc
    return [
        {
            "at": r.get("startTime"),
            "alias": r.get("model_group") or r.get("model"),
            "model": r.get("model"),
            "key_alias": (r.get("metadata") or {}).get("user_api_key_alias"),
            "tokens": r.get("total_tokens"),
            "prompt_tokens": r.get("prompt_tokens"),
            "completion_tokens": r.get("completion_tokens"),
            "status": (r.get("metadata") or {}).get("status") or r.get("status"),
            "api_base": r.get("api_base"),
        }
        for r in rows
    ]
