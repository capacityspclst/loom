"""AI usage: everything people and apps spend on AI, through Posterra or not.

Admins add *sources* of usage outside the Posterra gateway:

- **openai / anthropic**: Posterra pulls the organisation's usage and cost reports
  with an admin key (hourly, and on demand), which shows API keys bought
  outside Posterra;
- **otlp**: another gateway or app sends OpenTelemetry GenAI spans to
  /ingest/usage/<source>/v1/traces with the source's ingest token;
- **csv**: usage exports from any other gateway or billing console.

The overview compares them with Posterra's own record of gateway calls and shows
the share of AI use and spend that goes through Posterra.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import re
import secrets as pysecrets
import zlib
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import audit
from ..auth import Principal, require_admin
from ..config import Settings, get_settings
from ..crypto import decrypt, encrypt
from ..db import UsageRow, UsageSource, get_session, now, sessions
from ..usage import csv_import, otlp, pull, store

log = logging.getLogger("loom.usage")
router = APIRouter(tags=["usage"])

KINDS = {
    "openai": "OpenAI organisation",
    "anthropic": "Anthropic organisation",
    "otlp": "OpenTelemetry (another gateway or app)",
    "csv": "Usage export (CSV)",
}
PULL_KINDS = ("openai", "anthropic")
MAX_INGEST_BYTES = 10 * 1024 * 1024
SYNC_EVERY_SECONDS = 3600


class SourceIn(BaseModel):
    kind: str = Field(pattern="^(openai|anthropic|otlp|csv)$")
    name: str = Field(min_length=1, max_length=200)
    admin_key: str = Field(default="", max_length=500)
    base_url: str = Field(default="", max_length=500)
    # The provider these spans or rows are for, when they don't say (otlp, csv)
    provider: str = Field(default="", max_length=100)
    # This organisation also holds the key Posterra's gateway uses (pull sources)
    includes_loom: bool = False


class SourcePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    enabled: bool | None = None
    admin_key: str | None = Field(default=None, max_length=500)
    base_url: str | None = Field(default=None, max_length=500)
    provider: str | None = Field(default=None, max_length=100)
    includes_loom: bool | None = None


class SyncIn(BaseModel):
    days: int = Field(default=30, ge=1, le=90)


class ImportIn(BaseModel):
    content: str = Field(min_length=1)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50] or "source"


def _hint(secret: str) -> str:
    return f"{secret[:4]}…{secret[-4:]}" if len(secret) > 12 else "set"


def _ingest_url(settings: Settings, source_id: str) -> str:
    return f"{settings.console_public_url.rstrip('/')}/ingest/usage/{source_id}"


def _out(s: UsageSource, settings: Settings) -> dict[str, Any]:
    cfg = s.config or {}
    return {
        "id": s.id,
        "name": s.name,
        "kind": s.kind,
        "kind_name": KINDS.get(s.kind, s.kind),
        "enabled": s.enabled,
        "provider": cfg.get("provider", ""),
        "base_url": cfg.get("base_url", ""),
        "includes_loom": bool(cfg.get("includes_loom")),
        "secret_set": bool(s.secret_encrypted or s.token_sha256),
        "secret_hint": s.secret_hint,
        "ingest_url": _ingest_url(settings, s.id) if s.kind == "otlp" else "",
        "last_sync_at": s.last_sync_at.isoformat() if s.last_sync_at else None,
        "last_outcome": s.last_outcome,
        "last_message": s.last_message,
        "created_by": s.created_by,
    }


async def _source(session: AsyncSession, source_id: str) -> UsageSource:
    s = await session.get(UsageSource, source_id)
    if s is None:
        raise HTTPException(404, "That usage source doesn't exist.")
    return s


def _new_token() -> str:
    return "loom_ingest_" + pysecrets.token_urlsafe(32)


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ------------------------------------------------------------------ read
@router.get("/api/usage")
async def overview(
    days: int = Query(default=30, ge=1, le=90),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    _: Principal = Depends(require_admin),
) -> dict[str, Any]:
    data = await store.overview(session, days)
    sources = (await session.scalars(select(UsageSource).order_by(UsageSource.name))).all()
    return {**data, "sources": [_out(s, settings) for s in sources], "kinds": KINDS}


# ------------------------------------------------------------------ sources
@router.post("/api/usage/sources", status_code=201)
async def create_source(
    body: SourceIn,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    who: Principal = Depends(require_admin),
) -> dict[str, Any]:
    base = _slug(body.name)
    sid, n = base, 1
    while await session.get(UsageSource, sid) is not None:
        n += 1
        sid = f"{base}-{n}"
    s = UsageSource(
        id=sid,
        name=body.name.strip(),
        kind=body.kind,
        config={
            "provider": body.provider.strip(),
            "base_url": body.base_url.strip(),
            "includes_loom": body.includes_loom,
        },
        created_by=who.username,
    )
    token = ""
    if body.kind in PULL_KINDS:
        if not body.admin_key.strip():
            raise HTTPException(400, "Add the organisation's admin key, so Posterra can read its usage.")
        s.secret_encrypted = encrypt(settings.encryption_key, body.admin_key.strip())
        s.secret_hint = _hint(body.admin_key.strip())
    if body.kind == "otlp":
        token = _new_token()
        s.token_sha256, s.secret_hint = _sha(token), _hint(token)
    session.add(s)
    await session.commit()
    await audit.record(who.username, "usage.source.create", sid, {"kind": body.kind, "name": s.name})
    out = _out(s, settings)
    if token:
        out["ingest_token"] = token
    return out


@router.patch("/api/usage/sources/{source_id}")
async def update_source(
    source_id: str,
    body: SourcePatch,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    who: Principal = Depends(require_admin),
) -> dict[str, Any]:
    s = await _source(session, source_id)
    cfg = dict(s.config or {})
    if body.name is not None:
        s.name = body.name.strip()
    if body.enabled is not None:
        s.enabled = body.enabled
    for f in ("base_url", "provider"):
        v = getattr(body, f)
        if v is not None:
            cfg[f] = v.strip()
    if body.includes_loom is not None:
        cfg["includes_loom"] = body.includes_loom
    s.config = cfg
    if body.admin_key and s.kind in PULL_KINDS:
        s.secret_encrypted = encrypt(settings.encryption_key, body.admin_key.strip())
        s.secret_hint = _hint(body.admin_key.strip())
    await session.commit()
    changed = [f for f, v in body.model_dump().items() if v is not None and f != "admin_key"]
    await audit.record(
        who.username, "usage.source.update", source_id, {"changed": changed + (["admin_key"] if body.admin_key else [])}
    )
    return _out(s, settings)


@router.delete("/api/usage/sources/{source_id}")
async def delete_source(
    source_id: str, session: AsyncSession = Depends(get_session), who: Principal = Depends(require_admin)
) -> dict[str, Any]:
    s = await _source(session, source_id)
    await session.execute(delete(UsageRow).where(UsageRow.source_id == source_id))
    await session.delete(s)
    await session.commit()
    await audit.record(who.username, "usage.source.delete", source_id, {"kind": s.kind})
    return {"ok": True}


@router.post("/api/usage/sources/{source_id}/token")
async def rotate_token(
    source_id: str,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    who: Principal = Depends(require_admin),
) -> dict[str, Any]:
    s = await _source(session, source_id)
    if s.kind != "otlp":
        raise HTTPException(400, "Only OpenTelemetry sources have an ingest token.")
    token = _new_token()
    s.token_sha256, s.secret_hint = _sha(token), _hint(token)
    await session.commit()
    await audit.record(who.username, "usage.source.token", source_id)
    return {**_out(s, settings), "ingest_token": token}


async def sync_source(session: AsyncSession, s: UsageSource, settings: Settings, days: int) -> tuple[bool, str]:
    try:
        key = decrypt(settings.encryption_key, s.secret_encrypted) if s.secret_encrypted else ""
        rows = await pull.pull(s.kind, key, days, (s.config or {}).get("base_url", ""))
        await store.replace_window(session, s.id, rows, store.first_day(days))
        ok, msg = True, f"Read {len(rows)} daily rows for the last {days} days."
    except pull.PullError as exc:
        ok, msg = False, str(exc)
    except Exception as exc:  # noqa: BLE001
        ok, msg = False, f"Unexpected error: {exc.__class__.__name__}"
        log.warning("usage sync of %s failed: %s", s.id, exc)
    s.last_sync_at, s.last_outcome, s.last_message = now(), "ok" if ok else "failed", msg
    await session.commit()
    return ok, msg


@router.post("/api/usage/sources/{source_id}/sync")
async def sync(
    source_id: str,
    body: SyncIn,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    who: Principal = Depends(require_admin),
) -> dict[str, Any]:
    s = await _source(session, source_id)
    if s.kind not in PULL_KINDS:
        raise HTTPException(400, "Only provider organisations are read on demand. Other sources send or import usage.")
    ok, msg = await sync_source(session, s, settings, body.days)
    await audit.record(
        who.username, "usage.source.sync", source_id, {"days": body.days, "message": msg}, "ok" if ok else "failed"
    )
    if not ok:
        raise HTTPException(502, msg)
    return _out(s, settings)


@router.post("/api/usage/sources/{source_id}/import")
async def import_rows(
    source_id: str,
    body: ImportIn,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    who: Principal = Depends(require_admin),
) -> dict[str, Any]:
    s = await _source(session, source_id)
    if s.kind != "csv":
        raise HTTPException(400, "Import usage exports into a CSV source.")
    try:
        rows, lines = csv_import.parse(body.content, (s.config or {}).get("provider", ""))
    except csv_import.ImportError_ as exc:
        raise HTTPException(400, str(exc)) from exc
    await store.add(session, s.id, rows)
    s.last_sync_at, s.last_outcome = now(), "ok"
    s.last_message = f"Imported {lines} lines as {len(rows)} daily rows."
    await session.commit()
    await audit.record(who.username, "usage.source.import", source_id, {"lines": lines, "rows": len(rows)})
    return _out(s, settings)


# ------------------------------------------------------------------ push
@router.post("/ingest/usage/{source_id}/v1/traces", include_in_schema=False)
async def ingest(source_id: str, request: Request, session: AsyncSession = Depends(get_session)) -> JSONResponse:
    """OTLP/HTTP trace export (protobuf or JSON, optionally gzipped). Only the
    GenAI usage attributes are read; span content is never stored."""
    s = await session.get(UsageSource, source_id)
    auth = request.headers.get("authorization", "")
    token = auth[7:].strip() if auth.lower().startswith("bearer ") else request.headers.get("x-loom-ingest-token", "")
    if s is None or s.kind != "otlp" or not s.token_sha256 or not hmac.compare_digest(_sha(token), s.token_sha256):
        return JSONResponse({"detail": "Unknown source or wrong ingest token."}, status_code=401)
    if not s.enabled:
        return JSONResponse({"detail": "This usage source is switched off."}, status_code=403)
    body = await request.body()
    if len(body) > MAX_INGEST_BYTES:
        return JSONResponse({"detail": "Export batches up to 10 MB."}, status_code=413)
    if request.headers.get("content-encoding", "").lower() == "gzip":
        # Bounded, so a small compressed body can't expand without limit.
        inflate = zlib.decompressobj(16 + zlib.MAX_WBITS)
        try:
            body = inflate.decompress(body, 4 * MAX_INGEST_BYTES)
        except zlib.error:
            return JSONResponse({"detail": "The body isn't valid gzip."}, status_code=400)
        if inflate.unconsumed_tail:
            return JSONResponse({"detail": "Export batches up to 40 MB uncompressed."}, status_code=413)
    try:
        data = otlp.decode(body, request.headers.get("content-type", ""))
    except otlp.OtlpError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=400)
    rows, spans = otlp.rows(data, (s.config or {}).get("provider", ""))
    await store.add(session, s.id, rows)
    s.last_sync_at, s.last_outcome, s.last_message = now(), "ok", f"Last batch: {spans} GenAI spans."
    await session.commit()
    # OTLP/HTTP success: an empty ExportTraceServiceResponse
    return JSONResponse({}, status_code=200)


# ------------------------------------------------------------------ schedule
async def sync_loop() -> None:
    """Read every provider organisation hourly: the last 3 days, which covers
    late billing, or 30 days the first time."""
    while True:
        await asyncio.sleep(60)
        try:
            settings = get_settings()
            async with sessions()() as session:
                due = (
                    await session.scalars(
                        select(UsageSource).where(UsageSource.enabled.is_(True), UsageSource.kind.in_(PULL_KINDS))
                    )
                ).all()
                for s in due:
                    last = s.last_sync_at
                    if last is not None and last.tzinfo is None:
                        last = last.replace(tzinfo=now().tzinfo)
                    if last is not None and (now() - last).total_seconds() < SYNC_EVERY_SECONDS:
                        continue
                    ok, msg = await sync_source(session, s, settings, 3 if s.last_outcome == "ok" else 30)
                    if not ok:
                        log.warning("usage source %s: %s", s.id, msg)
        except Exception as exc:  # noqa: BLE001
            log.warning("usage sync loop: %s", exc)
