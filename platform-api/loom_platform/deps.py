"""Adapter singletons, created at startup."""

from __future__ import annotations

from dataclasses import dataclass

from .adapters.keycloak import Keycloak
from .adapters.kube import Kube
from .adapters.langflow import Langflow
from .adapters.litellm import LiteLLM
from .config import Settings


@dataclass
class Adapters:
    gateway: LiteLLM
    identity: Keycloak
    kube: Kube
    builder: Langflow

    @classmethod
    def from_settings(cls, s: Settings) -> Adapters:
        return cls(
            gateway=LiteLLM(s.litellm_url, s.litellm_master_key),
            identity=Keycloak(s.keycloak_url, s.keycloak_realm, s.keycloak_client_id, s.keycloak_client_secret),
            kube=Kube(s.kube_api, s.namespace),
            builder=Langflow(
                s.langflow_url, superuser=s.langflow_superuser, superuser_password=s.langflow_superuser_password
            ),
        )

    async def close(self) -> None:
        await self.gateway.close()
        await self.identity.close()
        await self.kube.close()


_adapters: Adapters | None = None


def set_adapters(a: Adapters) -> None:
    global _adapters
    _adapters = a


def adapters() -> Adapters:
    assert _adapters is not None, "adapters not initialised"
    return _adapters
