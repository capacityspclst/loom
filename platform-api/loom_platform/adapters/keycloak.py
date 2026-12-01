"""Identity adapter: Keycloak Admin REST API, limited to the Posterra realm.

The Platform API signs in as the service account of its own client
(loom-platform-api), which only holds realm-management roles in the Posterra
realm. Posterra roles are granted through the five role groups; workspaces are
groups under /workspaces.
"""

from __future__ import annotations

import json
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

    # ---- identity providers (Entra ID sign-in)
    async def entra_status(self, alias: str) -> dict[str, Any]:
        idp = await self._idp(alias)
        if idp is None:
            return {"configured": False, "alias": alias}
        cfg = idp.get("config") or {}
        tenant = cfg.get("issuer", "").split("login.microsoftonline.com/")[-1].split("/")[0]
        mappers = await self._call("GET", f"/identity-provider/instances/{alias}/mappers") or []
        groups = []
        for m in mappers:
            if m.get("identityProviderMapper") != "oidc-advanced-group-idp-mapper":
                continue
            try:
                claims = json.loads((m.get("config") or {}).get("claims") or "[]")
            except ValueError:
                claims = []
            gid = next((c.get("value") for c in claims if c.get("key") == "groups"), "")
            groups.append({"entra_group_id": gid, "loom_group": (m.get("config") or {}).get("group", "").lstrip("/")})
        return {
            "configured": True,
            "alias": alias,
            "enabled": bool(idp.get("enabled")),
            "display_name": idp.get("displayName") or "",
            "tenant_id": tenant,
            "client_id": cfg.get("clientId", ""),
            "group_mappings": groups,
            "redirect_uri_path": f"/realms/{self.realm}/broker/{alias}/endpoint",
        }

    async def _idp(self, alias: str) -> dict[str, Any] | None:
        try:
            return await self._call("GET", f"/identity-provider/instances/{alias}")
        except IdentityError as exc:
            if " 404 " in str(exc):
                return None
            raise

    async def configure_entra(
        self,
        alias: str,
        enabled: bool,
        tenant_id: str,
        client_id: str,
        client_secret: str,
        display_name: str,
        group_mappings: list[tuple[str, str]],
    ) -> dict[str, Any]:
        """Create or update Entra ID as an OIDC identity provider, with the
        same settings and mappers the chart's realm import uses."""
        existing = await self._idp(alias)
        if existing is None and not enabled:
            return await self.entra_status(alias)
        if existing is None and not client_secret:
            raise IdentityError("Give the client secret (or reuse an Entra ID connection's app registration).")
        base = f"https://login.microsoftonline.com/{tenant_id}"
        rep = {
            "alias": alias,
            "displayName": display_name,
            "providerId": "oidc",
            "enabled": enabled,
            "trustEmail": True,
            "storeToken": False,
            "firstBrokerLoginFlowAlias": "first broker login",
            "syncMode": "FORCE",
            "config": {
                "issuer": f"{base}/v2.0",
                "authorizationUrl": f"{base}/oauth2/v2.0/authorize",
                "tokenUrl": f"{base}/oauth2/v2.0/token",
                "jwksUrl": f"{base}/discovery/v2.0/keys",
                "logoutUrl": f"{base}/oauth2/v2.0/logout",
                "userInfoUrl": "https://graph.microsoft.com/oidc/userinfo",
                "clientId": client_id,
                # Keycloak keeps the stored secret when it gets its mask back.
                "clientSecret": client_secret or "**********",
                "clientAuthMethod": "client_secret_post",
                "defaultScope": "openid profile email",
                "validateSignature": "true",
                "useJwksUrl": "true",
                "pkceEnabled": "true",
                "pkceMethod": "S256",
                "syncMode": "FORCE",
            },
        }
        if existing is None:
            await self._call("POST", "/identity-provider/instances", json=rep)
        else:
            rep["internalId"] = existing.get("internalId")
            await self._call("PUT", f"/identity-provider/instances/{alias}", json=rep)
        # Mappers: email + one group mapper per mapping, replaced as a set.
        current = await self._call("GET", f"/identity-provider/instances/{alias}/mappers") or []
        for m in current:
            if m.get("name", "").startswith(("group-", "email")):
                await self._call("DELETE", f"/identity-provider/instances/{alias}/mappers/{m['id']}")
        wanted = [
            {
                "name": "email",
                "identityProviderAlias": alias,
                "identityProviderMapper": "oidc-user-attribute-idp-mapper",
                "config": {"claim": "email", "user.attribute": "email", "syncMode": "FORCE"},
            }
        ]
        for i, (gid, group) in enumerate(group_mappings):
            wanted.append(
                {
                    "name": f"group-{i}-{group.replace('/', '-')}",
                    "identityProviderAlias": alias,
                    "identityProviderMapper": "oidc-advanced-group-idp-mapper",
                    "config": {
                        "claims": json.dumps([{"key": "groups", "value": gid}]),
                        "are.claim.values.regex": "false",
                        "group": f"/{group}",
                        "syncMode": "FORCE",
                    },
                }
            )
        for m in wanted:
            await self._call("POST", f"/identity-provider/instances/{alias}/mappers", json=m)
        return await self.entra_status(alias)

    async def ready(self) -> bool:
        await self._auth()
        return True
