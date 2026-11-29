# Phased MVP plan

**Status:** Draft for review · **Last updated:** 2026-11-29

This plan delivers the architecture in [architecture.md](architecture.md) in five phases. Each phase ends with something usable and a clear exit check. Durations are rough estimates for a small team (2–3 engineers plus part-time design and security review) and will be refined after Phase 0.

| Phase | Theme | Rough duration | Outcome |
|---|---|---|---|
| 0 | Foundations | 1–2 weeks | Whole stack runs locally and in a dev cluster behind SSO. |
| 1 | **MVP**: builder + gateway | 4–6 weeks | Citizen developers build and publish governed agents; every LLM call goes through the gateway. |
| 2 | Governance + integrations | 4–6 weeks | Approvals, connectors, secrets vault, sandboxing, audit. Ready for a pilot group. |
| 3 | React portal shell | 6–8 weeks | Branded portal with catalogs, marketplace, dashboards; Langflow canvas embedded. |
| 4 | Multi-agent ecosystems + open models | 6–8 weeks | Durable agent teams on LangGraph, self-hosted HF models, evals. |

---

## Phase 0: Foundations

**Goal:** a reproducible stack and a working engineering setup.

- [ ] Repo structure as in architecture §7.3, CI (lint, tests, Trivy image scan), branch protection.
- [ ] Docker Compose stack: PostgreSQL, Redis, Keycloak, oauth2-proxy, Langflow (pinned), LiteLLM, Langfuse.
- [ ] Keycloak realm with the five platform roles and a test IdP.
- [ ] LiteLLM (open source features only, no enterprise license key) with two providers and the first aliases (`agent-default`, `agent-fast`, `embed-default`), provider keys from env/secret, not files.
- [ ] Langflow configured with PostgreSQL, auto-login off, behind oauth2-proxy.
- [ ] Helm umbrella chart deploying the same stack into a dev namespace.
- [ ] ADRs accepted for builder, frontend and integration layer.

**Exit check:** a new engineer runs `docker compose up`, signs in through Keycloak, and builds a Langflow flow that calls a model through LiteLLM, with the call visible in Langfuse.

---

## Phase 1: MVP (builder + gateway)

**Goal:** the smallest product a citizen developer can actually use safely.

**Builder**
- [ ] Themed Langflow fork: logo, colors, fonts, product name, starter templates.
- [ ] `adlc-components` package v0.1: `ADLC Model`, `ADLC Knowledge`, `ADLC Agent Call`.
- [ ] Hide raw provider components and custom-code editing for the Builder role.
- [ ] 5–10 starter templates (FAQ bot over documents, email triage, research assistant, data Q&A, agent-as-tool team).

**Gateway**
- [ ] Per-agent virtual keys created automatically when an agent is published (script or minimal Platform API endpoint).
- [ ] Model aliases with at least one fallback chain (frontier primary → second provider → Hugging Face hosted open model).
- [ ] Budgets and rate limits per agent key and per workspace.
- [ ] PII redaction guardrail on external providers.
- [ ] Usage and cost visible per agent in Langfuse.

**Publishing**
- [ ] Publish an agent as a REST endpoint (Langflow flow API) secured with an API key.
- [ ] Embeddable chat widget for a published agent.
- [ ] Basic workspaces (one per team) mapped from Keycloak groups.

**Exit check (demo script):**
1. A builder signs in with SSO and sees only approved components.
2. They build a document Q&A agent from a template in under 30 minutes, without code.
3. They publish it; it receives its own gateway key automatically.
4. An admin switches `agent-default` to another provider. The agent keeps working with no change.
5. The primary provider is made to fail; the fallback serves the request.
6. Cost and traces for that agent are visible per key.

---

## Phase 2: Governance + integrations

**Goal:** safe enough for a pilot group of real business users.

- [ ] Activepieces deployed behind SSO; first 10 approved connectors (for example M365/Google Workspace, Slack/Teams, Jira, ServiceNow, Salesforce, SQL).
- [ ] Approved connectors and workflows exposed as MCP tools; `ADLC Tool` component in Langflow.
- [ ] OpenBao for provider keys and connector credentials; rotation runbook.
- [ ] Platform API v1: workspaces, catalogs (models, components, tools, knowledge), agent lifecycle (draft → submitted → approved → published → retired), versioning.
- [ ] Reviewer approval flow with an automatic "what does this agent touch" summary.
- [ ] OPA policies: role × model alias × data classification × tool.
- [ ] Code sandbox (gVisor pods) for any code-execution tool.
- [ ] Egress NetworkPolicies so only the gateway reaches model providers and only Activepieces reaches SaaS.
- [ ] Audit log with SIEM export.
- [ ] Security review and penetration test of the pilot environment.

**Exit check:** a pilot team publishes an agent that reads tickets from a connected system and drafts replies, after reviewer approval, with every model call, tool call and admin action in the audit trail, and no path from an agent to a provider or SaaS API that bypasses the platform.

---

## Phase 3: React portal shell

**Goal:** a cohesive, branded product rather than a themed tool.

- [ ] React + TypeScript portal (Vite), design system matching the chosen theme.
- [ ] Home, agent catalog and marketplace, "my agents", request access to a model or tool.
- [ ] Approvals inbox for reviewers.
- [ ] Usage and cost dashboards per user, workspace and agent (from LiteLLM and Langfuse data).
- [ ] Langflow canvas embedded on the same domain with the same SSO session.
- [ ] Admin screens for catalogs, model aliases and policies (wrapping Platform API and LiteLLM admin API).
- [ ] Decision point: keep the embedded canvas or start our own React Flow canvas on Langflow's flow JSON (see ADR-0002).

**Exit check:** a builder never needs to see a raw Langflow, LiteLLM or Activepieces admin screen to do their job.

---

## Phase 4: Multi-agent ecosystems + open models

**Goal:** production-grade agent teams and data-sovereign model options.

- [ ] LangGraph runtime service (FastAPI + LangGraph, PostgreSQL checkpointer).
- [ ] "Team" nodes on the canvas (supervisor, worker, router, human approval) compiled into LangGraph graphs.
- [ ] Long-running and resumable runs, human-in-the-loop approvals in the portal.
- [ ] Agent-to-agent interoperability: agents published as MCP servers; evaluate A2A protocol support.
- [ ] Self-hosted open models via vLLM or TGI on GPU nodes; Restricted data routed only to them.
- [ ] Model catalog with license and data-classification metadata for Hugging Face models.
- [ ] Evaluation: test datasets per agent in Langfuse, regression evals required before re-publishing.

**Exit check:** a supervisor agent coordinates three worker agents on a multi-step business process with one human approval step, survives a pod restart mid-run, and can be pointed at a self-hosted open model for Restricted data by changing an alias.

---

## Cross-cutting work (every phase)

- Upstream tracking: monthly Langflow and LiteLLM upgrade, immediate upgrade for security advisories.
- Documentation for builders (how-to guides, template gallery) and for admins (runbooks).
- Cost tracking of the platform itself (GPU, provider spend).

## Backlog (To Do later)

- [ ] **LiteLLM enterprise features.** Phases 0–4 use only LiteLLM's open source (MIT) features. Once the platform is in production use, evaluate an enterprise license for:
  - SSO on the LiteLLM admin UI (replacing the internal-only oauth2-proxy setup)
  - Built-in audit logs for key, team and model changes
  - Enterprise guardrail integrations and secret-detection hooks
  - Advanced team/org management, per-team logging destinations and spend reporting
  - Key rotation and secret manager integrations
  - Enterprise support and SLA

  Decide based on what our own Platform API and portal already cover, cost, and how many admins need direct gateway access.

## Immediate next steps

1. Answer the open questions in [architecture.md §8](architecture.md#8-open-questions), especially cloud, IdP and frontier providers.
2. Start Phase 0: Compose stack and Keycloak realm.
3. Pick the Langflow release to pin and set up the fork.
