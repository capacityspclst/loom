"""Who am I, console settings, and the audit log."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import __version__
from ..auth import Principal, current_principal, require_admin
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
        "studio_url": settings.studio_public_url,
        "gateway_url": settings.gateway_public_url,
        "version": __version__,
    }


@router.get("/api/audit")
async def audit_log(
    limit: int = Query(default=100, ge=1, le=1000),
    action: str | None = None,
    session: AsyncSession = Depends(get_session),
    _: Principal = Depends(require_admin),
) -> list[dict[str, Any]]:
    q = select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)
    if action:
        q = q.where(AuditEvent.action.startswith(action))
    return [
        {
            "id": e.id,
            "at": e.at,
            "actor": e.actor,
            "action": e.action,
            "target": e.target,
            "outcome": e.outcome,
            "detail": e.detail,
        }
        for e in (await session.scalars(q)).all()
    ]
