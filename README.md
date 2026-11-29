# ADLC Studio (working name)

A themed, low-code/no-code platform for building AI agents and multi-agent ecosystems, so citizen developers can create powerful agents inside secure, governed guardrails.

> **Status:** planning. This repository currently contains the architecture and phased MVP plan. No code yet.

## What it is

- **Visual builder** based on [Langflow](https://github.com/langflow-ai/langflow) (MIT), themed and locked down for citizen developers.
- **Agent runtime** on [LangChain](https://github.com/langchain-ai/langchain) and [LangGraph](https://github.com/langchain-ai/langgraph) for single agents and durable multi-agent teams.
- **AI gateway** on [LiteLLM](https://github.com/BerriAI/litellm) (open source features only to start): one key per agent, model aliases, switching and fallbacks behind the scenes, budgets and central logging for every frontier and open model.
- **Open models** from [Hugging Face](https://huggingface.co), hosted or self-hosted, in the same catalog as frontier models.
- **Business integrations** through [Activepieces](https://github.com/activepieces/activepieces) (MIT), exposed to agents as MCP tools.
- **Governance:** SSO and roles (Keycloak), approved catalogs, policy (OPA), secrets vault, sandboxed code, PII guardrails, full audit and tracing (Langfuse).

## Architecture at a glance

```mermaid
flowchart LR
    U[Citizen developers<br/>and admins] --> SSO[SSO / Ingress]
    SSO --> UI[Themed builder + portal]
    UI --> RT[Agent runtime<br/>Langflow · LangGraph]
    RT --> GW[AI gateway<br/>LiteLLM]
    RT --> INT[Integrations<br/>Activepieces / MCP]
    GW --> FM[Frontier models]
    GW --> HF[Hugging Face /<br/>self-hosted models]
    INT --> SYS[Business systems]
    CP[Control plane<br/>catalogs, approvals,<br/>policy, audit] -.-> UI
    CP -.-> RT
    CP -.-> GW
```

## Documentation

| Document | Contents |
|---|---|
| [docs/architecture.md](docs/architecture.md) | Goals, technology choices, component diagram, components, security model, frontend strategy, deployment, open questions |
| [docs/mvp-plan.md](docs/mvp-plan.md) | Five delivery phases with scope and exit checks |
| [docs/adr/](docs/adr/) | Architecture decision records |

## Roadmap

| Phase | Theme |
|---|---|
| 0 | Foundations: local and dev-cluster stack behind SSO |
| 1 | **MVP**: themed builder, per-agent gateway keys, model switching and fallbacks, publishing |
| 2 | Governance and integrations: approvals, connectors, secrets, sandboxing, audit |
| 3 | React portal shell: catalogs, marketplace, dashboards, embedded canvas |
| 4 | Multi-agent teams on LangGraph, self-hosted open models, evals |

## License

To be decided. All core dependencies are MIT, Apache-2.0 or MPL-2.0.
