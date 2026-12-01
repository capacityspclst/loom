"""My AI: what Posterra records about you, for everyone who signs in.

Your model calls and spend, your keys and their limits, the policies that
apply to you and what they blocked or redacted on your calls, the AI apps
Posterra found you using, and how long your prompts are kept. Metadata only: the
page never shows prompt text, not even your own (docs/my-ai.md).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import Principal, current_principal
from ..config import Settings, get_settings
from ..db import ApiKey, EstateApp, EstateUse, Policy, PolicyDecision, PromptRecord, get_session, now

router = APIRouter(prefix="/api/my-ai", tags=["my-ai"])
DAYS = 30
APP_STATUS = {
    "onboarded": "Moved behind Posterra",
    "sanctioned": "Approved",
    "blocked": "Blocked",
    "discovered": "Not reviewed yet",
    "ignored": "Not tracked",
}


def _names(who: Principal) -> list[str]:
    return sorted({n.lower() for n in (who.username, who.email or "") if n})


@router.get("")
async def my_ai(
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    who: Principal = Depends(current_principal),
) -> dict[str, Any]:
    names = _names(who)
    since = now() - timedelta(days=DAYS)
    mine = (func.lower(PromptRecord.user).in_(names), PromptRecord.received_at >= since)

    totals = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(func.sum(PromptRecord.cost), 0.0),
                func.coalesce(func.sum(PromptRecord.prompt_tokens + PromptRecord.completion_tokens), 0),
            ).where(*mine)
        )
    ).one()
    by_day = (
        await session.execute(
            select(func.date(PromptRecord.received_at), func.count(), func.coalesce(func.sum(PromptRecord.cost), 0.0))
            .where(*mine)
            .group_by(func.date(PromptRecord.received_at))
            .order_by(func.date(PromptRecord.received_at))
        )
    ).all()
    by_model = (
        await session.execute(
            select(
                PromptRecord.model_alias,
                PromptRecord.provider,
                func.count(),
                func.coalesce(func.sum(PromptRecord.cost), 0.0),
            )
            .where(*mine)
            .group_by(PromptRecord.model_alias, PromptRecord.provider)
            .order_by(func.count().desc())
            .limit(10)
        )
    ).all()
    by_app = (
        await session.execute(
            select(
                PromptRecord.agent_name,
                PromptRecord.key_alias,
                func.count(),
                func.coalesce(func.sum(PromptRecord.cost), 0.0),
            )
            .where(*mine)
            .group_by(PromptRecord.agent_name, PromptRecord.key_alias)
            .order_by(func.count().desc())
            .limit(10)
        )
    ).all()

    keys = (
        await session.scalars(
            select(ApiKey).where(
                ApiKey.owner_type == "user",
                func.lower(ApiKey.owner).in_(names),
                ApiKey.status.in_(("active", "retiring", "blocked")),
            )
        )
    ).all()
    key_spend = dict(
        (
            await session.execute(
                select(PromptRecord.loom_key_id, func.coalesce(func.sum(PromptRecord.cost), 0.0))
                .where(
                    PromptRecord.received_at >= since,
                    PromptRecord.loom_key_id.in_([k.lineage_id or k.id for k in keys] or [""]),
                )
                .group_by(PromptRecord.loom_key_id)
            )
        ).all()
    )

    live = (
        await session.scalars(
            select(Policy).where(Policy.mode.in_(("enforce", "monitor")), Policy.version > 0).order_by(Policy.name)
        )
    ).all()
    names_by_id = {p.id: p.name for p in live}
    decisions = (
        await session.scalars(
            select(PolicyDecision)
            .where(func.lower(PolicyDecision.user).in_(names), PolicyDecision.at >= since)
            .order_by(PolicyDecision.at.desc())
            .limit(50)
        )
    ).all()

    uses = (await session.scalars(select(EstateUse).where(func.lower(EstateUse.user).in_(names)))).all()
    apps = {
        a.id: a
        for a in (
            await session.scalars(select(EstateApp).where(EstateApp.id.in_([u.app_id for u in uses] or [""])))
        ).all()
    }
    seen: dict[str, dict[str, Any]] = {}
    for u in uses:
        a = apps.get(u.app_id)
        if a is None or a.status == "ignored":
            continue
        row = seen.setdefault(
            a.id,
            {
                "name": a.name,
                "status": a.status,
                "label": APP_STATUS.get(a.status, a.status),
                "last_seen": None,
                "note": a.notes[:300],
            },
        )
        if u.last_seen and (row["last_seen"] is None or u.last_seen.isoformat() > row["last_seen"]):
            row["last_seen"] = u.last_seen.isoformat()

    return {
        "username": who.username,
        "days": DAYS,
        "usage": {
            "calls": int(totals[0] or 0),
            "spend_usd": round(float(totals[1] or 0.0), 2),
            "tokens": int(totals[2] or 0),
            "by_day": [{"day": str(d)[:10], "calls": n, "spend_usd": round(float(c), 4)} for d, n, c in by_day],
            "by_model": [
                {"alias": m or "(unknown)", "provider": p, "calls": n, "spend_usd": round(float(c), 4)}
                for m, p, n, c in by_model
            ],
            "by_app": [
                {
                    "name": ag or k or "Direct",
                    "kind": "agent" if ag else "key" if k else "direct",
                    "calls": n,
                    "spend_usd": round(float(c), 4),
                }
                for ag, k, n, c in by_app
            ],
        },
        "keys": [
            {
                "name": k.name,
                "hint": k.key_hint,
                "status": k.status,
                "models": list(k.models or []),
                "budget_usd": k.budget_usd,
                "budget_duration": k.budget_duration,
                "spent_30d_usd": round(float(key_spend.get(k.lineage_id or k.id, 0.0)), 2),
                "expires_at": k.expires_at.isoformat() if k.expires_at else None,
            }
            for k in keys
        ],
        "policies": [
            {
                "name": p.name,
                "description": p.description,
                "mode": p.mode,
                "points": list(p.points or []),
            }
            for p in live
        ],
        "decisions": [
            {
                "at": d.at.isoformat(),
                "policy": names_by_id.get(d.policy_id, d.policy_id),
                "mode": d.mode,
                "action": d.action,
                "reasons": [str(r)[:200] for r in (d.reasons or [])][:3],
                "model": d.model,
                "target": d.target,
            }
            for d in decisions
        ],
        "apps": sorted(seen.values(), key=lambda r: r["name"].lower()),
        "record": {
            "enabled": settings.discovery_enabled,
            "retention_days": settings.discovery_retention_days,
        },
    }
