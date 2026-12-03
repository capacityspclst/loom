"""Value: what AI bought. Use cases group AI cost by business purpose, and
outcomes (tickets resolved, documents drafted) turn that cost into cost per
outcome, value and return on investment (value/compute.py).

Outcomes can be recorded on the page or posted by another system, for example
a ServiceNow flow that counts the tickets an agent resolved each day.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import audit
from ..auth import Principal, require_admin
from ..db import UseCase, UseCaseOutcome, get_session
from ..ledger import compute as ledger
from ..value import compute

router = APIRouter(prefix="/api/value", tags=["value"])

MONTH = r"^\d{4}-(0[1-9]|1[0-2])$"
MAX_OUTCOMES_PER_POST = 1000


class Rule(BaseModel):
    match: str
    pattern: str = Field(min_length=1, max_length=300)

    @field_validator("match")
    @classmethod
    def known(cls, v: str) -> str:
        if v not in compute.MATCHES:
            raise ValueError(f"match must be one of {', '.join(compute.MATCHES)}")
        return v


class UseCaseIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    owner: str = Field(default="", max_length=200)
    outcome_name: str = Field(default="outcome", min_length=1, max_length=100)
    measure: str = Field(default="manual", pattern="^(manual|requests)$")
    value_per_outcome_usd: float = Field(default=0.0, ge=0, le=1_000_000)
    minutes_saved_per_outcome: float = Field(default=0.0, ge=0, le=100_000)
    hourly_cost_usd: float = Field(default=60.0, ge=0, le=10_000)
    rules: list[Rule] = Field(default_factory=list, max_length=50)


class OutcomeIn(BaseModel):
    use_case_id: str = Field(min_length=1, max_length=60)
    day: str = Field(default="", pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    count: float = Field(ge=0, le=10_000_000)
    note: str = Field(default="", max_length=500)


class OutcomesIn(BaseModel):
    outcomes: list[OutcomeIn] = Field(min_length=1, max_length=MAX_OUTCOMES_PER_POST)


def _month(value: str | None) -> ledger.Month:
    try:
        return ledger.parse_month(value)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50] or "use-case"


async def _get(session: AsyncSession, case_id: str) -> UseCase:
    c = await session.get(UseCase, case_id)
    if c is None:
        raise HTTPException(404, "That use case doesn't exist.")
    return c


@router.get("")
async def overview(
    month: str | None = Query(default=None, pattern=MONTH),
    session: AsyncSession = Depends(get_session),
    _: Principal = Depends(require_admin),
) -> dict[str, Any]:
    return await compute.build(session, _month(month))


@router.post("/use-cases", status_code=201)
async def create_use_case(
    body: UseCaseIn, session: AsyncSession = Depends(get_session), who: Principal = Depends(require_admin)
) -> dict[str, Any]:
    base = sid = _slug(body.name)
    n = 1
    while await session.get(UseCase, sid) is not None:
        n += 1
        sid = f"{base}-{n}"
    position = (await session.scalar(select(func.count()).select_from(UseCase))) or 0
    c = UseCase(
        id=sid,
        **{**body.model_dump(), "rules": [r.model_dump() for r in body.rules]},
        position=position,
        created_by=who.username,
    )
    session.add(c)
    await session.commit()
    await audit.record(who.username, "value.use_case.create", sid, {"name": body.name})
    return {"id": sid}


@router.put("/use-cases/{case_id}")
async def update_use_case(
    case_id: str,
    body: UseCaseIn,
    session: AsyncSession = Depends(get_session),
    who: Principal = Depends(require_admin),
) -> dict[str, Any]:
    c = await _get(session, case_id)
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    c.rules = [r.model_dump() for r in body.rules]
    await session.commit()
    await audit.record(who.username, "value.use_case.update", case_id, {"name": body.name})
    return {"id": case_id}


@router.post("/use-cases/{case_id}/move")
async def move_use_case(
    case_id: str, session: AsyncSession = Depends(get_session), who: Principal = Depends(require_admin)
) -> dict[str, Any]:
    """Move a use case up one place. Earlier use cases get a ledger line first."""
    cases = list((await session.scalars(select(UseCase).order_by(UseCase.position, UseCase.created_at))).all())
    i = next((i for i, c in enumerate(cases) if c.id == case_id), None)
    if i is None:
        raise HTTPException(404, "That use case doesn't exist.")
    if i > 0:
        cases[i - 1], cases[i] = cases[i], cases[i - 1]
    for pos, c in enumerate(cases):
        c.position = pos
    await session.commit()
    await audit.record(who.username, "value.use_case.move", case_id, {"position": max(0, i - 1)})
    return {"ok": True}


@router.delete("/use-cases/{case_id}")
async def delete_use_case(
    case_id: str, session: AsyncSession = Depends(get_session), who: Principal = Depends(require_admin)
) -> dict[str, Any]:
    c = await _get(session, case_id)
    await session.execute(delete(UseCaseOutcome).where(UseCaseOutcome.use_case_id == case_id))
    await session.delete(c)
    await session.commit()
    await audit.record(who.username, "value.use_case.delete", case_id, {"name": c.name})
    return {"ok": True}


@router.get("/outcomes")
async def list_outcomes(
    use_case_id: str = Query(default="", max_length=60),
    month: str | None = Query(default=None, pattern=MONTH),
    session: AsyncSession = Depends(get_session),
    _: Principal = Depends(require_admin),
) -> dict[str, Any]:
    m = _month(month)
    q = select(UseCaseOutcome).where(UseCaseOutcome.day >= m.first_day, UseCaseOutcome.day <= m.last_day)
    if use_case_id:
        q = q.where(UseCaseOutcome.use_case_id == use_case_id)
    rows = (await session.scalars(q.order_by(UseCaseOutcome.day.desc(), UseCaseOutcome.id.desc()).limit(500))).all()
    return {
        "outcomes": [
            {
                "id": r.id,
                "use_case_id": r.use_case_id,
                "day": r.day,
                "count": r.count,
                "note": r.note,
                "created_by": r.created_by,
            }
            for r in rows
        ]
    }


@router.post("/outcomes", status_code=201)
async def record_outcomes(
    body: OutcomesIn | OutcomeIn,
    session: AsyncSession = Depends(get_session),
    who: Principal = Depends(require_admin),
) -> dict[str, Any]:
    """Record outcome counts: one ({use_case_id, day, count, note}) or many ({outcomes: [...]}).
    The day defaults to today (UTC)."""
    items = body.outcomes if isinstance(body, OutcomesIn) else [body]
    known = {c for c in (await session.scalars(select(UseCase.id))).all()}
    missing = sorted({o.use_case_id for o in items} - known)
    if missing:
        raise HTTPException(404, f"No use case {', '.join(missing)}.")
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    for o in items:
        day = o.day or today
        try:
            datetime.strptime(day, "%Y-%m-%d")
        except ValueError as exc:
            raise HTTPException(400, f"{day} isn't a date. Use YYYY-MM-DD.") from exc
        session.add(
            UseCaseOutcome(use_case_id=o.use_case_id, day=day, count=o.count, note=o.note, created_by=who.username)
        )
    await session.commit()
    total = sum(o.count for o in items)
    await audit.record(who.username, "value.outcomes.record", "", {"rows": len(items), "count": total})
    return {"recorded": len(items), "count": total}


@router.delete("/outcomes/{outcome_id}")
async def delete_outcome(
    outcome_id: int, session: AsyncSession = Depends(get_session), who: Principal = Depends(require_admin)
) -> dict[str, Any]:
    r = await session.get(UseCaseOutcome, outcome_id)
    if r is None:
        raise HTTPException(404, "That outcome record doesn't exist.")
    await session.delete(r)
    await session.commit()
    await audit.record(who.username, "value.outcomes.delete", str(outcome_id), {"use_case_id": r.use_case_id})
    return {"ok": True}
