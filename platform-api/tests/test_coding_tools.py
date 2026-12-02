"""Coding tools: a builder's own key from My AI, for the gateway and the
Connector Hub's MCP server."""

import hashlib

import httpx
import jwt
import pytest

from loom_platform import config, db, deps


def headers(username, *roles, groups=()):
    claims = {
        "sub": f"sub-{username}",
        "preferred_username": username,
        "realm_access": {"roles": list(roles)},
        "groups": list(groups),
    }
    return {"Authorization": "Bearer " + jwt.encode(claims, "x" * 32, algorithm="HS256")}


ADMIN = headers("admin", "loom-platform-admin")
DEV = headers("Dana", "loom-builder", groups=["/workspaces/payments"])
VIEWER = headers("vic", "loom-viewer")
LIST_TOOLS = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}


class FakeGateway:
    def __init__(self):
        self.made, self.deleted = [], []

    async def ensure_team(self, team, name):
        return {}

    async def generate_key(self, body):
        key = f"sk-dev{len(self.made)}abcdefgh"
        self.made.append(body)
        return {"key": key, "token_id": hashlib.sha256(key.encode()).hexdigest()}

    async def delete_keys(self, tokens):
        self.deleted += tokens
        return {}

    async def key_info(self, key):
        return {}

    async def list_keys(self, *a, **k):
        return []

    async def close(self):
        pass


@pytest.fixture
async def api(tmp_path, monkeypatch):
    monkeypatch.setenv("LOOM_AUTH_INSECURE_DEV", "true")
    monkeypatch.setenv("LOOM_ENCRYPTION_KEY", "k")
    monkeypatch.setenv("LOOM_CONNECTOR_HUB_URL", "")
    monkeypatch.setenv("LOOM_GATEWAY_PUBLIC_URL", "https://gateway.example.com")
    monkeypatch.setenv("LOOM_CONNECTORS_PUBLIC_URL", "https://connectors.example.com")
    monkeypatch.setenv("LOOM_DEV_KEY_BUDGET_USD", "25")
    config.get_settings.cache_clear()
    db.init_engine(f"sqlite+aiosqlite:///{tmp_path}/c.db")
    await db.create_schema()
    async with db.sessions()() as s:
        s.add_all(
            [
                db.Alias(name="agent-default", type="chat", model_ids=["m1"]),
                db.Alias(name="agent-reasoning", type="chat", model_ids=["m2"]),
                db.Alias(name="embed-default", type="embedding", model_ids=["m3"]),
                db.Alias(name="hr-only", type="chat", model_ids=["m4"]),
            ]
        )
        await s.commit()
    gw = FakeGateway()
    deps.set_adapters(deps.Adapters(gateway=gw, identity=None, kube=None, builder=None))  # type: ignore[arg-type]
    from loom_platform.main import create_app

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()), base_url="http://loom") as client:
        client.gw = gw
        yield client
    monkeypatch.undo()
    config.get_settings.cache_clear()


async def test_create_use_and_replace_a_coding_key(api):
    assert (await api.get("/api/my-ai/coding-tools", headers=VIEWER)).status_code == 403

    info = (await api.get("/api/my-ai/coding-tools", headers=DEV)).json()
    assert info["key"] is None
    assert info["openai_base_url"] == "https://gateway.example.com/v1"
    assert info["mcp_url"] == "https://connectors.example.com/mcp"
    assert info["models"] == ["agent-default", "agent-reasoning", "embed-default"]
    assert info["chat_models"] == ["agent-default", "agent-reasoning"]

    r = await api.post("/api/my-ai/coding-tools/key", headers=DEV)
    assert r.status_code == 200, r.text
    first = r.json()["key"]
    body = api.gw.made[0]
    assert body["user_id"] == "dana" and body["max_budget"] == 25 and body["models"] == info["models"]
    assert body["metadata"]["loom_owner"] == "dana" and "duration" in body

    mine = (await api.get("/api/my-ai/coding-tools", headers=DEV)).json()["key"]
    assert mine["status"] == "active" and mine["hint"] == f"{first[:3]}…{first[-4:]}"
    keys = (await api.get("/api/keys", headers=ADMIN)).json()["keys"]
    assert any(k.get("owner") == "dana" and k.get("name") == "coding tools" for k in keys)

    # The key signs Dana in to the Connector Hub's MCP server
    r = await api.post("/mcp", json=LIST_TOOLS, headers={"Authorization": f"Bearer {first}"})
    assert r.status_code == 200 and r.json()["result"]["tools"] == []

    # A new key replaces the old one, which stops working everywhere
    second = (await api.post("/api/my-ai/coding-tools/key", headers=DEV)).json()["key"]
    assert second != first and api.gw.deleted == [hashlib.sha256(first.encode()).hexdigest()]
    assert (await api.post("/mcp", json=LIST_TOOLS, headers={"Authorization": f"Bearer {first}"})).status_code == 401
    assert (await api.post("/mcp", json=LIST_TOOLS, headers={"Authorization": f"Bearer {second}"})).status_code == 200

    # Revoked by its owner
    assert (await api.delete("/api/my-ai/coding-tools/key", headers=DEV)).json() == {"revoked": 1}
    assert (await api.post("/mcp", json=LIST_TOOLS, headers={"Authorization": f"Bearer {second}"})).status_code == 401
    assert (await api.get("/api/my-ai/coding-tools", headers=DEV)).json()["key"] is None

    actions = [e["action"] for e in (await api.get("/api/audit?action=keys.", headers=ADMIN)).json()]
    assert actions.count("keys.issue") == 2 and "keys.revoke" in actions


async def test_blocked_key_cant_be_replaced_and_unknown_keys_are_refused(api):
    key = (await api.post("/api/my-ai/coding-tools/key", headers=DEV)).json()["key"]
    [k] = [k for k in (await api.get("/api/keys", headers=ADMIN)).json()["keys"] if k.get("owner") == "dana"]
    api.gw.update_key = _noop
    r = await api.patch(f"/api/keys/{k['id']}", json={"blocked": True}, headers=ADMIN)
    assert r.status_code == 200, r.text
    assert (await api.post("/api/my-ai/coding-tools/key", headers=DEV)).status_code == 403
    blocked = {"Authorization": f"Bearer {key}"}
    assert (await api.post("/mcp", json=LIST_TOOLS, headers=blocked)).status_code == 401

    bad = {"Authorization": "Bearer sk-not-a-posterra-key"}
    assert (await api.post("/mcp", json=LIST_TOOLS, headers=bad)).status_code == 401


async def _noop(*a, **k):
    return {}
