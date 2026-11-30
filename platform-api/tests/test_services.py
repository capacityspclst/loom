"""Health page services: status, the restart rules, and the audited restart API."""

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import jwt
import pytest
from sqlalchemy import select

from loom_platform import db
from loom_platform import services as S
from loom_platform.adapters.kube import RESTARTED_AT, Kube
from loom_platform.config import Settings, get_settings
from loom_platform.deps import set_adapters
from loom_platform.main import create_app


def workload(name, component, *, kind="Deployment", replicas=1, ready=1, release="loom", restarted="", **status):
    sel = {"app.kubernetes.io/instance": release, "app.kubernetes.io/component": component}
    ann = {RESTARTED_AT: restarted} if restarted else {}
    return {
        "kind": kind,
        "metadata": {
            "name": name,
            "generation": 2,
            "labels": {**sel, "app.kubernetes.io/name": "loom"},
        },
        "spec": {
            "replicas": replicas,
            "selector": {"matchLabels": sel},
            "template": {
                "metadata": {"labels": sel, "annotations": ann},
                "spec": {"containers": [{"name": "c", "image": f"example/{component}:1.2.3"}]},
            },
        },
        "status": {
            "observedGeneration": 2,
            "replicas": replicas,
            "updatedReplicas": replicas,
            "readyReplicas": ready,
            **status,
        },
    }


def pod_view(name, component, release="loom", restarts=0, reason=""):
    return {
        "name": name,
        "labels": {"app.kubernetes.io/instance": release, "app.kubernetes.io/component": component},
        "component": component,
        "phase": "Running",
        "ready": not reason,
        "restarts": restarts,
        "reason": reason,
        "memory_bytes": 100,
    }


def build(workloads, pods=(), probes=(), protected=(), enabled=True, now=None):
    return {
        s["id"]: s
        for s in S.build(
            list(workloads),
            list(pods),
            list(probes),
            release="loom",
            protected=set(protected),
            actions_enabled=enabled,
            now=now,
        )
    }


def test_status_combines_pods_rollout_and_health_endpoint():
    got = build(
        [
            workload("loom-litellm", "litellm"),
            workload("loom-keycloak", "keycloak", ready=0),
            workload("loom-langflow", "langflow", replicas=2, ready=1),
            workload("loom-valkey", "valkey", updatedReplicas=0),
            workload("loom-mock-saas", "mock-saas", replicas=0, ready=0),
            workload("loom-postgres", "postgres", kind="StatefulSet", currentRevision="a", updateRevision="a"),
            workload("loom-grafana", "grafana"),
        ],
        pods=[
            pod_view("loom-litellm-abc", "litellm", restarts=3),
            pod_view("loom-keycloak-0", "keycloak", reason="CrashLoopBackOff"),
        ],
        probes=[
            {"name": "Gateway (LiteLLM)", "kind": "litellm", "component": "", "status": "up", "latency_ms": 4},
            {
                "name": "Dashboards (Grafana)",
                "kind": "http",
                "component": "grafana",
                "status": "down",
                "detail": "HTTP 503",
            },
        ],
    )
    assert got["loom-litellm"]["status"] == "healthy"
    assert got["loom-litellm"]["probe"]["latency_ms"] == 4  # matched by kind for older charts
    assert got["loom-litellm"]["restarts"] == 3
    assert got["loom-litellm"]["version"] == "1.2.3"
    assert got["loom-litellm"]["name"] == "Gateway (LiteLLM)"
    assert got["loom-keycloak"]["status"] == "down"
    assert got["loom-keycloak"]["reason"] == "CrashLoopBackOff"
    assert got["loom-langflow"]["status"] == "degraded"
    assert got["loom-valkey"]["status"] == "restarting"
    assert got["loom-mock-saas"]["status"] == "stopped"
    assert got["loom-postgres"]["status"] == "healthy"
    assert got["loom-grafana"]["status"] == "degraded"  # pods ready but not answering
    assert "labels" not in got["loom-litellm"]["pods"][0]
    # Worst first
    assert next(iter(got)) == "loom-keycloak"


def test_statefulset_revision_change_is_a_rollout():
    w = workload("loom-postgres", "postgres", kind="StatefulSet", currentRevision="a", updateRevision="b")
    assert build([w])["loom-postgres"]["status"] == "restarting"


def test_other_releases_are_left_out_and_external_targets_kept():
    got = build(
        [workload("other-litellm", "litellm", release="other")],
        probes=[{"name": "Ollama", "kind": "ollama", "status": "up", "detail": "Ollama 0.12.0", "latency_ms": 2}],
    )
    assert list(got) == ["external:ollama"]
    ext = got["external:ollama"]
    assert ext["kind"] == "External" and ext["version"] == "0.12.0"
    assert ext["actions"]["restart"]["allowed"] is False


def test_restart_rules():
    now = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
    recent = (now - timedelta(seconds=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
    older = (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    got = build(
        [
            workload("loom-litellm", "litellm", restarted=older),
            workload("loom-keycloak", "keycloak", restarted=recent),
            workload("loom-postgres", "postgres", kind="StatefulSet"),
            workload("loom-valkey", "valkey", updatedReplicas=0),
            workload("loom-mock-saas", "mock-saas", replicas=0, ready=0),
        ],
        protected=["postgres"],
        now=now,
    )
    assert got["loom-litellm"]["actions"]["restart"]["allowed"] is True
    assert "less than a minute" in got["loom-keycloak"]["actions"]["restart"]["why"]
    assert got["loom-postgres"]["actions"]["restart"]["code"] == 403
    assert got["loom-valkey"]["actions"]["restart"]["why"] == "It is already restarting."
    assert got["loom-mock-saas"]["actions"]["restart"]["code"] == 409
    off = build([workload("loom-litellm", "litellm")], enabled=False)
    assert "turned off" in off["loom-litellm"]["actions"]["restart"]["why"]


def test_model_deployments_are_named_after_their_model():
    w = workload("loom-vllm-qwen-abc123", "vllm-model")
    w["spec"]["template"]["spec"]["containers"][0]["args"] = [
        "--model",
        "Qwen/Qwen3-8B",
        "--served-model-name",
        "qwen3-8b",
    ]
    assert build([w])["loom-vllm-qwen-abc123"]["name"] == "Model: qwen3-8b"


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------


class FakeCluster:
    def __init__(self):
        self.deployments = [
            workload("loom-litellm", "litellm"),
            workload("loom-platform-api", "platform-api"),
            workload("loom-valkey", "valkey", updatedReplicas=0),
            workload("other-app", "litellm", release="other"),
        ]
        self.statefulsets = [workload("loom-postgres", "postgres", kind="StatefulSet")]
        self.patches = []
        self.fail = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "PATCH":
            if self.fail:
                return httpx.Response(403, text="forbidden")
            self.patches.append((path, json.loads(request.content)))
            return httpx.Response(200, json={})
        if path.endswith("/deployments"):
            return httpx.Response(200, json={"items": [strip(w) for w in self.deployments]})
        if path.endswith("/statefulsets"):
            return httpx.Response(200, json={"items": [strip(w) for w in self.statefulsets]})
        if path.endswith("/pods"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "metadata": {
                                "name": "loom-litellm-abc",
                                "labels": self.deployments[0]["spec"]["selector"]["matchLabels"],
                            },
                            "status": {"phase": "Running", "containerStatuses": [{"ready": True, "restartCount": 1}]},
                            "spec": {"containers": [{"image": "example/litellm:1.2.3"}]},
                        }
                    ]
                },
            )
        if path.endswith("/events"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "type": "Warning",
                            "reason": "BackOff",
                            "message": "Back-off restarting failed container",
                            "involvedObject": {"kind": "Pod", "name": "loom-litellm-abc"},
                            "lastTimestamp": "2026-11-30T11:00:00Z",
                        },
                        {
                            "type": "Normal",
                            "reason": "ScalingReplicaSet",
                            "message": "Scaled up",
                            "involvedObject": {"kind": "Deployment", "name": "loom-litellm"},
                            "lastTimestamp": "2026-11-30T11:05:00Z",
                        },
                        {
                            "type": "Normal",
                            "reason": "Pulled",
                            "message": "other",
                            "involvedObject": {"kind": "Pod", "name": "loom-keycloak-0"},
                            "lastTimestamp": "2026-11-30T11:06:00Z",
                        },
                    ]
                },
            )
        return httpx.Response(200, json={"items": []})


def strip(w):
    return {k: v for k, v in w.items() if k != "kind"}  # list items carry no kind


def token(username, roles):
    return jwt.encode({"sub": username, "preferred_username": username, "roles": roles}, "x", algorithm="HS256")


ADMIN = {"X-Forwarded-Access-Token": token("adam", ["loom-platform-admin"])}
BUILDER = {"X-Forwarded-Access-Token": token("bea", ["loom-builder"])}


@pytest.fixture
async def client(tmp_path):
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path}/api.db",
        auth_insecure_dev=True,
        encryption_key="secret",
        service_restart_protected=["postgres"],
        health_targets="[]",
    )
    db.init_engine(settings.database_url)
    await db.create_schema()
    cluster = FakeCluster()
    kube = Kube("https://kube", "loom", transport=httpx.MockTransport(cluster.handler))
    set_adapters(SimpleNamespace(kube=kube))
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://console") as c:
        c.cluster = cluster
        yield c


async def audit():
    async with db.sessions()() as s:
        return [
            (e.actor, e.action, e.target, e.outcome, e.detail) for e in (await s.scalars(select(db.AuditEvent))).all()
        ]


async def test_health_lists_services_for_admins_only(client):
    assert (await client.get("/api/health", headers=BUILDER)).status_code == 403
    r = await client.get("/api/health", headers=ADMIN)
    assert r.status_code == 200
    body = r.json()
    ids = {s["id"] for s in body["services"]}
    assert ids == {"loom-litellm", "loom-platform-api", "loom-valkey", "loom-postgres"}
    assert body["service_actions"] == {"enabled": True, "protected": ["postgres"]}
    assert all("labels" not in p for p in body["pods"])
    assert body["recent_actions"] == []


async def test_restart_is_a_rolling_restart_and_audited(client):
    r = await client.post(
        "/api/health/services/loom-litellm/restart", json={"reason": "Stuck on a bad config"}, headers=ADMIN
    )
    assert r.status_code == 200, r.text
    path, patch = client.cluster.patches[0]
    assert path == "/apis/apps/v1/namespaces/loom/deployments/loom-litellm"
    assert RESTARTED_AT in patch["spec"]["template"]["metadata"]["annotations"]
    events = await audit()
    assert events[-1][:4] == ("adam", "service.restart", "loom-litellm", "ok")
    assert events[-1][4]["reason"] == "Stuck on a bad config"
    recent = (await client.get("/api/health", headers=ADMIN)).json()["recent_actions"]
    assert recent[0]["service"] == "Gateway (LiteLLM)" and recent[0]["actor"] == "adam"


async def test_statefulsets_restart_too(client):
    client.cluster.statefulsets.append(workload("loom-ollama", "ollama", kind="StatefulSet"))
    r = await client.post("/api/health/services/loom-ollama/restart", json={"reason": "Free memory"}, headers=ADMIN)
    assert r.status_code == 200
    assert client.cluster.patches[0][0].endswith("/statefulsets/loom-ollama")


async def test_refusals_are_audited(client):
    body = {"reason": "Testing refusals"}
    assert (
        await client.post("/api/health/services/loom-litellm/restart", json=body, headers=BUILDER)
    ).status_code == 403
    r = await client.post("/api/health/services/loom-postgres/restart", json=body, headers=ADMIN)
    assert r.status_code == 403 and "Protected" in r.json()["detail"]
    r = await client.post("/api/health/services/loom-valkey/restart", json=body, headers=ADMIN)
    assert r.status_code == 409
    r = await client.post("/api/health/services/other-app/restart", json=body, headers=ADMIN)
    assert r.status_code == 403
    assert (await client.post("/api/health/services/nope/restart", json=body, headers=ADMIN)).status_code == 404
    assert (
        await client.post("/api/health/services/loom-litellm/restart", json={"reason": ""}, headers=ADMIN)
    ).status_code == 422
    assert client.cluster.patches == []
    outcomes = [(e[2], e[3]) for e in await audit()]
    assert outcomes == [("loom-postgres", "denied"), ("loom-valkey", "denied"), ("other-app", "denied")]


async def test_kubernetes_refusal_is_audited_as_failed(client):
    client.cluster.fail = True
    r = await client.post("/api/health/services/loom-litellm/restart", json={"reason": "Try it"}, headers=ADMIN)
    assert r.status_code == 502
    assert (await audit())[-1][3] == "failed"


async def test_events_for_a_service_and_its_pods(client):
    r = await client.get("/api/health/services/loom-litellm/events", headers=ADMIN)
    assert r.status_code == 200
    got = r.json()["events"]
    assert [e["reason"] for e in got] == ["ScalingReplicaSet", "BackOff"]
    assert (await client.get("/api/health/services/other-app/events", headers=ADMIN)).status_code == 404
    assert (await client.get("/api/health/services/loom-litellm/events", headers=BUILDER)).status_code == 403


async def test_admins_get_links_to_installed_tools(client):
    tools = (await client.get("/api/me", headers=ADMIN)).json()["tools"]
    ids = [t["id"] for t in tools]
    assert ids == ["studio", "gateway", "keycloak"]  # no Grafana or Langfuse URL configured
    assert next(t for t in tools if t["id"] == "gateway")["url"].endswith("/loom-sso/gateway-ui")
    assert tools[-1]["url"].endswith("/admin/loom/console/")
    me = (await client.get("/api/me", headers=BUILDER)).json()
    assert me["tools"] == []
    # Studio links back to the console for admins (read through /loom-api)
    me = (await client.get("/loom-api/me", headers=ADMIN)).json()
    assert me["console_url"] == "http://console.loom.localtest.me" and me["is_admin"] is True
