"""Policy decisions for Loom's control points, and replay against past calls."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..db import Alias, Model, ModelServer, Policy, PolicyDecision, PromptRecord, now, sessions
from ..usage.store import _provider
from . import detect
from .engine import NotLoaded, Opa, PolicyError, RegoCpp, package_name

log = logging.getLogger("loom.policy")

LIVE = ("enforce", "monitor")
SYNC_SECONDS = 5.0
LOCATION_SECONDS = 30.0
MAX_EXAMPLES = 200

_engine: Opa | RegoCpp | None = None
_loaded: str | None = None
_live: dict[str, tuple[str, int]] = {}  # id -> (mode, version)
_checked = 0.0
_lock = asyncio.Lock()
_locations: dict[str, tuple[float, str, list[str]]] = {}
_replays: dict[str, asyncio.Task[None]] = {}


def engine() -> Opa | RegoCpp:
    global _engine
    if _engine is None:
        url = get_settings().opa_url
        _engine = Opa(url) if url else RegoCpp()
    return _engine


def set_engine(e: Opa | RegoCpp | None) -> None:
    """Tests choose the evaluator."""
    global _engine, _loaded, _checked
    _engine, _loaded, _checked = e, None, 0.0
    _live.clear()
    _locations.clear()


async def sync(session: AsyncSession, force: bool = False) -> dict[str, tuple[str, int]]:
    """Load live policies into the evaluator when they changed (checked every few seconds)."""
    global _loaded, _checked
    if not force and time.monotonic() - _checked < SYNC_SECONDS and _loaded is not None:
        return _live
    async with _lock:
        rows = (
            await session.execute(
                select(Policy.id, Policy.mode, Policy.version, Policy.rego).where(
                    Policy.mode.in_(LIVE), Policy.rego != ""
                )
            )
        ).all()
        sig = hashlib.sha256(repr(sorted((r.id, r.mode, r.version) for r in rows)).encode()).hexdigest()
        if force or sig != _loaded:
            await engine().load({r.id: r.rego for r in rows})
            _live.clear()
            _live.update({r.id: (r.mode, r.version) for r in rows})
            _loaded = sig
        _checked = time.monotonic()
    return _live


async def model_location(session: AsyncSession, alias: str) -> tuple[str, list[str]]:
    """Where a model alias can send a call: "local", "cloud" or "" (unknown),
    and the cloud providers. Fallback aliases count, since the gateway may use them."""
    hit = _locations.get(alias)
    if hit and time.monotonic() - hit[0] < LOCATION_SECONDS:
        return hit[1], hit[2]
    aliases = {a.name: a for a in (await session.scalars(select(Alias))).all()}
    seen, todo, model_ids = set(), [alias], []
    while todo:
        name = todo.pop()
        a = aliases.get(name)
        if a is None or name in seen:
            continue
        seen.add(name)
        model_ids += list(a.model_ids or [])
        for f in a.fallbacks or []:
            todo += [f] if isinstance(f, str) else list(f.values()) if isinstance(f, dict) else []
    kinds: list[str] = []
    providers: set[str] = set()
    if model_ids:
        rows = (
            await session.execute(
                select(ModelServer.kind, ModelServer.id)
                .join(Model, Model.server_id == ModelServer.id)
                .where(Model.id.in_(model_ids))
            )
        ).all()
        from ..db import ProviderConfig

        cloud_ids = [sid for kind, sid in rows if kind == "cloud"]
        kinds = [kind for kind, _ in rows]
        if cloud_ids:
            providers = {
                _provider(p)
                for p in (
                    await session.scalars(
                        select(ProviderConfig.provider).where(ProviderConfig.server_id.in_(cloud_ids))
                    )
                )
            }
    where = "cloud" if "cloud" in kinds else "local" if kinds else ""
    _locations[alias] = (time.monotonic(), where, sorted(providers))
    return where, sorted(providers)


def build_input(
    *,
    point: str,
    text: str,
    user: str = "",
    workspace: str = "",
    key: str = "",
    agent: str = "",
    model: str = "",
    model_location: str = "",
    providers: list[str] | None = None,
    call_type: str = "",
    findings: detect.Findings | None = None,
) -> dict[str, Any]:
    f = findings or detect.scan(text)
    return {
        "point": point,
        "user": user,
        "workspace": workspace,
        "key": key,
        "agent": agent,
        "model": model,
        "model_location": model_location,
        "providers": providers or [],
        "call_type": call_type,
        "text": text[: detect.MAX_TEXT],
        "detections": f.as_input(),
    }


@dataclass
class Decision:
    action: str = "allow"  # allow | deny | redact
    reasons: list[str] = field(default_factory=list)
    redact: set[str] = field(default_factory=set)
    hits: list[dict[str, Any]] = field(default_factory=list)  # per policy, incl. monitor


async def decide(session: AsyncSession, inp: dict[str, Any]) -> Decision:
    live = await sync(session)
    d = Decision()
    if not live:
        return d
    point = inp.get("point", "gateway")
    try:
        results = await engine().evaluate(inp)
    except NotLoaded:
        live = await sync(session, force=True)
        results = await engine().evaluate(inp)
    by_package = {package_name(pid): pid for pid in live}
    for pkg, r in sorted(results.items()):
        pid = by_package.get(pkg, pkg)
        mode, version = live.get(pid, ("", 0))
        if not mode or not (r["deny"] or r["redact"]):
            continue
        d.hits.append({"policy": pid, "version": version, "mode": mode, "deny": r["deny"], "redact": r["redact"]})
        if mode != "enforce":
            continue
        d.reasons += r["deny"]
        if point == "gateway":
            d.redact |= set(r["redact"])
    if d.reasons:
        d.action = "deny"
    elif d.redact:
        d.action = "redact"
    return d


async def log_decision(session: AsyncSession, inp: dict[str, Any], d: Decision) -> None:
    for h in d.hits:
        for action, reasons in (("deny", h["deny"]), ("redact", h["redact"])):
            if reasons:
                session.add(
                    PolicyDecision(
                        point=inp.get("point", "gateway"),
                        policy_id=h["policy"],
                        policy_version=h["version"],
                        mode=h["mode"],
                        action=action,
                        reasons=list(reasons)[:20],
                        user=inp.get("user", "")[:200],
                        key=inp.get("key", "")[:200],
                        workspace=inp.get("workspace", "")[:200],
                        agent=inp.get("agent", "")[:300],
                        model=inp.get("model", "")[:300],
                    )
                )
    if d.hits:
        await session.commit()


# --------------------------------------------------------------- replay
def draft_sha(body: str) -> str:
    return hashlib.sha256(body.encode()).hexdigest()[:16]


def record_input(r: PromptRecord) -> dict[str, Any] | None:
    if r.purged_at is not None:
        return None
    text = detect.message_text(r.prompt)
    prov = _provider(r.provider)
    return build_input(
        point="gateway",
        text=text,
        user=r.user,
        workspace=r.workspace,
        key=r.key_alias,
        agent=r.agent_name,
        model=r.model_alias or r.model,
        model_location="local" if prov == "local" else "cloud" if r.provider else "",
        providers=[] if prov == "local" or not r.provider else [prov],
        call_type=r.call_type,
    )


async def run_replay(policy_id: str, body: str, days: int, by: str) -> dict[str, Any]:
    """Evaluate a draft against the prompt record for the last `days` days."""
    settings = get_settings()
    since = datetime.now(UTC) - timedelta(days=days)
    async with sessions()() as session:
        q = (
            select(PromptRecord)
            .where(PromptRecord.received_at >= since)
            .order_by(PromptRecord.received_at.desc())
            .limit(settings.policy_replay_max_records + 1)
        )
        records = list((await session.scalars(q)).all())
    capped = len(records) > settings.policy_replay_max_records
    records = records[: settings.policy_replay_max_records]
    usable = [(r, inp) for r in records if (inp := record_input(r)) is not None]
    results = await engine().try_draft(policy_id, body, [inp for _, inp in usable]) if usable else []

    denied = redacted = 0
    reasons: Counter[str] = Counter()
    entities: Counter[str] = Counter()
    by_user: Counter[str] = Counter()
    by_workspace: Counter[str] = Counter()
    examples = []
    for (r, _), res in zip(usable, results, strict=True):
        if not (res["deny"] or res["redact"]):
            continue
        if res["deny"]:
            denied += 1
            reasons.update(res["deny"])
        else:
            redacted += 1
        entities.update(res["redact"])
        by_user[r.user or r.key_alias or "(unknown)"] += 1
        by_workspace[r.workspace or "(none)"] += 1
        if len(examples) < MAX_EXAMPLES:
            examples.append(
                {
                    "record_id": r.record_id,
                    "at": r.received_at.isoformat() if r.received_at else None,
                    "user": r.user,
                    "key": r.key_alias,
                    "workspace": r.workspace,
                    "agent": r.agent_name,
                    "model": r.model_alias or r.model,
                    "deny": res["deny"],
                    "redact": res["redact"],
                }
            )
    oldest = min((r.received_at for r in records), default=None)
    return {
        "status": "done",
        "sha": draft_sha(body),
        "days": days,
        "by": by,
        "finished_at": now().isoformat(),
        "from": oldest.isoformat() if oldest else since.isoformat(),
        "records": len(records),
        "evaluated": len(usable),
        "purged": len(records) - len(usable),
        "capped": capped,
        "denied": denied,
        "redacted": redacted,
        "reasons": [{"reason": k, "count": v} for k, v in reasons.most_common(20)],
        "entities": [{"entity": k, "count": v} for k, v in entities.most_common(20)],
        "by_user": [{"name": k, "count": v} for k, v in by_user.most_common(10)],
        "by_workspace": [{"name": k, "count": v} for k, v in by_workspace.most_common(10)],
        "examples": examples,
    }


def start_replay(policy_id: str, body: str, days: int, by: str) -> None:
    """Run a replay in the background; the result lands on the policy."""

    async def job() -> None:
        try:
            result = await run_replay(policy_id, body, days, by)
        except PolicyError as exc:
            result = {"status": "failed", "sha": draft_sha(body), "days": days, "by": by, "message": str(exc)}
        except Exception as exc:  # keep the policy usable whatever happened
            log.exception("replay of %s failed", policy_id)
            result = {"status": "failed", "sha": draft_sha(body), "days": days, "by": by, "message": str(exc)[:500]}
        async with sessions()() as session:
            p = await session.get(Policy, policy_id)
            if p is not None:
                p.last_replay = result
                await session.commit()

    old = _replays.get(policy_id)
    if old and not old.done():
        old.cancel()
    _replays[policy_id] = asyncio.create_task(job())


async def wait_for_replay(policy_id: str) -> None:
    """Tests wait for the background replay."""
    t = _replays.get(policy_id)
    if t:
        await t
