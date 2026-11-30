"""Builder adapter: Langflow's API.

Calls that act for a person forward that person's Keycloak token, which
Langflow accepts through its external sign-in (ADR-0006). Langflow then
applies its own ownership checks, so the Platform API cannot see or change a
flow the person could not.
"""

from __future__ import annotations

from typing import Any

import httpx


class BuilderError(RuntimeError):
    pass


class Langflow:
    def __init__(self, url: str, transport: httpx.AsyncBaseTransport | None = None):
        self.url = url.rstrip("/")
        self._transport = transport

    def _client(self, token: str) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.url,
            headers={"X-Forwarded-Access-Token": token},
            timeout=30,
            transport=self._transport,
        )

    async def flow(self, token: str, flow_id: str) -> dict[str, Any] | None:
        async with self._client(token) as c:
            r = await c.get(f"/api/v1/flows/{flow_id}")
        if r.status_code in (403, 404):
            return None
        if r.status_code >= 400:
            raise BuilderError(f"Studio refused to read the agent: {r.status_code}")
        return r.json()

    async def create_api_key(self, token: str, name: str) -> str:
        """Create a Langflow API key for the signed-in person (for calling their agent's endpoint)."""
        async with self._client(token) as c:
            r = await c.post("/api/v1/api_key/", json={"name": name})
        if r.status_code >= 400:
            raise BuilderError(f"Studio could not create an API key: {r.status_code} {r.text[:200]}")
        return r.json().get("api_key", "")

    async def health(self) -> bool:
        async with httpx.AsyncClient(base_url=self.url, timeout=5, transport=self._transport) as c:
            r = await c.get("/health")
        return r.status_code == 200
