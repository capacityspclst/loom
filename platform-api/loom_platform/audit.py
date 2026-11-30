"""Audit log: every admin and lifecycle action, with who, what and the result."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from .db import AuditEvent, sessions


async def record(
    actor: str,
    action: str,
    target: str = "",
    detail: dict[str, Any] | None = None,
    outcome: str = "ok",
    session: AsyncSession | None = None,
) -> None:
    """Write an audit event. Uses its own transaction unless a session is given,
    so a failed change is still recorded."""
    event = AuditEvent(actor=actor, action=action, target=target, outcome=outcome, detail=_clean(detail or {}))
    if session is not None:
        session.add(event)
        return
    async with sessions()() as s:
        s.add(event)
        await s.commit()


_SECRET_HINTS = ("key", "secret", "password", "token")


def _clean(detail: dict[str, Any]) -> dict[str, Any]:
    """Never write secrets to the audit log."""
    out: dict[str, Any] = {}
    for k, v in detail.items():
        if any(h in k.lower() for h in _SECRET_HINTS) and isinstance(v, str) and v:
            out[k] = "***"
        elif isinstance(v, dict):
            out[k] = _clean(v)
        else:
            out[k] = v
    return out
