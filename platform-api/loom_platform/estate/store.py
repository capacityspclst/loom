"""Keep findings, score risk and shape the AI estate views."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import EstateApp, EstateUse, now
from . import catalog

STATUSES = ("discovered", "sanctioned", "onboarded", "blocked", "ignored")
DATA_SCOPES = ("Mail.", "Calendars.", "Files.", "Sites.", "Notes.", "Chat.", "ChannelMessage.", "OnlineMeeting")


def _aware(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=UTC) if dt is not None and dt.tzinfo is None else dt


def _parse(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return _aware(value)
    if not value:
        return None
    try:
        return _aware(datetime.fromisoformat(str(value).replace("Z", "+00:00")))
    except ValueError:
        return None


async def ingest(session: AsyncSession, observations: list[dict[str, Any]]) -> tuple[int, int]:
    """Merge observations into the estate. Returns (apps seen, apps new)."""
    apps: dict[str, EstateApp] = {a.id: a for a in (await session.scalars(select(EstateApp))).all()}
    uses: dict[tuple[str, str, str], EstateUse] = {
        (u.app_id, u.user, u.source): u for u in (await session.scalars(select(EstateUse))).all()
    }
    seen: set[str] = set()
    new = 0
    stamp = now()
    for o in observations:
        app_id = str(o.get("app_id") or "")[:100]
        if not app_id:
            continue
        known = catalog.get(app_id)
        first = _parse(o.get("first_seen")) or stamp
        last = _parse(o.get("last_seen")) or stamp
        app = apps.get(app_id)
        if app is None:
            app = EstateApp(
                id=app_id,
                name=(known.name if known else str(o.get("app_name") or app_id))[:200],
                category=known.category if known else "unknown",
                status="discovered",
                first_seen=first,
                last_seen=last,
                entra_apps=[],
                scopes=[],
            )
            session.add(app)
            apps[app_id] = app
            new += 1
        seen.add(app_id)
        app.first_seen = min(_aware(app.first_seen) or first, first)
        app.last_seen = max(_aware(app.last_seen) or last, last)
        sp = o.get("entra_sp_id")
        if sp:
            entry = {
                "id": sp,
                "app_id": o.get("entra_app_id") or "",
                "name": o.get("entra_name") or app.name,
                "enabled": bool(o.get("enabled", True)),
            }
            app.entra_apps = [e for e in (app.entra_apps or []) if e.get("id") != sp] + [entry]
        if o.get("scopes"):
            app.scopes = sorted(set(app.scopes or []) | set(o["scopes"]))
        if o.get("org_wide"):
            app.org_consent = True
        if o.get("source") == "entra-app":
            continue  # the app exists in the tenant; no person to record
        key = (app_id, str(o.get("user") or "")[:300], str(o.get("source") or "")[:120])
        use = uses.get(key)
        if use is None:
            use = EstateUse(
                app_id=key[0], user=key[1], source=key[2], first_seen=first, last_seen=last, events=0, bytes=0
            )
            session.add(use)
            uses[key] = use
        # A rescan of the same window must not double-count: keep the larger.
        use.first_seen = min(_aware(use.first_seen) or first, first)
        use.last_seen = max(_aware(use.last_seen) or last, last)
        use.events = max(use.events or 0, int(o.get("events") or 0))
        use.bytes = max(use.bytes or 0, int(o.get("bytes") or 0))
    return len(seen), new


def risk(app: EstateApp, people: int) -> dict[str, Any]:
    """Exposure, 0 to 100, with the reasons a reviewer should read."""
    score = catalog.BASE_RISK.get(app.category, 30)
    reasons = [catalog.CATEGORY_NOTES.get(app.category, "")]
    data = sorted({s for s in (app.scopes or []) if s.startswith(DATA_SCOPES)})
    if data:
        score += 25
        reasons.append(f"Can read company data through Entra ID: {', '.join(data[:6])}.")
    if app.org_consent:
        score += 10
        reasons.append("An admin consented for the whole organisation.")
    if people >= 25:
        score += 15
        reasons.append(f"{people} people use it.")
    elif people >= 5:
        score += 8
        reasons.append(f"{people} people use it.")
    if app.status in ("onboarded", "sanctioned"):
        score -= 30
    if app.status == "blocked":
        score -= 40
    score = max(0, min(100, score))
    level = "high" if score >= 65 else "medium" if score >= 40 else "low"
    return {"score": score, "level": level, "reasons": [r for r in reasons if r]}


async def views(session: AsyncSession) -> list[dict[str, Any]]:
    apps = (await session.scalars(select(EstateApp))).all()
    rows = (await session.scalars(select(EstateUse))).all()
    by_app: dict[str, list[EstateUse]] = defaultdict(list)
    for u in rows:
        by_app[u.app_id].append(u)
    return [view(a, by_app.get(a.id, [])) for a in apps]


def view(app: EstateApp, uses: list[EstateUse]) -> dict[str, Any]:
    known = catalog.get(app.id)
    people = {u.user for u in uses if u.user}
    return {
        "id": app.id,
        "name": app.name,
        "vendor": known.vendor if known else "",
        "category": app.category,
        "category_name": catalog.CATEGORIES.get(app.category, app.category),
        "status": app.status,
        "owner": app.owner,
        "notes": app.notes,
        "decided_by": app.decided_by,
        "decided_at": _iso(app.decided_at),
        "first_seen": _iso(app.first_seen),
        "last_seen": _iso(app.last_seen),
        "people": len(people),
        "events": sum(u.events or 0 for u in uses),
        "bytes": sum(u.bytes or 0 for u in uses),
        "sources": sorted({u.source.split(":", 1)[0] for u in uses} | ({"entra-app"} if app.entra_apps else set())),
        "entra_apps": app.entra_apps or [],
        "scopes": app.scopes or [],
        "org_consent": app.org_consent,
        "onboard": known.onboard if known else "sanction",
        "setup": known.setup if known else "",
        "note": known.note if known and known.note else "",
        "domains": list(known.domains) if known else [],
        "key_id": app.key_id,
        "risk": risk(app, len(people)),
    }


def _iso(dt: datetime | None) -> str | None:
    dt = _aware(dt)
    return dt.isoformat() if dt else None
