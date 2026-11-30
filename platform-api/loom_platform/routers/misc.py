"""Who am I, console settings, and the audit log."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import __version__
from ..auth import Principal, current_principal, is_compliance, require_admin
from ..config import Settings, get_settings
from ..db import AuditEvent, get_session

router = APIRouter(tags=["misc"])


@router.get("/api/me")
async def me(who: Principal = Depends(current_principal), settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    return {
        "username": who.username,
        "name": who.name,
        "email": who.email,
        "roles": sorted(who.roles),
        "is_admin": who.has(settings.admin_role),
        "is_compliance": settings.discovery_enabled and is_compliance(who, settings),
        "studio_url": settings.studio_public_url,
        "gateway_url": settings.gateway_public_url,
        "version": __version__,
    }


@router.get("/api/audit")
async def audit_log(
    limit: int = Query(default=100, ge=1, le=1000),
    action: str | None = None,
    session: AsyncSession = Depends(get_session),
    who: Principal = Depends(require_admin),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    # Admins see that legal discovery happened and by whom, but not what was
    # searched or viewed: the subject of an investigation may be an admin.
    sees_discovery = is_compliance(who, settings)
    q = select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)
    if action:
        q = q.where(AuditEvent.action.startswith(action))
    return [
        {
            "id": e.id,
            "at": e.at,
            "actor": e.actor,
            "action": e.action,
            "target": e.target if sees_discovery or not e.action.startswith("discovery.") else "",
            "outcome": e.outcome,
            "trace_id": e.trace_id or "",
            "detail": e.detail if sees_discovery or not e.action.startswith("discovery.") else {},
        }
        for e in (await session.scalars(q)).all()
    ]
