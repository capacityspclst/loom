# ADR-0004: Portable Kubernetes deployment, local sign-in and local models first

**Status:** Accepted · **Date:** 2026-11-29

## Context

The platform must start as a local proof of concept, yet be usable both by an individual on their own machine and by an enterprise on Azure Kubernetes Service (AKS) or another cloud. It must not be tied to one cloud. Sign-in starts with local accounts but must support Microsoft Entra ID. Models start local (Ollama or vLLM).

## Decision

1. **Kubernetes everywhere.** One Helm umbrella chart is the only deployment method. Locally it runs on a single-node cluster: k3s on GPU Linux machines such as the NVIDIA DGX Spark used for the POC, or k3d, kind, Docker Desktop or Rancher Desktop on laptops. There is no separate Docker Compose path to maintain.
2. **Profiles, not forks.** `values-personal.yaml` (single node, in-cluster data services, optional components off) and `values-enterprise.yaml` (HA, managed-service swap-ins, GPU pools). AKS is the reference enterprise target.
3. **Cloud services are optional swap-ins.** Every managed service has an in-cluster default. The core chart uses only standard Kubernetes APIs.
4. **Keycloak as the single identity broker.** Local accounts for the POC; Entra ID added as an OIDC identity provider in Keycloak later. Apps only ever trust Keycloak.
5. **Local models first.** vLLM (NVIDIA GPU, including the DGX Spark) and Ollama (Spark, laptops, CPU or Apple GPU) behind LiteLLM. Frontier providers come later behind the same aliases.

## Consequences

- One code path from laptop to enterprise; CI tests the personal profile on k3d for every PR.
- Local Kubernetes is heavier than Docker Compose. On a laptop, a full stack plus a 7–8B model needs roughly 32 GB RAM; a trimmed profile targets 16 GB. The DGX Spark (128 GB unified memory) runs the full stack with large models.
- The POC machine is arm64, so every image must be multi-arch.
- gVisor sandboxing is usually unavailable on desktops, so the personal profile uses restricted pods instead.
- Small local models are weaker at tool calling than frontier models, so templates are tuned for them and expectations are set in the POC.
- Moving to Entra ID or AKS is configuration and infrastructure work, not application changes.
