"""OpenTelemetry GenAI spans (OTLP/HTTP, protobuf or JSON) to usage rows.

Reads the GenAI semantic conventions: gen_ai.provider.name (or the older
gen_ai.system), gen_ai.response.model or gen_ai.request.model, and
gen_ai.usage.input_tokens / output_tokens (or the older prompt_tokens /
completion_tokens). Who used it comes from enduser.id or user.id, else the resource's
service.name.
Spans without a GenAI model are ignored. Prompt and response content in a
span is never read or kept.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

PROVIDER_KEYS = ("gen_ai.provider.name", "gen_ai.system")
MODEL_KEYS = ("gen_ai.response.model", "gen_ai.request.model")
INPUT_KEYS = ("gen_ai.usage.input_tokens", "gen_ai.usage.prompt_tokens")
OUTPUT_KEYS = ("gen_ai.usage.output_tokens", "gen_ai.usage.completion_tokens")
# Not in the conventions; some gateways add a cost attribute (in USD).
COST_KEYS = ("gen_ai.usage.cost", "gen_ai.usage.cost_usd", "llm.usage.cost")
PRINCIPAL_KEYS = ("enduser.id", "user.id", "gen_ai.user.id", "loom.principal")


class OtlpError(ValueError):
    pass


def _value(v: dict[str, Any]) -> Any:
    for k in ("stringValue", "intValue", "doubleValue", "boolValue"):
        if k in v:
            return v[k]
    return None


def _attrs(items: list[dict[str, Any]] | None) -> dict[str, Any]:
    return {a.get("key", ""): _value(a.get("value") or {}) for a in items or []}


def _first(attrs: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for k in keys:
        if attrs.get(k) not in (None, ""):
            return attrs[k]
    return None


def _int(v: Any) -> int:
    try:
        return max(0, int(float(v)))
    except (TypeError, ValueError):
        return 0


def decode(body: bytes, content_type: str) -> dict[str, Any]:
    """An ExportTraceServiceRequest as a dict, from protobuf or JSON."""
    if "json" in (content_type or ""):
        try:
            return json.loads(body or b"{}")
        except ValueError as exc:
            raise OtlpError(f"Not valid OTLP JSON: {exc}") from exc
    from google.protobuf import json_format
    from google.protobuf.message import DecodeError
    from opentelemetry.proto.collector.trace.v1 import trace_service_pb2

    msg = trace_service_pb2.ExportTraceServiceRequest()
    try:
        msg.ParseFromString(body or b"")
    except DecodeError as exc:
        raise OtlpError("Not a valid OTLP protobuf trace export.") from exc
    return json_format.MessageToDict(msg)


def rows(request: dict[str, Any], default_provider: str = "") -> tuple[list[dict[str, Any]], int]:
    """Daily usage rows from an export, and the number of GenAI spans in it."""
    agg: dict[tuple[str, str, str, str], dict[str, Any]] = defaultdict(
        lambda: {"requests": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "cost_known": False}
    )
    spans = 0
    for rs in request.get("resourceSpans") or []:
        resource = _attrs((rs.get("resource") or {}).get("attributes"))
        service = str(resource.get("service.name") or "")
        for ss in rs.get("scopeSpans") or []:
            for span in ss.get("spans") or []:
                attrs = _attrs(span.get("attributes"))
                model = _first(attrs, MODEL_KEYS)
                if not model:
                    continue
                spans += 1
                provider = str(_first(attrs, PROVIDER_KEYS) or default_provider or "unknown")
                principal = str(_first(attrs, PRINCIPAL_KEYS) or service)
                nanos = _int(span.get("startTimeUnixNano"))
                at = datetime.fromtimestamp(nanos / 1e9, UTC) if nanos else datetime.now(UTC)
                key = (at.strftime("%Y-%m-%d"), provider[:100], str(model)[:300], principal[:300])
                row = agg[key]
                row["requests"] += 1
                row["input_tokens"] += _int(_first(attrs, INPUT_KEYS))
                row["output_tokens"] += _int(_first(attrs, OUTPUT_KEYS))
                cost = _first(attrs, COST_KEYS)
                if cost is not None:
                    try:
                        row["cost_usd"] += float(cost)
                        row["cost_known"] = True
                    except (TypeError, ValueError):
                        pass
    out = [
        {"day": d, "provider": p, "model": m, "principal": u, "kind": "usage", **v} for (d, p, m, u), v in agg.items()
    ]
    return out, spans
