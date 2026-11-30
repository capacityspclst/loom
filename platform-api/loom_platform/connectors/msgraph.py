"""Microsoft Entra ID through Microsoft Graph (users, managers, groups).

Signs in as an app registration with application permissions (client
credentials): User.Read.All and GroupMember.Read.All for the read actions,
GroupMember.ReadWrite.All only if admins turn on the write actions.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from .base import Action, ActionContext, Connector, ConnectorError, Setting, param, schema

USER_FIELDS = "id,displayName,userPrincipalName,mail,jobTitle,department,officeLocation,mobilePhone,accountEnabled"
GROUP_FIELDS = "id,displayName,description,mail,securityEnabled,groupTypes"


def _graph(ctx: ActionContext) -> str:
    return ctx.get("graph_url", "https://graph.microsoft.com").rstrip("/") + "/v1.0"


async def _headers(ctx: ActionContext) -> dict[str, str]:
    ctx.require("tenant_id", "client_id", "client_secret")
    login = ctx.get("login_url", "https://login.microsoftonline.com").rstrip("/")
    token = await ctx.oauth_token(
        f"{login}/{ctx.get('tenant_id')}/oauth2/v2.0/token",
        {
            "grant_type": "client_credentials",
            "client_id": ctx.get("client_id"),
            "client_secret": ctx.secret("client_secret"),
            "scope": "https://graph.microsoft.com/.default",
        },
        cache_key="graph",
    )
    return {"Authorization": f"Bearer {token['access_token']}", "ConsistencyLevel": "eventual"}


async def _get(ctx: ActionContext, path: str, params: dict[str, Any] | None = None) -> Any:
    async def again() -> dict[str, str]:
        return await _headers(ctx)

    return await ctx.request("GET", _graph(ctx) + path, headers=await _headers(ctx), params=params, retry_auth=again)


def _ref(value: str) -> str:
    value = (value or "").strip()
    if not value:
        raise ConnectorError("Give a user's id, sign-in name or email.")
    return quote(value, safe="@.")


def _clean(body: Any) -> Any:
    """Drop Graph's @odata noise so results read well in a prompt."""
    if isinstance(body, dict):
        return {k: _clean(v) for k, v in body.items() if not k.startswith("@odata") or k == "@odata.type"}
    if isinstance(body, list):
        return [_clean(v) for v in body]
    return body


def _search_term(q: str) -> str:
    return (q or "").replace('"', "").strip()


async def find_users(ctx: ActionContext, a: dict[str, Any]) -> Any:
    q = _search_term(a.get("query", ""))
    if not q:
        raise ConnectorError("Say who to look for.")
    params = {
        "$search": f'"displayName:{q}" OR "mail:{q}" OR "userPrincipalName:{q}"',
        "$select": USER_FIELDS,
        "$top": str(min(int(a.get("top") or 10), 50)),
        "$count": "true",
    }
    return _clean(await _get(ctx, "/users", params))


async def get_user(ctx: ActionContext, a: dict[str, Any]) -> Any:
    return _clean(await _get(ctx, f"/users/{_ref(a.get('user', ''))}", {"$select": USER_FIELDS}))


async def get_manager(ctx: ActionContext, a: dict[str, Any]) -> Any:
    return _clean(await _get(ctx, f"/users/{_ref(a.get('user', ''))}/manager", {"$select": USER_FIELDS}))


async def list_direct_reports(ctx: ActionContext, a: dict[str, Any]) -> Any:
    return _clean(await _get(ctx, f"/users/{_ref(a.get('user', ''))}/directReports", {"$select": USER_FIELDS}))


async def list_user_groups(ctx: ActionContext, a: dict[str, Any]) -> Any:
    return _clean(await _get(ctx, f"/users/{_ref(a.get('user', ''))}/memberOf", {"$select": GROUP_FIELDS}))


async def find_groups(ctx: ActionContext, a: dict[str, Any]) -> Any:
    q = _search_term(a.get("query", ""))
    if not q:
        raise ConnectorError("Say which group to look for.")
    params = {"$search": f'"displayName:{q}"', "$select": GROUP_FIELDS, "$top": "25", "$count": "true"}
    return _clean(await _get(ctx, "/groups", params))


async def list_group_members(ctx: ActionContext, a: dict[str, Any]) -> Any:
    gid = _ref(a.get("group_id", ""))
    return _clean(await _get(ctx, f"/groups/{gid}/members", {"$select": USER_FIELDS, "$top": "100"}))


async def _resolve_user_id(ctx: ActionContext, user: str) -> str:
    found = await _get(ctx, f"/users/{_ref(user)}", {"$select": "id"})
    return str(found["id"])


async def add_group_member(ctx: ActionContext, a: dict[str, Any]) -> Any:
    gid = _ref(a.get("group_id", ""))
    uid = await _resolve_user_id(ctx, a.get("user", ""))
    body = {"@odata.id": f"{_graph(ctx)}/directoryObjects/{uid}"}
    await ctx.request("POST", f"{_graph(ctx)}/groups/{gid}/members/$ref", headers=await _headers(ctx), json=body)
    return {"ok": True, "group_id": a.get("group_id"), "user_id": uid}


async def remove_group_member(ctx: ActionContext, a: dict[str, Any]) -> Any:
    gid = _ref(a.get("group_id", ""))
    uid = await _resolve_user_id(ctx, a.get("user", ""))
    await ctx.request("DELETE", f"{_graph(ctx)}/groups/{gid}/members/{uid}/$ref", headers=await _headers(ctx))
    return {"ok": True, "group_id": a.get("group_id"), "user_id": uid}


async def test(ctx: ActionContext) -> str:
    body = await _get(ctx, "/users", {"$top": "1", "$select": "id"})
    return f"Signed in to tenant {ctx.get('tenant_id')} and read the directory ({len(body.get('value', []))} user)."


USER = param("string", "The user's id, sign-in name (UPN) or email.")

CONNECTOR = Connector(
    type="microsoft-graph",
    name="Microsoft Entra ID",
    vendor="Microsoft",
    description="People and groups from Entra ID through Microsoft Graph: look up users, managers, reports and "
    "group membership, and optionally manage group members.",
    icon="users",
    docs="docs/connectors/microsoft-graph.md",
    settings=[
        Setting("tenant_id", "Directory (tenant) ID", placeholder="00000000-0000-0000-0000-000000000000"),
        Setting("client_id", "Application (client) ID", help="App registration with Graph application permissions."),
        Setting("client_secret", "Client secret", secret=True),
        Setting(
            "graph_url",
            "Graph URL",
            kind="url",
            required=False,
            default="https://graph.microsoft.com",
            help="Change only for national clouds (for example https://graph.microsoft.us) or a test server.",
        ),
        Setting(
            "login_url",
            "Sign-in URL",
            kind="url",
            required=False,
            default="https://login.microsoftonline.com",
            help="Change only for national clouds or a test server.",
        ),
    ],
    actions=[
        Action(
            "find_users",
            "Find people",
            "Search the directory for people by name, email or sign-in name.",
            schema(
                ["query"], query=param("string", "Name, email or part of it."), top=param("integer", "Max results.")
            ),
            run=find_users,
        ),
        Action(
            "get_user",
            "Get a person",
            "Profile of one person: title, department, office, email.",
            schema(["user"], user=USER),
            run=get_user,
        ),
        Action(
            "get_manager",
            "Get a person's manager",
            "Who the person reports to.",
            schema(["user"], user=USER),
            run=get_manager,
        ),
        Action(
            "list_direct_reports",
            "List direct reports",
            "People who report to this person.",
            schema(["user"], user=USER),
            run=list_direct_reports,
        ),
        Action(
            "list_user_groups",
            "List a person's groups",
            "Groups and roles the person is a member of.",
            schema(["user"], user=USER),
            run=list_user_groups,
        ),
        Action(
            "find_groups",
            "Find groups",
            "Search groups by name.",
            schema(["query"], query=param("string", "Group name or part of it.")),
            run=find_groups,
        ),
        Action(
            "list_group_members",
            "List group members",
            "Members of a group.",
            schema(["group_id"], group_id=param("string", "The group's object id.")),
            run=list_group_members,
        ),
        Action(
            "add_group_member",
            "Add a person to a group",
            "Add a person to a group. Needs GroupMember.ReadWrite.All.",
            schema(["group_id", "user"], group_id=param("string", "The group's object id."), user=USER),
            write=True,
            run=add_group_member,
        ),
        Action(
            "remove_group_member",
            "Remove a person from a group",
            "Remove a person from a group. Needs GroupMember.ReadWrite.All.",
            schema(["group_id", "user"], group_id=param("string", "The group's object id."), user=USER),
            write=True,
            run=remove_group_member,
        ),
    ],
    test=test,
)
