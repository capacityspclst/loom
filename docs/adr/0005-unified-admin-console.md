# ADR-0005: One admin console for the whole stack

**Status:** Accepted · **Date:** 2026-11-29

## Context

Posterra is built from several open source components, each with its own admin UI and API: LiteLLM, vLLM, Ollama, Keycloak, Langflow, Activepieces, Langfuse, OPA and Kubernetes itself. Asking admins (especially an individual running Posterra on one machine) to learn and operate each one separately defeats the goal of an easy, citizen-friendly platform.

## Decision

- Build a **Posterra Admin Console** inside the main Posterra UI, backed by the **Platform API**.
- The Platform API has one **admin adapter** per component that calls that component's public admin API (or the Kubernetes API for vLLM deployments and platform health).
- Changes are stored as desired state, applied by the adapters, checked by OPA and recorded in the audit log.
- Native admin UIs stay installed but internal-only, for break-glass troubleshooting.
- The console is the first piece of the React UI and ships in **Phase 1**, ahead of the full portal (Phase 4).

## Consequences

- Admins learn one tool; the stack behind it can change without retraining.
- We own and maintain adapters, and must test them against each component upgrade. Adapters are versioned alongside the pinned component versions.
- React UI work starts in Phase 1 rather than Phase 4, which adds frontend effort to the MVP.
- Features that some components keep in paid editions are covered by our own Platform API instead, in line with the open-source-first rule for LiteLLM.
