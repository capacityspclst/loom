"""Identity adapter: Keycloak Admin REST API, limited to the Loom realm.

The Platform API signs in as the service account of its own client
(loom-platform-api), which only holds realm-management roles in the Loom
realm. Loom roles are granted through the five role groups; workspaces are
groups under /workspaces.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

ROLE_GROUPS = {
    "loom-viewers": "Viewer",
    "loom-builders": "Builder",
    "loom-workspace-owners": "Workspace owner",
    "loom-reviewers": "Reviewer",
    "loom-platform-admins": "Platform admin",
    "loom-compliance-officers": "Compliance officer (legal discovery)",
}
WORKSPACES_GROUP = "workspaces"


class IdentityError(RuntimeError):
    pass


class Keycloak:
    def __init__(
        self,
        url: str,
        realm: str,
        client_id: str,
        client_secret: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.url = url.rstrip("/")
        self.realm = realm
        self._cid = client_id
        self._secret = client_secret
        self._token: tuple[str, float] = ("", 0.0)
        self._client = httpx.AsyncClient(base_url=self.url, timeout=20, transport=transport)

    async def close(self) -> None:
        await self._client.aclose()

    async def _auth(self) -> str:
        tok, exp = self._token
        if tok and exp - 30 > time.monotonic():
            return tok
        r = await self._client.post(
            f"/realms/{self.realm}/protocol/openid-connect/token",
            data={"grant_type": "client_credentials", "client_id": self._cid, "client_secret": self._secret},
        )
        if r.status_code != 200:
            raise IdentityError(f"Keycloak sign-in for the Platform API failed: {r.status_code} {r.text[:200]}")
        body = r.json()
        self._token = (body["access_token"], time.monotonic() + float(body.get("expires_in", 60)))
        return self._token[0]

    async def _call(self, method: str, path: str, **kw: Any) -> Any:
        for attempt in (1, 2):
            headers = {"Authorization": f"Bearer {await self._auth()}"}
            r = await self._client.request(method, f"/admin/realms/{self.realm}{path}", headers=headers, **kw)
            if r.status_code == 401 and attempt == 1:
                self._token = ("", 0.0)  # Keycloak restarted or keys rotated: sign in again
                continue
            break
        if r.status_code >= 400:
            raise IdentityError(f"Keycloak refused {method} {path}: {r.status_code} {r.text[:300]}")
        if r.status_code == 201 and "location" in r.headers:
            return r.headers["location"].rsplit("/", 1)[-1]
        return r.json() if r.content else None

    # ---- groups
    async def groups(self) -> list[dict[str, Any]]:
        return await self._call("GET", "/groups", params={"briefRepresentation": "false", "max": 500}) or []

    async def subgroups(self, group_id: str) -> list[dict[str, Any]]:
        return await self._call("GET", f"/groups/{group_id}/children", params={"max": 500}) or []

    async def group_by_name(self, name: str) -> dict[str, Any] | None:
        return next((g for g in await self.groups() if g["name"] == name), None)

    async def workspaces(self) -> list[dict[str, Any]]:
        parent = await self.group_by_name(WORKSPACES_GROUP)
        if not parent:
            return []
        return await self.subgroups(parent["id"])

    async def create_workspace(self, name: str) -> str:
        parent = await self.group_by_name(WORKSPACES_GROUP)
        if not parent:
            parent_id = await self._call("POST", "/groups", json={"name": WORKSPACES_GROUP})
        else:
            parent_id = parent["id"]
        return await self._call("POST", f"/groups/{parent_id}/children", json={"name": name})

    async def delete_group(self, group_id: str) -> None:
        await self._call("DELETE", f"/groups/{group_id}")

    async def group_members(self, group_id: str) -> list[dict[str, Any]]:
        return await self._call("GET", f"/groups/{group_id}/members", params={"max": 500}) or []

    # ---- users
    async def users(self, search: str = "") -> list[dict[str, Any]]:
        params: dict[str, Any] = {"max": 500, "briefRepresentation": "false"}
        if search:
            params["search"] = search
        return await self._call("GET", "/users", params=params) or []

    async def user(self, user_id: str) -> dict[str, Any]:
        return await self._call("GET", f"/users/{user_id}")

    async def user_groups(self, user_id: str) -> list[dict[str, Any]]:
        return await self._call("GET", f"/users/{user_id}/groups", params={"briefRepresentation": "true"}) or []

    async def create_user(self, username: str, email: str, first: str, last: str, password: str) -> str:
        return await self._call(
            "POST",
            "/users",
            json={
                "username": username,
                "email": email or None,
                "firstName": first,
                "lastName": last,
                "enabled": True,
                "emailVerified": bool(email),
                "credentials": [{"type": "password", "value": password, "temporary": True}],
            },
        )

    async def update_user(self, user_id: str, fields: dict[str, Any]) -> None:
        await self._call("PUT", f"/users/{user_id}", json=fields)

    async def reset_password(self, user_id: str, password: str, temporary: bool = True) -> None:
        await self._call(
            "PUT",
            f"/users/{user_id}/reset-password",
            json={"type": "password", "value": password, "temporary": temporary},
        )

    async def delete_user(self, user_id: str) -> None:
        await self._call("DELETE", f"/users/{user_id}")

    async def add_to_group(self, user_id: str, group_id: str) -> None:
        await self._call("PUT", f"/users/{user_id}/groups/{group_id}")

    async def remove_from_group(self, user_id: str, group_id: str) -> None:
        await self._call("DELETE", f"/users/{user_id}/groups/{group_id}")

    async def ready(self) -> bool:
        await self._auth()
        return True
