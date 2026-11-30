"""Desired gateway state -> LiteLLM.

The Platform API database holds the truth: model servers, models, aliases and
fallback chains. reconcile() makes LiteLLM match it, touching only the
deployments it manages. The chart's starter aliases are loaded once (seed).
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .adapters.litellm import LiteLLM, deployment_params, plan_deployments
from .db import Alias, Model, ModelServer, Setting

SEEDED = "gateway.seeded"
_lock = asyncio.Lock()


async def desired_deployments(
    session: AsyncSession,
) -> tuple[list[tuple[str, dict[str, Any], dict[str, Any]]], list[dict[str, list[str]]]]:
    aliases = (await session.scalars(select(Alias).order_by(Alias.name))).all()
    models = {m.id: m for m in (await session.scalars(select(Model).options(selectinload(Model.server)))).all()}
    desired: list[tuple[str, dict[str, Any], dict[str, Any]]] = []
    active: set[str] = set()
    for alias in aliases:
        for mid in alias.model_ids or []:
            m = models.get(mid)
            if m is None or m.status != "ready":
                continue
            params = deployment_params(m.server.kind, m.server.url, m.served_name, alias.type)
            info = {
                "mode": "embedding" if alias.type == "embedding" else "chat",
                "loom_model_id": m.id,
                "loom_server": m.server.name,
                "loom_provider": "ollama" if m.server.kind == "ollama" else "vllm",
                "loom_source": m.source,
            }
            desired.append((alias.name, params, info))
            active.add(alias.name)
    fallbacks = []
    for alias in aliases:
        to = [f for f in alias.fallbacks or [] if f in active and f != alias.name]
        if alias.name in active and to:
            fallbacks.append({alias.name: to})
    return desired, fallbacks


async def reconcile(session: AsyncSession, gateway: LiteLLM) -> dict[str, Any]:
    """Apply the desired aliases and fallbacks to the gateway. Idempotent."""
    async with _lock:
        desired, fallbacks = await desired_deployments(session)
        actual = await gateway.managed_deployments()
        to_add, to_delete = plan_deployments(desired, actual)
        # Add first, then delete, so an alias being moved never has zero deployments.
        for alias, params, info in to_add:
            await gateway.add_deployment(alias, params, info)
        for dep_id in to_delete:
            await gateway.delete_deployment(dep_id)
        await gateway.set_fallbacks(fallbacks)
        return {"added": len(to_add), "removed": len(to_delete), "fallbacks": fallbacks}


async def seed(session: AsyncSession, raw: str) -> bool:
    """Load the chart's starter servers, models and aliases, once."""
    done = await session.get(Setting, SEEDED)
    if done and done.flag:
        return False
    data = json.loads(raw or "{}")
    servers: dict[str, ModelServer] = {}
    for s in data.get("servers") or []:
        server = await session.get(ModelServer, s["id"]) or ModelServer(id=s["id"])
        server.name, server.kind, server.url = s["name"], s["kind"], s["url"]
        session.add(server)
        servers[s["id"]] = server
    await session.flush()
    model_ids: dict[tuple[str, str, str], str] = {}
    for a in data.get("aliases") or []:
        if a["server"] not in servers:
            continue
        mtype = a.get("type", "chat")
        k = (a["server"], a["model"], mtype)
        if k not in model_ids:
            m = Model(server_id=a["server"], source=a["model"], served_name=a["model"], type=mtype, status="ready")
            session.add(m)
            await session.flush()
            model_ids[k] = m.id
        alias = await session.get(Alias, a["name"]) or Alias(name=a["name"])
        alias.type = mtype
        alias.description = a.get("description", "")
        alias.model_ids = [model_ids[k]]
        session.add(alias)
    await session.flush()
    for f in data.get("fallbacks") or []:
        alias = await session.get(Alias, f["alias"])
        if alias:
            alias.fallbacks = list(f.get("to") or [])
    session.add(Setting(key=SEEDED, flag=True))
    await session.commit()
    return True
