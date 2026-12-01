"""Agents: publish a Studio flow, give it its own gateway key, retire it.

Builders call these from Studio (same sign-in, through /loom-api on the Studio
host). The Posterra Model component fetches the agent's key at run time through
the internal endpoint, so the key never sits in the flow.
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import audit
from ..adapters.kube import slug
from ..adapters.langflow import BuilderError
from ..adapters.litellm import GatewayError, tokens_to_budget
from ..auth import Principal, current_principal, require_builder, require_internal
from ..config import Settings, get_settings
from ..crypto import decrypt, encrypt
from ..db import Agent, Alias, get_session
from ..deps import adapters

router = APIRouter(tags=["agents"])
UUID_RE = re.compile(r"^[0-9a-fA-F-]{32,36}$")


class PublishIn(BaseModel):
    workspace: str | None = Field(default=None, max_length=60)
    create_api_key: bool = True


def _workspace(who: Principal, wanted: str | None) -> str:
    spaces = sorted(g.split("/", 1)[1] for g in who.groups if g.startswith("workspaces/"))
    if wanted:
        if wanted not in spaces and wanted != "default":
            raise HTTPException(403, f"You are not a member of the {wanted} workspace.")
        return wanted
    return spaces[0] if spaces else "default"


def _agent_out(a: Agent, settings: Settings, info: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "flow_id": a.flow_id,
        "name": a.name,
        "owner": a.owner,
        "workspace": a.workspace,
        "status": a.status,
        "endpoint": a.endpoint,
        "key_alias": a.key_alias,
        "models": a.models,
        "budget_usd": a.budget_usd,
        "budget_duration": a.budget_duration,
        "spend_usd": round(float((info or {}).get("spend") or 0.0), 4),
        "published_at": a.published_at,
    }


def _embed_snippet(settings: Settings, flow_id: str, api_key: str) -> str:
    return (
        '<script src="https://cdn.jsdelivr.net/gh/langflow-ai/langflow-embedded-chat@v1.0.7/dist/build/static/js/bundle.min.js"></script>\n'
        f'<langflow-chat host_url="{settings.studio_public_url}" flow_id="{flow_id}" '
        f'api_key="{api_key or "<your API key>"}" window_title="Ask our agent"></langflow-chat>'
    )


@router.post("/api/agents/{flow_id}/publish")
async def publish(
    flow_id: str,
    body: PublishIn | None = None,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    who: Principal = Depends(require_builder),
) -> dict[str, Any]:
    body = body or PublishIn()
    if not UUID_RE.match(flow_id):
        raise HTTPException(400, "That does not look like an agent id.")
    try:
        flow = await adapters().builder.flow(who.token, flow_id)
    except BuilderError as exc:
        raise HTTPException(502, str(exc)) from exc
    if flow is None:
        raise HTTPException(404, "We couldn't find that agent in your Studio projects.")
    name = (flow.get("name") or "Agent").strip()[:200]
    workspace = _workspace(who, body.workspace)
    gw = adapters().gateway
    agent = await session.get(Agent, flow_id)
    first_time = agent is None or agent.status != "published" or not agent.key_token
    if agent is None:
        agent = Agent(flow_id=flow_id, name=name, owner=who.username, owner_sub=who.sub)
        session.add(agent)
    agent.name, agent.workspace, agent.status = name, workspace, "published"
    agent.endpoint = f"{settings.studio_public_url}/api/v1/run/{flow_id}"
    if first_time:
        aliases = {a.name for a in (await session.scalars(select(Alias))).all()}
        models = [m for m in settings.agent_default_models if m in aliases] or sorted(aliases)
        agent.models = models
        agent.budget_usd = settings.agent_default_budget_usd or (
            tokens_to_budget(settings.agent_default_token_budget) or 0.0
        )
        agent.budget_duration = settings.agent_default_budget_duration
        agent.tpm_limit, agent.rpm_limit = settings.agent_default_tpm, settings.agent_default_rpm
        agent.key_alias = f"agent-{slug(name, 40)}-{flow_id[:8]}"
        try:
            team = f"ws-{slug(workspace, 50)}"
            await gw.ensure_team(team, workspace)
            created = await gw.generate_key(
                {
                    "key_alias": agent.key_alias,
                    "models": models,
                    "team_id": team,
                    "max_budget": agent.budget_usd or None,
                    "budget_duration": agent.budget_duration if agent.budget_usd else None,
                    "tpm_limit": agent.tpm_limit or None,
                    "rpm_limit": agent.rpm_limit or None,
                    "metadata": {
                        "loom_agent_id": flow_id,
                        "agent": name,
                        "owner": who.username,
                        "workspace": workspace,
                        "loom_owner_type": "agent",
                        "loom_owner": flow_id,
                        "loom_workspace": workspace,
                        "loom_key_id": f"agent-{flow_id}",
                    },
                }
            )
        except GatewayError as exc:
            await audit.record(who.username, "agents.publish", name, {"flow_id": flow_id, "error": str(exc)}, "failed")
            raise HTTPException(502, f"We couldn't create the agent's gateway key. Your agent is saved. {exc}") from exc
        agent.key_token = created.get("token_id") or created.get("token") or ""
        agent.key_encrypted = encrypt(settings.encryption_key, created["key"])
        if not agent.key_token:
            info = await gw.key_info(created["key"])
            agent.key_token = info.get("token", "")
    await session.commit()

    api_key = ""
    if body.create_api_key or not agent.endpoint_key_encrypted:
        try:
            api_key = await adapters().builder.create_api_key(who.token, f"{agent.key_alias} endpoint")
        except BuilderError:
            api_key = ""
        if api_key:
            agent.endpoint_key_encrypted = encrypt(settings.encryption_key, api_key)
            await session.commit()
        if not body.create_api_key:
            api_key = ""
    await audit.record(
        who.username,
        "agents.publish" if first_time else "agents.republish",
        name,
        {"flow_id": flow_id, "workspace": workspace, "key_alias": agent.key_alias, "models": agent.models},
    )
    return {
        **_agent_out(agent, settings),
        "message": f"{name} is live. Share the link with your team.",
        "api_key": api_key,
        "curl": (
            f"curl -X POST '{agent.endpoint}' -H 'Content-Type: application/json' "
            f"-H 'x-api-key: {api_key or '<your API key>'}' "
            '-d \'{"input_value": "Hello", "input_type": "chat", "output_type": "chat"}\''
        ),
        "embed": _embed_snippet(settings, flow_id, api_key),
    }


@router.post("/api/agents/{flow_id}/retire")
async def retire(
    flow_id: str,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    who: Principal = Depends(current_principal),
) -> dict[str, Any]:
    agent = await session.get(Agent, flow_id)
    if agent is None or agent.status != "published":
        raise HTTPException(404, "This agent is not published.")
    if agent.owner_sub != who.sub and not who.has(settings.admin_role):
        raise HTTPException(403, "Only the agent's owner or a platform admin can retire it.")
    try:
        if agent.key_token:
            await adapters().gateway.delete_keys([agent.key_token])
    except GatewayError as exc:
        raise HTTPException(502, str(exc)) from exc
    agent.status, agent.key_token, agent.key_encrypted = "retired", "", ""
    agent.endpoint_key_encrypted = ""
    await session.commit()
    await audit.record(who.username, "agents.retire", agent.name, {"flow_id": flow_id})
    return {"retired": flow_id}


@router.get("/api/agents")
async def list_agents(
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    who: Principal = Depends(current_principal),
) -> list[dict[str, Any]]:
    q = select(Agent).order_by(Agent.published_at.desc())
    if not who.has(settings.admin_role):
        q = q.where(Agent.owner_sub == who.sub)
    return [_agent_out(a, settings) for a in (await session.scalars(q)).all()]


@router.get("/api/agents/{flow_id}")
async def get_agent(
    flow_id: str,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    who: Principal = Depends(current_principal),
) -> dict[str, Any]:
    agent = await session.get(Agent, flow_id)
    if agent is None or (agent.owner_sub != who.sub and not who.has(settings.admin_role)):
        return {"flow_id": flow_id, "status": "draft"}
    info: dict[str, Any] = {}
    if agent.key_token and agent.status == "published":
        try:
            info = await adapters().gateway.key_info(agent.key_token)
        except GatewayError:
            info = {}
    return _agent_out(agent, settings, info)


# ---------------------------------------------------------------- internal
@router.get("/internal/agents/{flow_id}/gateway", dependencies=[Depends(require_internal)])
async def agent_gateway(
    flow_id: str, session: AsyncSession = Depends(get_session), settings: Settings = Depends(get_settings)
) -> dict[str, Any]:
    """The gateway key a flow should use: its own once published, the shared
    builder key while it is a draft."""
    agent = await session.get(Agent, flow_id) if UUID_RE.match(flow_id or "") else None
    if agent and agent.status == "published" and agent.key_encrypted:
        return {
            "published": True,
            "key": decrypt(settings.encryption_key, agent.key_encrypted),
            "key_alias": agent.key_alias,
            "models": agent.models,
        }
    return {"published": False, "key": settings.builder_gateway_key, "key_alias": "langflow-builder", "models": []}


@router.get("/internal/aliases", dependencies=[Depends(require_internal)])
async def internal_aliases(session: AsyncSession = Depends(get_session)) -> list[dict[str, Any]]:
    return [
        {"name": a.name, "type": a.type, "description": a.description}
        for a in (await session.scalars(select(Alias).order_by(Alias.name))).all()
        if a.model_ids
    ]


@router.get("/internal/agents", dependencies=[Depends(require_internal)])
async def internal_agents(session: AsyncSession = Depends(get_session)) -> list[dict[str, Any]]:
    """Published agents another agent may call (Posterra Agent Call)."""
    rows = (await session.scalars(select(Agent).where(Agent.status == "published").order_by(Agent.name))).all()
    return [{"flow_id": a.flow_id, "name": a.name, "workspace": a.workspace} for a in rows if a.endpoint_key_encrypted]


class RunIn(BaseModel):
    input: str = Field(min_length=1, max_length=50_000)
    caller_flow_id: str = ""
    session_id: str = Field(default="", max_length=200)


@router.post("/internal/agents/{flow_id}/run", dependencies=[Depends(require_internal)])
async def internal_run(
    flow_id: str,
    body: RunIn,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    agent = await session.get(Agent, flow_id) if UUID_RE.match(flow_id) else None
    if agent is None or agent.status != "published" or not agent.endpoint_key_encrypted:
        raise HTTPException(404, "That agent is not published.")
    if body.caller_flow_id and body.caller_flow_id == flow_id:
        raise HTTPException(400, "An agent can't call itself.")
    try:
        text = await adapters().builder.run(
            decrypt(settings.encryption_key, agent.endpoint_key_encrypted),
            flow_id,
            body.input,
            f"loom-call-{body.session_id}"[:200] if body.session_id else "",
        )
    except BuilderError as exc:
        raise HTTPException(502, str(exc)) from exc
    return {"text": text, "agent": agent.name}
