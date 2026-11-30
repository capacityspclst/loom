"""Gateway adapter: LiteLLM's open source management API.

Only MIT-licensed endpoints are used (models, keys, teams, spend logs,
config/update for router settings). No license key, no key tags.

Models the Platform API manages are marked with model_info.loom_managed, so
deployments someone adds by hand in the break-glass UI are left alone.
"""

from __future__ import annotations

from typing import Any

import httpx

# Local models cost nothing, but LiteLLM budgets are counted in money. Each
# managed deployment gets a nominal price of $1 per million tokens, so an agent
# budget of N tokens is a LiteLLM max_budget of N / 1e6.
NOMINAL_COST_PER_TOKEN = 1e-6


def tokens_to_budget(tokens: int) -> float | None:
    return round(tokens * NOMINAL_COST_PER_TOKEN, 6) if tokens > 0 else None


def spend_to_tokens(spend: float | None) -> int:
    return int(round((spend or 0.0) / NOMINAL_COST_PER_TOKEN))


class GatewayError(RuntimeError):
    pass


class LiteLLM:
    def __init__(self, base_url: str, master_key: str, transport: httpx.AsyncBaseTransport | None = None):
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {master_key}"},
            timeout=30,
            transport=transport,
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def _call(self, method: str, path: str, **kw: Any) -> Any:
        try:
            r = await self._client.request(method, path, **kw)
        except httpx.HTTPError as exc:
            raise GatewayError(f"The gateway did not answer ({exc.__class__.__name__}).") from exc
        if r.status_code >= 400:
            raise GatewayError(f"The gateway refused {method} {path}: {r.status_code} {r.text[:300]}")
        return r.json() if r.content else None

    # ---- embeddings (legal discovery topic search)
    async def embed(self, model: str, inputs: list[str]) -> list[list[float]]:
        data = await self._call("POST", "/v1/embeddings", json={"model": model, "input": inputs})
        items = sorted((data or {}).get("data") or [], key=lambda d: d.get("index", 0))
        return [list(map(float, d["embedding"])) for d in items]

    # ---- health
    async def ready(self) -> dict[str, Any]:
        return await self._call("GET", "/health/readiness")

    # ---- models (deployments behind aliases)
    async def list_deployments(self) -> list[dict[str, Any]]:
        data = await self._call("GET", "/model/info")
        return list((data or {}).get("data") or [])

    async def managed_deployments(self) -> list[dict[str, Any]]:
        return [d for d in await self.list_deployments() if (d.get("model_info") or {}).get("loom_managed")]

    async def add_deployment(self, alias: str, params: dict[str, Any], info: dict[str, Any]) -> None:
        params = {
            "input_cost_per_token": NOMINAL_COST_PER_TOKEN,
            "output_cost_per_token": NOMINAL_COST_PER_TOKEN,
            **params,
        }
        await self._call(
            "POST",
            "/model/new",
            json={"model_name": alias, "litellm_params": params, "model_info": {**info, "loom_managed": True}},
        )

    async def delete_deployment(self, deployment_id: str) -> None:
        await self._call("POST", "/model/delete", json={"id": deployment_id})

    async def set_fallbacks(self, fallbacks: list[dict[str, list[str]]]) -> None:
        await self._call("POST", "/config/update", json={"router_settings": {"fallbacks": fallbacks}})

    # ---- keys
    async def generate_key(self, body: dict[str, Any]) -> dict[str, Any]:
        return await self._call("POST", "/key/generate", json=body)

    async def update_key(self, body: dict[str, Any]) -> dict[str, Any]:
        return await self._call("POST", "/key/update", json=body)

    async def delete_keys(self, keys: list[str]) -> None:
        await self._call("POST", "/key/delete", json={"keys": keys})

    async def key_info(self, key: str) -> dict[str, Any]:
        data = await self._call("GET", "/key/info", params={"key": key})
        return (data or {}).get("info") or {}

    async def list_keys(self) -> list[dict[str, Any]]:
        data = await self._call("GET", "/key/list", params={"return_full_object": "true", "size": 500})
        return list((data or {}).get("keys") or [])

    async def ensure_team(self, team_id: str, alias: str) -> None:
        r = await self._client.get("/team/info", params={"team_id": team_id})
        if r.status_code == 200:
            return
        await self._call("POST", "/team/new", json={"team_id": team_id, "team_alias": alias})

    async def spend_logs(self, api_key: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if api_key:
            params["api_key"] = api_key
        data = await self._call("GET", "/spend/logs", params=params)
        rows = data if isinstance(data, list) else (data or {}).get("data") or []
        return rows[:limit]


def deployment_params(kind: str, url: str, served_name: str, model_type: str) -> dict[str, Any]:
    """LiteLLM params for a model on a given kind of server."""
    if kind == "ollama":
        prefix = "ollama" if model_type == "embedding" else "ollama_chat"
        return {"model": f"{prefix}/{served_name}", "api_base": url.rstrip("/")}
    if kind in {"vllm-managed", "openai"}:
        base = url.rstrip("/")
        if not base.endswith("/v1"):
            base += "/v1"
        return {"model": f"hosted_vllm/{served_name}", "api_base": base, "api_key": "none"}
    raise ValueError(f"unknown model server kind {kind!r}")


def plan_deployments(
    desired: list[tuple[str, dict[str, Any], dict[str, Any]]], actual: list[dict[str, Any]]
) -> tuple[list[tuple[str, dict[str, Any], dict[str, Any]]], list[str]]:
    """Diff desired (alias, params, info) against the gateway's managed deployments.

    Returns (to_add, ids_to_delete). A deployment matches when alias, model and
    api_base are the same, so unchanged deployments are never touched (no gap
    in service while an alias is edited).
    """

    def key(alias: str, params: dict[str, Any], info: dict[str, Any]) -> tuple[str, str, str, str]:
        return (alias, str(params.get("model")), str(params.get("api_base") or ""), str(info.get("loom_model_id", "")))

    want = {key(a, p, i): (a, p, i) for a, p, i in desired}
    have: dict[tuple[str, str, str, str], str] = {}
    to_delete: list[str] = []
    for d in actual:
        info = d.get("model_info") or {}
        params = d.get("litellm_params") or {}
        k = key(d.get("model_name", ""), params, info)
        if k in want and k not in have:
            have[k] = info.get("id", "")
        else:
            to_delete.append(info.get("id", ""))
    to_add = [v for k, v in want.items() if k not in have]
    return to_add, [i for i in to_delete if i]
