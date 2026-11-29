# Architecture

**Status:** Draft for review · **Last updated:** 2026-11-29

This document describes the target architecture of **ADLC Studio** (working name), a themed low-code/no-code platform for building AI agents and multi-agent systems. It is aimed at citizen developers, with the guardrails IT and security teams need.

The phased delivery plan lives in [mvp-plan.md](mvp-plan.md). Key decisions are recorded in [adr/](adr/).

---

## 1. Goals and non-goals

### Goals

1. **Citizen development.** Business users build, test and publish agents on a visual canvas without writing code.
2. **Multi-agent ecosystems.** Agents can call tools, other agents and business workflows, and can be composed into supervised teams.
3. **One AI gateway.** Every LLM call goes through a central gateway. Each agent gets one key. Models can be switched, load-balanced or failed over behind the scenes without touching the agent.
4. **Secure by default.** SSO, role-based access, approved component and tool catalogs, secrets kept out of flows, sandboxed code, full audit trail.
5. **Open source foundation.** Built on permissively licensed projects (MIT / Apache-2.0) so the platform can be themed, extended and redistributed.
6. **Open models as first-class.** Hugging Face models (hosted or self-hosted) sit beside frontier models in the same catalog.

### Non-goals (for now)

- Building our own visual canvas from scratch. We start from Langflow and only replace parts when there is a clear reason.
- Training or fine-tuning models. We consume models; fine-tuning can be added later through Hugging Face.
- A public multi-tenant SaaS. The first target is a single organization (one tenant, many teams/workspaces).

---

## 2. Technology choices

| Concern | Choice | License | Why |
|---|---|---|---|
| Visual agent builder | **Langflow** (pinned 1.x, thin fork) | MIT | Mature drag-and-drop canvas for LangChain-based agents, Python custom components, flows exposed as APIs and MCP servers. |
| Agent runtime (simple flows) | Langflow engine + **LangChain** components | MIT | What Langflow already runs. Good enough for single agents and agents-as-tools. |
| Agent runtime (durable multi-agent) | **LangGraph** library in our own runtime service | MIT | Stateful graphs, checkpointing, human-in-the-loop, supervisor/swarm patterns. We use the OSS library, not the commercial LangGraph Platform. |
| AI gateway | **LiteLLM Proxy** (open source features only to start) | MIT (core) | OpenAI-compatible API over 100+ providers, virtual keys, model aliases, fallbacks, budgets, rate limits, logging callbacks. Enterprise features are a later To Do. |
| Open models | **Hugging Face** (Inference Endpoints, or self-hosted TGI / vLLM) | Apache-2.0 (TGI, vLLM) | Open-weight chat and embedding models, routed through the gateway like any other model. |
| Business integrations | **Activepieces** (recommended) | MIT (community edition) | 280+ connectors, visual workflow builder for citizen users, pieces exposed as MCP tools. See [ADR-0003](adr/0003-integration-layer.md). |
| Identity / SSO | **Keycloak** | Apache-2.0 | OIDC/SAML, federates to Entra ID / Okta / Google, groups map to platform roles. |
| Policy | **Open Policy Agent (OPA)** | Apache-2.0 | One place for "who can use which model, tool, connector, data". |
| Secrets | **OpenBao** (or HashiCorp Vault / cloud KMS if already licensed) | MPL-2.0 | Provider keys and connector credentials never stored in flows. |
| Tracing and evals | **Langfuse** | MIT (core) | LLM traces, prompt versions, cost, evaluation datasets. LiteLLM and Langflow both integrate with it. |
| PII / content guardrails | **Microsoft Presidio** + LiteLLM guardrail hooks | MIT | Redact or block PII before it leaves for a frontier model. |
| Data stores | **PostgreSQL** (+ **pgvector**), **Redis**, S3-compatible object storage | PostgreSQL / BSD | Keep the footprint small. Qdrant can be added if vector scale demands it. |
| Portal UI (Phase 3) | **React + TypeScript** (Vite), React Flow where needed | MIT | Custom shell for catalogs, governance and dashboards that embeds the Langflow canvas. |
| Deployment | Docker Compose (dev), **Kubernetes + Helm** (prod) | — | Langflow, LiteLLM, Keycloak, Langfuse and Activepieces all ship container images and Helm charts. |

**Not chosen as core:** n8n. Its Sustainable Use License is not an open source license and restricts offering it as part of a product. It can still be used internally behind the integration layer if the organization already runs it, but the platform must not depend on it.

---

## 3. Component diagram

```mermaid
flowchart LR
    subgraph Users
        CD[Citizen developer]
        ADM[Platform admin / reviewer]
        APP[Business apps / chat channels]
    end

    subgraph Edge["Edge"]
        ING[Ingress + WAF<br/>TLS, rate limits]
        OAP[oauth2-proxy<br/>OIDC session]
    end

    subgraph Experience["Experience layer"]
        PORTAL[ADLC Portal<br/>React shell · Phase 3]
        LF_UI[Langflow canvas<br/>themed fork]
    end

    subgraph Control["Control plane"]
        KC[Keycloak<br/>SSO, groups]
        PLAT[Platform API<br/>workspaces, catalogs,<br/>publishing, approvals]
        OPA[OPA<br/>policy decisions]
        AUD[(Audit log)]
    end

    subgraph Runtime["Agent runtime"]
        LF_API[Langflow backend<br/>flow execution, flow APIs, MCP]
        LG[LangGraph runtime<br/>durable multi-agent · Phase 4]
        SBX[Code sandbox<br/>gVisor pods]
    end

    subgraph Gateway["AI gateway"]
        LLM[LiteLLM Proxy<br/>virtual keys, aliases,<br/>fallbacks, budgets]
        GR[Guardrails<br/>Presidio, moderation]
    end

    subgraph Models["Model providers"]
        FM[Frontier APIs<br/>Anthropic, OpenAI, Google,<br/>Azure, Bedrock]
        HF[Hugging Face<br/>Inference Endpoints]
        SH[Self-hosted open models<br/>vLLM / TGI]
    end

    subgraph Integrations["Integration layer"]
        AP[Activepieces<br/>connectors as MCP tools]
        SaaS[(SaaS and internal systems)]
    end

    subgraph Data["Data and observability"]
        PG[(PostgreSQL + pgvector)]
        RD[(Redis)]
        S3[(Object storage)]
        VAULT[OpenBao<br/>secrets]
        LFU[Langfuse<br/>traces, cost, evals]
        OTEL[OTel + Prometheus/Grafana]
    end

    CD --> ING
    ADM --> ING
    APP --> ING
    ING --> OAP
    OAP --> PORTAL
    OAP --> LF_UI
    ING -->|published agent APIs<br/>API key / OAuth| LF_API

    OAP -. OIDC .-> KC
    PORTAL --> PLAT
    LF_UI --> LF_API
    PLAT --> KC
    PLAT --> OPA
    PLAT --> LF_API
    PLAT --> LLM
    PLAT --> AUD

    LF_API --> LLM
    LF_API --> AP
    LF_API --> SBX
    LF_API --> LG
    LG --> LLM
    LG --> AP

    LLM --> GR
    LLM --> FM
    LLM --> HF
    LLM --> SH

    AP --> SaaS

    LF_API --> PG
    LLM --> PG
    LLM --> RD
    LF_API --> S3
    LLM -. provider keys .-> VAULT
    AP -. connector creds .-> VAULT
    LLM -. callbacks .-> LFU
    LF_API -. traces .-> LFU
    Runtime -. metrics .-> OTEL
```

### Request path for a published agent

```mermaid
sequenceDiagram
    autonumber
    participant C as Client app
    participant LF as Langflow flow API
    participant GW as LiteLLM gateway
    participant G as Guardrails
    participant M as Model (alias "agent-default")
    participant T as Activepieces tool (MCP)
    participant O as Langfuse

    C->>LF: POST /api/v1/run/{flow} (agent API key)
    LF->>GW: chat completion, model="agent-default", virtual key sk-agent-123
    GW->>GW: check key, budget, rate limit, allowed models
    GW->>G: pre-call guardrails (PII redaction)
    GW->>M: route to primary deployment
    M-->>GW: tool call requested
    GW-->>LF: response
    LF->>T: invoke approved tool (scoped connection)
    T-->>LF: result
    LF->>GW: follow-up completion
    GW->>M: primary fails → fallback deployment
    M-->>GW: final answer
    GW-->>O: log tokens, cost, latency per key
    LF-->>C: answer
```

---

## 4. Components in detail

### 4.1 Builder: Langflow (themed fork)

- **MVP approach:** a thin fork of Langflow pinned to a tested 1.x release. Changes are limited to theming (logo, colors, fonts, copy), hiding components that are not on the approved list, and adding our own component bundle. Keeping the diff small lets us take upstream security fixes quickly.
- **Custom component bundle (`adlc-components`)** installed into Langflow:
  - `ADLC Model`: the only LLM / embedding component exposed to citizen users. It always points at the LiteLLM gateway, shows only the model aliases the user is allowed to use, and injects the agent's virtual key at runtime. Direct provider components (OpenAI, Anthropic, etc.) are hidden.
  - `ADLC Tool`: lists approved Activepieces connectors and MCP servers from the catalog.
  - `ADLC Knowledge`: governed retrieval over approved document collections (pgvector).
  - `ADLC Agent Call`: calls another published agent, so agents can be composed into teams.
- **Configuration hardening:** `LANGFLOW_AUTO_LOGIN=false`, PostgreSQL instead of SQLite, a fixed component path, custom-code editing disabled for non-admin roles, and the version pinned to a release with all known security advisories fixed (for example the 2025 code-validation RCE, CVE-2025-3248, fixed in 1.3.0).
- **Long term:** see §6, Frontend strategy.

### 4.2 AI gateway: LiteLLM Proxy

The gateway is a separate service with its own database. It is the only component that holds provider credentials.

- **One virtual key per agent.** When an agent is published, the Platform API creates a LiteLLM virtual key tagged with the agent id, workspace and owner. The key is scoped to a list of model aliases and has a budget and RPM/TPM limits.
- **Model aliases, not model names.** Agents ask for `agent-default`, `agent-fast`, `agent-reasoning`, `embed-default`. The gateway maps each alias to one or more deployments, so admins can move an alias from one provider to another (or to an open model on Hugging Face) without any agent change.
- **Routing:** fallbacks on error or timeout, load balancing across deployments, context-window fallbacks, and cost- or latency-based routing where useful.
- **Budgets and limits** per key, per team (workspace) and per user, with alerts.
- **Guardrails:** pre-call PII redaction (Presidio), optional moderation, and a deny-list of models per data classification.
- **Logging:** every call is logged with key, alias, real model, tokens, cost and latency to PostgreSQL, and traces go to Langfuse.
- **Open source features only (for now).** We use only the MIT-licensed LiteLLM proxy features: virtual keys, model aliases, routing and fallbacks, budgets and rate limits, logging and callbacks, and custom guardrail hooks. No LiteLLM enterprise license key is configured. Gaps are covered by our own components:

  | Need | Enterprise feature we skip | How we cover it with OSS |
  |---|---|---|
  | Admin access control | LiteLLM admin UI SSO | Admin UI kept internal-only behind oauth2-proxy + Keycloak, limited to platform admins; builders use our portal instead |
  | Audit trail | LiteLLM audit logs | Platform API audit log records key, alias and budget changes; LiteLLM spend logs + Langfuse cover call-level history |
  | Guardrails | Enterprise guardrail integrations | Presidio and moderation via LiteLLM custom callback hooks |
  | Team / org admin | Advanced org and team management | Workspaces and roles live in our Platform API; it creates LiteLLM keys and teams through the OSS API |

  The exact OSS/enterprise split must be re-checked against the LiteLLM version we pin.
- **To Do (later):** evaluate LiteLLM enterprise features once the platform is in production use. See the backlog item in [mvp-plan.md](mvp-plan.md#backlog-to-do-later).

### 4.3 Agent runtime

| Pattern | Where it runs | Phase |
|---|---|---|
| Single agent with tools, RAG, memory | Langflow engine | MVP |
| Agent calls other agents as tools | Langflow (`ADLC Agent Call`) | MVP |
| Supervisor / swarm teams, long-running work, human approval steps, resumable state | LangGraph runtime service with a PostgreSQL checkpointer | Phase 4 |

The LangGraph runtime is a small Python service we own (FastAPI + LangGraph library). A citizen user designs the team on the canvas using a restricted set of "team" nodes. The platform compiles that design into a LangGraph graph and runs it in the runtime service. This keeps the canvas simple while giving production multi-agent workloads checkpointing, retries and human-in-the-loop.

### 4.4 Integration layer: Activepieces

Recommended over n8n (see [ADR-0003](adr/0003-integration-layer.md)).

- Runs as its own service. Citizen users can build simple business workflows in it, and admins approve connectors and connections.
- Approved pieces and workflows are exposed to agents as **MCP tools**, which Langflow agents can call through `ADLC Tool`.
- Connection credentials live in the integration layer (backed by the secrets store), not in agent flows.

### 4.5 Hugging Face and open models

- **Hosted:** Hugging Face Inference Endpoints or Inference Providers, added to LiteLLM as deployments.
- **Self-hosted:** vLLM or TGI on GPU nodes in the cluster for data that cannot leave the network. LiteLLM routes to them over the OpenAI-compatible API.
- **Embeddings:** an open embedding model (for example from the BGE or E5 families) behind `embed-default`.
- **Model catalog:** admins approve models (license, data classification allowed, cost) before they become available as an alias.

### 4.6 Control plane: Platform API

A small service (Python/FastAPI, to share code with the runtime) that owns the things Langflow does not:

- Workspaces (teams), membership and role mapping from Keycloak groups.
- Catalogs: approved models (aliases), components, tools/connectors, knowledge collections.
- Agent lifecycle: draft → submitted → approved → published → retired, with versioning.
- Publishing: creates the agent's gateway key, registers its API endpoint, applies policy.
- Audit log of every admin and lifecycle action.
- Policy checks delegated to OPA.

In the MVP this can start as a few scripts and an admin page. It becomes the backend of the React portal in Phase 3.

---

## 5. Security model

### 5.1 Identity and access

- **SSO everywhere.** Keycloak federates to the corporate IdP. Langflow, the portal, Langfuse, Activepieces and the LiteLLM admin UI sit behind oauth2-proxy, so nothing is reachable without an SSO session.
- **Roles** (mapped from IdP groups):

| Role | Can do |
|---|---|
| Viewer | Use published agents they are granted. |
| Builder (citizen developer) | Build and test agents in their workspace using approved components, models and tools. Cannot write custom code or add connectors. |
| Workspace owner | Manage members, submit agents for approval, see workspace cost. |
| Reviewer | Approve or reject agents, tools and model access requests. |
| Platform admin | Manage catalogs, gateway models, policies, custom components. |

- **Least privilege for agents.** Each published agent has its own gateway key, its own scoped tool connections, and only the knowledge collections it was approved for.

### 5.2 Guardrails on what citizens can build

- **Approved component catalog.** Only components in the catalog appear on the canvas for builders.
- **No arbitrary code for builders.** Custom Python components and code-editing are admin-only. Admin-authored components are code-reviewed and shipped as a versioned package.
- **Sandboxed execution.** Any code-execution tool (for example a "run Python" tool for data analysis) runs in an isolated pod (gVisor runtime class) with no network, CPU/memory/time limits and an ephemeral filesystem.
- **Approval before publishing.** Drafts can run only in the builder's own test context. Publishing to other users or to an external API requires reviewer approval, with an automatic check of which models, tools and data the agent touches.

### 5.3 Data protection

- **Secrets** live only in OpenBao (or the cloud KMS). Provider keys are injected into LiteLLM, connector credentials into Activepieces. Flows reference credentials by name and never contain them.
- **Data classification** on knowledge collections and connectors (for example Public / Internal / Confidential / Restricted). Policy decides which model aliases may receive which class. Restricted data can be limited to self-hosted open models.
- **PII redaction** at the gateway before calls to external providers.
- **Encryption** in transit (TLS everywhere, mTLS inside the mesh as a later hardening step) and at rest (database and object storage).

### 5.4 Network

- Only the ingress is public. Internal services talk over cluster networking with Kubernetes NetworkPolicies.
- **Egress control:** agent runtime pods can reach only the gateway, the integration layer and internal stores. Only LiteLLM may call model providers and only Activepieces may call SaaS systems. This makes the gateway a real choke point, not a convention.

### 5.5 Audit and monitoring

- Every LLM call (who, which agent, which model, tokens, cost) in LiteLLM logs and Langfuse.
- Every lifecycle and admin action in the platform audit log.
- Every tool invocation traced in Langfuse.
- Logs shipped to the organization's SIEM.
- Dependency and image scanning in CI (for example Trivy and Dependabot), with a fast path for upstream Langflow and LiteLLM security releases.

### 5.6 Main risks and mitigations

| Risk | Mitigation |
|---|---|
| Langflow has had serious RCE advisories | Pin and patch quickly, disable code editing for builders, never expose the Langflow API without auth, isolate Langflow pods from provider and SaaS egress. |
| Prompt injection through tools or documents | Tool allow-lists per agent, human approval for side-effecting tools, output guardrails, tracing to investigate incidents. |
| Runaway cost | Per-key and per-workspace budgets and rate limits in the gateway, alerts, cheap default aliases. |
| Shadow keys (users bringing their own provider keys) | Provider components hidden, egress blocked except via the gateway. |
| Upstream drift in the fork | Thin fork, theming via config and CSS where possible, automated upstream rebase in CI. |

---

## 6. Frontend strategy

**Decision:** customize Langflow now, build a React shell around it later, and only replace the canvas if we must. See [ADR-0002](adr/0002-frontend-strategy.md).

1. **MVP: themed fork.** Change branding and hide what builders should not see. Fastest path to something usable.
2. **Phase 3: React portal shell.** A separate React + TypeScript app that owns the experience: home page, agent catalog and marketplace, approvals, cost and usage dashboards, workspace admin. The Langflow canvas is embedded for building (same domain, same SSO session), and the portal talks to Langflow's REST API and our Platform API.
3. **Later, only if needed: own canvas.** If the embedded canvas limits us (UX, theming, governance hooks), build our own React Flow canvas that reads and writes Langflow's flow JSON and keeps Langflow's backend as the engine. The portal shell from step 2 is reused, so no work is thrown away.

---

## 7. Deployment

### 7.1 Environments

| Environment | How | Purpose |
|---|---|---|
| Local dev | Docker Compose (`deploy/compose/`) | Everything on one machine, with a mock or low-cost model alias. |
| Dev / test | Kubernetes namespace, Helm | Integration tests, demos. |
| Production | Kubernetes, Helm, GitOps (Argo CD or Flux) | HA, autoscaling, backups. |

### 7.2 Kubernetes layout

| Namespace | Workloads |
|---|---|
| `adlc-edge` | Ingress controller, oauth2-proxy, cert-manager |
| `adlc-identity` | Keycloak |
| `adlc-app` | Portal, Platform API, Langflow frontend and backend (backend scales horizontally, with separate pods for building vs. serving published agents) |
| `adlc-runtime` | LangGraph runtime, code sandbox pods (gVisor) |
| `adlc-gateway` | LiteLLM Proxy (2+ replicas), guardrail services |
| `adlc-integrations` | Activepieces |
| `adlc-models` | vLLM / TGI on GPU nodes (optional) |
| `adlc-data` | PostgreSQL (or managed), Redis, OpenBao |
| `adlc-observability` | Langfuse, OTel collector, Prometheus, Grafana |

- Managed PostgreSQL, Redis and object storage from the cloud provider are recommended for production.
- Cloud-agnostic by design. The only cloud-specific parts are managed data services and the IdP federation.
- Backups: database point-in-time recovery, flow definitions also exported to Git on publish.

### 7.3 Proposed repository layout

```
.
├── README.md
├── docs/                    # architecture, plan, ADRs, runbooks
├── deploy/
│   ├── compose/             # local docker-compose stack
│   └── helm/                # umbrella chart + values per environment
├── gateway/                 # LiteLLM config, model aliases, guardrail hooks
├── langflow/                # fork as a git submodule or patch set + theme
├── components/              # adlc-components Python package for Langflow
├── platform-api/            # control plane service
├── runtime/                 # LangGraph runtime service (Phase 4)
├── portal/                  # React shell (Phase 3)
├── policies/                # OPA policies
└── .github/workflows/       # CI: lint, test, scan, build images
```

---

## 8. Open questions

1. **Product name and theme.** What brand, colors and tone should the themed UI use?
2. **Cloud and IdP.** Which cloud (or on-prem) and which corporate IdP (Entra ID, Okta, Google)?
3. **Frontier providers.** Which providers and accounts will the gateway start with?
4. **Data residency.** Any data that must never leave the network (drives self-hosted open models and GPU budget)?
5. **Integration layer.** Confirm Activepieces, or does the organization already run n8n internally?
6. **Scale.** Expected number of builders, published agents and requests per day in year one.
