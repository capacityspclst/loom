"""Read agent definitions from the platforms where agents are built.

Most agent platforms don't send telemetry anywhere Posterra can see, but every
one keeps a definition of each agent: who made it, which models and tools it
uses, what it can reach and who can talk to it. Posterra reads those on a
schedule, so the inventory stays current without exports. Each agent is marked
with how much Posterra knows about it (``telemetry``: ``config`` for these).

- **Copilot Studio**: each Power Platform environment's Dataverse Web API
  (``GET {env}/api/data/v9.2/bots``, and ``botcomponents`` for each agent's
  topics, actions and knowledge), signed in as an Entra ID app (client
  credentials) that is an application user in the environment.
- **Salesforce Agentforce**: ``SELECT FIELDS(STANDARD) FROM BotDefinition``
  over the REST query API, signed in with the OAuth client credentials flow of
  a connected app (or an access token), and the creators' emails from ``User``.
- **Databricks**: Mosaic AI agent endpoints from
  ``GET /api/2.0/serving-endpoints`` (endpoints whose task starts with
  ``agent/`` or whose name starts with ``agents_``, as Agent Framework names
  them), with a personal access token or a service principal (OAuth M2M).
- **ServiceNow**: AI Agent Studio agents in ``sn_aia_agent`` over the Table API,
  with their tools from ``sn_aia_agent_tool_m2m``.

Field names that a platform doesn't document are read defensively: a missing
field leaves that detail empty rather than failing the read.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import httpx

MAX_PAGES = 50
_transport: httpx.AsyncBaseTransport | None = None

PLATFORMS = {
    "copilot-studio": "Microsoft Copilot Studio",
    "salesforce": "Salesforce Agentforce",
    "databricks": "Databricks Mosaic AI",
    "servicenow": "ServiceNow AI agents",
}
# What each platform signs in with (secrets are stored encrypted)
SECRETS = {
    "copilot-studio": ("client_secret",),
    "salesforce": ("client_secret",),
    "databricks": ("token",),
    "servicenow": ("password",),
}


class DiscoveryError(RuntimeError):
    pass


def set_transport(transport: httpx.AsyncBaseTransport | None) -> None:
    """Tests route platform calls to fakes."""
    global _transport
    _transport = transport


async def _send(client: httpx.AsyncClient, method: str, url: str, platform: str, **kw: Any) -> Any:
    name = PLATFORMS[platform]
    try:
        r = await client.request(method, url, timeout=30, **kw)
    except httpx.HTTPError as exc:
        raise DiscoveryError(f"Couldn't reach {name} at {httpx.URL(url).host} ({exc.__class__.__name__}).") from exc
    if r.status_code in (401, 403):
        raise DiscoveryError(f"{name} refused the credentials ({r.status_code}). Check the app's access.")
    if r.status_code >= 400:
        raise DiscoveryError(f"{name} answered {r.status_code}: {r.text[:200]}")
    try:
        return r.json()
    except ValueError as exc:
        raise DiscoveryError(f"{name} didn't answer with JSON.") from exc


async def _token(client: httpx.AsyncClient, url: str, platform: str, **kw: Any) -> str:
    body = await _send(client, "POST", url, platform, **kw)
    token = body.get("access_token") if isinstance(body, dict) else None
    if not token:
        raise DiscoveryError(f"{PLATFORMS[platform]} didn't return an access token.")
    return str(token)


def _when(value: Any) -> str:
    """An ISO time from an ISO string or epoch seconds or milliseconds."""
    if value in (None, ""):
        return ""
    if isinstance(value, int | float):
        n = float(value)
        return datetime.fromtimestamp(n / 1000 if n > 1e11 else n, UTC).isoformat()
    return str(value)


def _contains(data: Any, *needles: str) -> bool:
    text = data if isinstance(data, str) else json.dumps(data or "")
    return any(n.lower() in text.lower() for n in needles)


# ------------------------------------------------------------------ Copilot Studio
async def _copilot_studio(
    cfg: dict[str, Any], secret: dict[str, str], client: httpx.AsyncClient
) -> list[dict[str, Any]]:
    envs = [e.strip().rstrip("/") for e in cfg.get("environments") or [] if str(e).strip()]
    if not envs:
        raise DiscoveryError("Add at least one environment URL, like https://contoso.crm.dynamics.com.")
    tenant = cfg.get("tenant_id", "")
    login = cfg.get("login_url") or "https://login.microsoftonline.com"
    agents: list[dict[str, Any]] = []
    for env in envs:
        token = await _token(
            client,
            f"{login}/{tenant}/oauth2/v2.0/token",
            "copilot-studio",
            data={
                "grant_type": "client_credentials",
                "client_id": cfg.get("client_id", ""),
                "client_secret": secret.get("client_secret", ""),
                "scope": f"{env}/.default",
            },
        )
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "OData-Version": "4.0",
            "Prefer": 'odata.include-annotations="OData.Community.Display.V1.FormattedValue"',
        }
        bots: list[dict[str, Any]] = []
        url: str | None = f"{env}/api/data/v9.2/bots?$expand=createdby($select=internalemailaddress,fullname)"
        for _ in range(MAX_PAGES):
            if not url:
                break
            body = await _send(client, "GET", url, "copilot-studio", headers=headers)
            bots += body.get("value") or []
            url = body.get("@odata.nextLink")
        host = httpx.URL(env).host
        for b in bots:
            bid = b.get("botid") or ""
            comps: list[dict[str, Any]] = []
            try:
                body = await _send(
                    client,
                    "GET",
                    f"{env}/api/data/v9.2/botcomponents?$filter=_parentbotid_value eq {bid}"
                    "&$select=name,componenttype,data,description",
                    "copilot-studio",
                    headers=headers,
                )
                comps = body.get("value") or []
            except DiscoveryError:
                comps = []  # the app can read agents but not their parts: keep what we have
            actions = [
                c
                for c in comps
                if _contains(c.get("data"), "InvokeConnectorAction", "HttpRequestAction", "InvokeFlowAction")
            ]
            knowledge = [c for c in comps if _contains(c.get("data"), "KnowledgeSource", "SearchAndSummarize")]
            auth = str(b.get("authenticationmode@OData.Community.Display.V1.FormattedValue") or "")
            creator = b.get("createdby") or {}
            published = b.get("publishedon") or b.get("published")
            agents.append(
                {
                    "id": f"{host}:{bid}",
                    "name": b.get("name") or bid,
                    "owner": creator.get("internalemailaddress") or "",
                    "environment": host,
                    "description": "",
                    "writes_to": ["Power Platform connectors"] if actions else [],
                    "data_classes": ["knowledge sources"] if knowledge else [],
                    "url": f"https://copilotstudio.microsoft.com/environments/{host}/bots/{bid}",
                    "telemetry": "config",
                    "public": auth.lower().startswith("no auth") or b.get("authenticationmode") == 1,
                    "access": auth,
                    "state": "published" if published else "draft",
                    "actions": len(actions),
                    "updated_at": _when(b.get("modifiedon")),
                }
            )
    return agents


# ------------------------------------------------------------------ Salesforce
async def _salesforce(cfg: dict[str, Any], secret: dict[str, str], client: httpx.AsyncClient) -> list[dict[str, Any]]:
    base = (cfg.get("instance_url") or "").rstrip("/")
    if not base:
        raise DiscoveryError("Add the org's My Domain URL, like https://acme.my.salesforce.com.")
    version = cfg.get("api_version") or "v62.0"
    token = secret.get("access_token") or await _token(
        client,
        f"{base}/services/oauth2/token",
        "salesforce",
        data={
            "grant_type": "client_credentials",
            "client_id": cfg.get("client_id", ""),
            "client_secret": secret.get("client_secret", ""),
        },
    )
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    async def query(soql: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        url: str | None = f"{base}/services/data/{version}/query"
        params: dict[str, Any] | None = {"q": soql}
        for _ in range(MAX_PAGES):
            if not url:
                break
            body = await _send(client, "GET", url, "salesforce", params=params, headers=headers)
            out += body.get("records") or []
            nxt = body.get("nextRecordsUrl")
            url, params = (f"{base}{nxt}" if nxt else None), None
        return out

    bots = await query("SELECT FIELDS(STANDARD) FROM BotDefinition LIMIT 200")
    creators = sorted({b.get("CreatedById") for b in bots if b.get("CreatedById")})
    people: dict[str, str] = {}
    if creators:
        ids = ",".join(f"'{i}'" for i in creators if str(i).isalnum())
        try:
            for u in await query(f"SELECT Id, Email FROM User WHERE Id IN ({ids})"):
                people[u.get("Id", "")] = u.get("Email") or ""
        except DiscoveryError:
            pass  # no access to User: owners stay empty
    host = httpx.URL(base).host
    agents = []
    for b in bots:
        kind = " ".join(str(b.get(k) or "") for k in ("Type", "AgentType"))
        agents.append(
            {
                "id": f"{host}:{b.get('Id')}",
                "name": b.get("MasterLabel") or b.get("DeveloperName") or b.get("Id"),
                "owner": people.get(b.get("CreatedById") or "", ""),
                "environment": host,
                "description": b.get("Description") or "",
                "data_classes": ["customer records"],
                "url": f"{base}/lightning/setup/EinsteinCopilot/{b.get('Id')}/edit",
                "telemetry": "config",
                "platform_type": kind.strip(),
                "updated_at": _when(b.get("LastModifiedDate")),
            }
        )
    return agents


# ------------------------------------------------------------------ Databricks
def _is_agent_endpoint(e: dict[str, Any]) -> bool:
    task = str(e.get("task") or "")
    tags = {str(t.get("key") or "").lower() for t in e.get("tags") or []}
    return task.startswith("agent/") or str(e.get("name") or "").startswith("agents_") or "agent" in tags


async def _databricks(cfg: dict[str, Any], secret: dict[str, str], client: httpx.AsyncClient) -> list[dict[str, Any]]:
    host = (cfg.get("host") or "").rstrip("/")
    if not host:
        raise DiscoveryError("Add the workspace URL, like https://adb-1234567890.12.azuredatabricks.net.")
    token = secret.get("token", "")
    if cfg.get("client_id"):
        token = await _token(
            client,
            f"{host}/oidc/v1/token",
            "databricks",
            auth=(cfg["client_id"], secret.get("token", "")),
            data={"grant_type": "client_credentials", "scope": "all-apis"},
        )
    body = await _send(
        client, "GET", f"{host}/api/2.0/serving-endpoints", "databricks", headers={"Authorization": f"Bearer {token}"}
    )
    agents = []
    for e in body.get("endpoints") or []:
        if not _is_agent_endpoint(e):
            continue
        models: list[str] = []
        providers: set[str] = set()
        entities = (e.get("config") or {}).get("served_entities") or []
        for se in entities:
            if se.get("external_model"):
                em = se["external_model"]
                models.append(str(em.get("name") or ""))
                providers.add(str(em.get("provider") or "").lower())
            elif se.get("foundation_model"):
                models.append(str(se["foundation_model"].get("name") or ""))
            else:
                v = se.get("entity_version") or se.get("model_version")
                models.append(f"{se.get('entity_name') or se.get('model_name')}" + (f" v{v}" if v else ""))
        gw = e.get("ai_gateway") or {}
        logged = bool(
            (gw.get("inference_table_config") or {}).get("enabled")
            or (gw.get("usage_tracking_config") or {}).get("enabled")
        )
        agents.append(
            {
                "id": f"{httpx.URL(host).host}:{e.get('id') or e.get('name')}",
                "name": e.get("name") or "",
                "owner": e.get("creator") or "",
                "environment": httpx.URL(host).host,
                "description": e.get("description") or "",
                "models": [m for m in models if m],
                "providers": sorted(p for p in providers if p),
                "url": f"{host}/ml/endpoints/{e.get('name')}",
                "telemetry": "logged" if logged else "config",
                "state": str((e.get("state") or {}).get("ready") or "").lower(),
                "updated_at": _when(e.get("last_updated_timestamp")),
            }
        )
    return agents


# ------------------------------------------------------------------ ServiceNow
async def _servicenow(cfg: dict[str, Any], secret: dict[str, str], client: httpx.AsyncClient) -> list[dict[str, Any]]:
    base = (cfg.get("instance_url") or "").rstrip("/")
    if not base:
        raise DiscoveryError("Add the instance URL, like https://acme.service-now.com.")
    auth = (cfg.get("username", ""), secret.get("password", ""))
    headers = {"Accept": "application/json"}
    rows: list[dict[str, Any]] = []
    offset = 0
    for _ in range(MAX_PAGES):
        body = await _send(
            client,
            "GET",
            f"{base}/api/now/table/sn_aia_agent",
            "servicenow",
            params={"sysparm_limit": 500, "sysparm_offset": offset, "sysparm_display_value": "false"},
            headers=headers,
            auth=auth,
        )
        page = body.get("result") or []
        rows += page
        if len(page) < 500:
            break
        offset += 500
    tools: dict[str, int] = {}
    try:
        body = await _send(
            client,
            "GET",
            f"{base}/api/now/table/sn_aia_agent_tool_m2m",
            "servicenow",
            params={"sysparm_limit": 5000, "sysparm_fields": "agent"},
            headers=headers,
            auth=auth,
        )
        for t in body.get("result") or []:
            ref = t.get("agent")
            aid = ref.get("value") if isinstance(ref, dict) else ref
            if aid:
                tools[aid] = tools.get(aid, 0) + 1
    except DiscoveryError:
        pass  # no access to the tools table: tool counts stay empty
    host = httpx.URL(base).host
    return [
        {
            "id": f"{host}:{r.get('sys_id')}",
            "name": r.get("name") or r.get("sys_id"),
            "owner": r.get("sys_created_by") or "",
            "environment": host,
            "description": r.get("description") or "",
            "writes_to": ["ServiceNow records"] if tools.get(r.get("sys_id") or "") else [],
            "data_classes": ["IT service records"],
            "url": f"{base}/now/agent-studio/agent/{r.get('sys_id')}",
            "telemetry": "config",
            "actions": tools.get(r.get("sys_id") or "", 0),
            "platform_type": r.get("agent_type") or "",
            "updated_at": _when(r.get("sys_updated_on")),
        }
        for r in rows
        if r.get("sys_id")
    ]


PULLERS = {
    "copilot-studio": _copilot_studio,
    "salesforce": _salesforce,
    "databricks": _databricks,
    "servicenow": _servicenow,
}


async def discover(platform: str, cfg: dict[str, Any], secret: dict[str, str]) -> list[dict[str, Any]]:
    if platform not in PULLERS:
        raise DiscoveryError(f"Posterra can't read agents from {platform} yet. Import an export instead.")
    async with httpx.AsyncClient(transport=_transport) as client:
        return await PULLERS[platform](cfg, secret, client)
