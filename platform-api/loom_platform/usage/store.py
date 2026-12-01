"""Keep outside usage rows and compare them with Posterra's own gateway record."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import PromptRecord, UsageRow, UsageSource

KEY = ("day", "provider", "model", "principal", "kind")


async def replace_window(session: AsyncSession, source_id: str, rows: list[dict[str, Any]], first_day: str) -> int:
    """A pull reports whole days: replace what we had for those days."""
    await session.execute(delete(UsageRow).where(UsageRow.source_id == source_id, UsageRow.day >= first_day))
    for r in _merge(rows):
        session.add(UsageRow(source_id=source_id, **r))
    return len(rows)


async def add(session: AsyncSession, source_id: str, rows: list[dict[str, Any]]) -> int:
    """Pushed spans and imports add to what's there."""
    if not rows:
        return 0
    days = sorted({r["day"] for r in rows})
    existing = (
        await session.scalars(select(UsageRow).where(UsageRow.source_id == source_id, UsageRow.day.in_(days)))
    ).all()
    index = {tuple(getattr(e, k) for k in KEY): e for e in existing}
    for r in _merge(rows):
        e = index.get(tuple(r[k] for k in KEY))
        if e is None:
            e = UsageRow(source_id=source_id, **r)
            session.add(e)
            index[tuple(r[k] for k in KEY)] = e
            continue
        e.requests += r["requests"]
        e.input_tokens += r["input_tokens"]
        e.output_tokens += r["output_tokens"]
        e.cost_usd += r["cost_usd"]
        e.cost_known = e.cost_known or r["cost_known"]
    return len(rows)


def _merge(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: dict[tuple[Any, ...], dict[str, Any]] = {}
    for r in rows:
        r = {
            "day": str(r.get("day") or "")[:10],
            "provider": str(r.get("provider") or "")[:100],
            "model": str(r.get("model") or "")[:300],
            "principal": str(r.get("principal") or "")[:300],
            "kind": r.get("kind") or "usage",
            "requests": int(r.get("requests") or 0),
            "input_tokens": int(r.get("input_tokens") or 0),
            "output_tokens": int(r.get("output_tokens") or 0),
            "cost_usd": float(r.get("cost_usd") or 0.0),
            "cost_known": bool(r.get("cost_known")),
        }
        if not r["day"]:
            continue
        k = tuple(r[x] for x in KEY)
        if k in out:
            for f in ("requests", "input_tokens", "output_tokens", "cost_usd"):
                out[k][f] += r[f]
            out[k]["cost_known"] = out[k]["cost_known"] or r["cost_known"]
        else:
            out[k] = r
    return list(out.values())


def first_day(days: int) -> str:
    return (datetime.now(UTC) - timedelta(days=max(1, days) - 1)).strftime("%Y-%m-%d")


def _provider(name: str) -> str:
    """One name per provider, whatever each source calls it."""
    n = (name or "").lower()
    for k, v in (
        ("azure", "azure"),
        ("bedrock", "aws.bedrock"),
        ("vertex", "gcp.vertex_ai"),
        ("gemini", "gcp.gemini"),
        ("anthropic", "anthropic"),
        ("openai", "openai"),
        ("mistral", "mistral_ai"),
        ("groq", "groq"),
        ("xai", "x_ai"),
        ("ollama", "local"),
        ("hosted_vllm", "local"),
        ("vllm", "local"),
    ):
        if k in n:
            return v
    return n or "unknown"


async def _loom(
    session: AsyncSession, since: datetime
) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, float]]]:
    """Posterra gateway use from the prompt record: by provider, and by day."""
    by_provider: dict[str, dict[str, float]] = defaultdict(lambda: {"requests": 0, "tokens": 0, "cost_usd": 0.0})
    q = (
        select(
            PromptRecord.provider,
            func.count(),
            func.coalesce(func.sum(PromptRecord.prompt_tokens + PromptRecord.completion_tokens), 0),
            func.coalesce(func.sum(PromptRecord.cost), 0.0),
        )
        .where(PromptRecord.received_at >= since)
        .group_by(PromptRecord.provider)
    )
    for provider, n, tokens, cost in (await session.execute(q)).all():
        p = by_provider[_provider(provider)]
        p["requests"] += n
        p["tokens"] += int(tokens)
        p["cost_usd"] += float(cost)
    by_day: dict[str, dict[str, float]] = defaultdict(lambda: {"tokens": 0, "cost_usd": 0.0})
    day = func.date(PromptRecord.received_at)
    q2 = (
        select(
            day,
            func.coalesce(func.sum(PromptRecord.prompt_tokens + PromptRecord.completion_tokens), 0),
            func.coalesce(func.sum(PromptRecord.cost), 0.0),
        )
        .where(PromptRecord.received_at >= since)
        .group_by(day)
    )
    for d, tokens, cost in (await session.execute(q2)).all():
        by_day[str(d)[:10]] = {"tokens": int(tokens), "cost_usd": float(cost)}
    return by_provider, by_day


def _share(loom: float, outside: float) -> float | None:
    total = loom + outside
    return round(loom / total, 4) if total > 0 else None


async def overview(session: AsyncSession, days: int) -> dict[str, Any]:
    start = first_day(days)
    since = datetime.fromisoformat(start).replace(tzinfo=UTC)
    loom_by_provider, loom_by_day = await _loom(session, since)
    sources = {s.id: s for s in (await session.scalars(select(UsageSource))).all()}
    rows = (await session.scalars(select(UsageRow).where(UsageRow.day >= start))).all()

    # A provider organisation that also holds Posterra's own gateway key reports
    # Posterra's traffic too: take Posterra's share for that provider back out.
    overlap = {
        _provider(s.kind): s.id
        for s in sources.values()
        if (s.config or {}).get("includes_loom") and s.kind in ("openai", "anthropic")
    }

    by_source: dict[str, dict[str, Any]] = {}
    by_provider: dict[str, dict[str, float]] = defaultdict(
        lambda: {"loom_tokens": 0, "loom_cost_usd": 0.0, "outside_tokens": 0, "outside_cost_usd": 0.0}
    )
    by_day: dict[str, dict[str, float]] = defaultdict(
        lambda: {"loom_tokens": 0, "loom_cost_usd": 0.0, "outside_tokens": 0, "outside_cost_usd": 0.0}
    )
    who: dict[tuple[str, str, str], dict[str, Any]] = {}
    models: dict[tuple[str, str], dict[str, float]] = defaultdict(lambda: {"tokens": 0, "cost_usd": 0.0, "requests": 0})
    for r in rows:
        src = sources.get(r.source_id)
        if src is None or not src.enabled:
            continue
        tokens = r.input_tokens + r.output_tokens
        prov = _provider(r.provider)
        s = by_source.setdefault(
            r.source_id,
            {
                "id": src.id,
                "name": src.name,
                "kind": src.kind,
                "requests": 0,
                "tokens": 0,
                "cost_usd": 0.0,
                "cost_known": False,
            },
        )
        s["requests"] += r.requests
        s["tokens"] += tokens
        s["cost_usd"] += r.cost_usd
        s["cost_known"] = s["cost_known"] or r.cost_known
        by_provider[prov]["outside_tokens"] += tokens
        by_provider[prov]["outside_cost_usd"] += r.cost_usd
        by_day[r.day]["outside_tokens"] += tokens
        by_day[r.day]["outside_cost_usd"] += r.cost_usd
        if r.kind == "usage":
            m = models[(prov, r.model)]
            m["tokens"] += tokens
            m["requests"] += r.requests
            m["cost_usd"] += r.cost_usd
            if r.principal:
                w = who.setdefault(
                    (r.source_id, prov, r.principal),
                    {
                        "source": src.name,
                        "provider": prov,
                        "principal": r.principal,
                        "tokens": 0,
                        "requests": 0,
                        "cost_usd": 0.0,
                    },
                )
                w["tokens"] += tokens
                w["requests"] += r.requests
                w["cost_usd"] += r.cost_usd

    for prov, v in loom_by_provider.items():
        by_provider[prov]["loom_tokens"] += v["tokens"]
        by_provider[prov]["loom_cost_usd"] += v["cost_usd"]
        if prov in overlap:
            # Never below zero: the provider may bill a day later than Posterra records.
            src = by_source.get(overlap[prov])
            t = min(v["tokens"], by_provider[prov]["outside_tokens"])
            c = min(v["cost_usd"], by_provider[prov]["outside_cost_usd"])
            by_provider[prov]["outside_tokens"] -= t
            by_provider[prov]["outside_cost_usd"] -= c
            if src:
                src["tokens"] -= min(t, src["tokens"])
                src["cost_usd"] -= min(c, src["cost_usd"])
                src["loom_removed"] = {"tokens": t, "cost_usd": c}
    for d, v in loom_by_day.items():
        by_day[d]["loom_tokens"] += v["tokens"]
        by_day[d]["loom_cost_usd"] += v["cost_usd"]

    loom_tokens = sum(v["tokens"] for v in loom_by_provider.values())
    loom_cost = sum(v["cost_usd"] for v in loom_by_provider.values())
    loom_requests = sum(v["requests"] for v in loom_by_provider.values())
    out_tokens = sum(v["outside_tokens"] for v in by_provider.values())
    out_cost = sum(v["outside_cost_usd"] for v in by_provider.values())
    out_requests = sum(s["requests"] for s in by_source.values())
    return {
        "period": {"days": days, "from": start},
        "totals": {
            "loom": {"requests": loom_requests, "tokens": loom_tokens, "cost_usd": round(loom_cost, 4)},
            "outside": {"requests": out_requests, "tokens": out_tokens, "cost_usd": round(out_cost, 4)},
            "share_through_loom": {
                "by_cost": _share(loom_cost, out_cost),
                "by_tokens": _share(loom_tokens, out_tokens),
            },
        },
        "daily": [{"day": d, **{k: round(v, 4) for k, v in by_day[d].items()}} for d in sorted(by_day)],
        "by_source": sorted(by_source.values(), key=lambda s: (-s["cost_usd"], -s["tokens"])),
        "by_provider": sorted(
            ({"provider": p, **{k: round(x, 4) for k, x in v.items()}} for p, v in by_provider.items()),
            key=lambda p: (
                -(p["loom_cost_usd"] + p["outside_cost_usd"]) - (p["loom_tokens"] + p["outside_tokens"]) / 1e9
            ),
        ),
        "top_models": sorted(
            ({"provider": p, "model": m, **v} for (p, m), v in models.items()), key=lambda x: -x["tokens"]
        )[:15],
        "top_principals": sorted(who.values(), key=lambda x: (-x["cost_usd"], -x["tokens"]))[:20],
        "overlap_providers": sorted(overlap),
    }
