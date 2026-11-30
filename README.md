# Loom

A themed, low-code/no-code platform for building AI agents and multi-agent ecosystems, so citizen developers can create powerful agents inside secure, governed guardrails.

> **Status:** 0.3.0, a working POC on k3d and the NVIDIA DGX Spark. See [CHANGELOG.md](CHANGELOG.md) for what's in each release.

## What it is

- **Visual builder** based on [Langflow](https://github.com/langflow-ai/langflow) (MIT), themed and locked down for citizen developers.
- **Agent runtime** on [LangChain](https://github.com/langchain-ai/langchain) and [LangGraph](https://github.com/langchain-ai/langgraph) for single agents and durable multi-agent teams.
- **AI gateway** on [LiteLLM](https://github.com/BerriAI/litellm) (open source features only to start): one key per agent, model aliases, switching and fallbacks behind the scenes, budgets and central logging for every frontier and open model.
- **Local models first**: open models from [Hugging Face](https://huggingface.co) served by [Ollama](https://github.com/ollama/ollama) or [vLLM](https://github.com/vllm-project/vllm). Frontier models can be added later behind the same aliases.
- **Portable on Kubernetes**: one Helm chart that runs on a single machine (k3s on an NVIDIA DGX Spark for the POC, or k3d on a laptop) for an individual, or on AKS and any other cluster for an enterprise.
- **Business integrations** through the Loom Connector Hub: Entra ID, ServiceNow, Workday, Salesforce, any REST API or MCP server, set up once by admins and exposed to agents as governed tools and MCP servers ([docs/connectors](docs/connectors/README.md)).
- **One admin console** in the Loom UI to manage models (vLLM, Ollama), the LiteLLM gateway, users and sign-in (Keycloak), connectors and platform health, so nobody administers each component separately.
- **Governance:** sign-in and roles (Keycloak, local accounts to start, Entra ID ready), approved catalogs, policy (OPA), secrets vault, sandboxed code, PII guardrails, full audit and tracing (Langfuse).

## Architecture at a glance

```mermaid
flowchart LR
    U[Citizen developers<br/>and admins] --> SSO[SSO / Ingress]
    SSO --> UI[Themed builder + portal]
    UI --> RT[Agent runtime<br/>Langflow · LangGraph]
    RT --> GW[AI gateway<br/>LiteLLM]
    RT --> INT[Connector Hub<br/>tools / MCP]
    GW --> LM[Local models<br/>Ollama · vLLM]
    GW -.-> FM[Frontier models<br/>later]
    INT --> SYS[Business systems]
    CP[Control plane<br/>catalogs, approvals,<br/>policy, audit] -.-> UI
    CP -.-> RT
    CP -.-> GW
```

## Documentation

| Document | Contents |
|---|---|
| [docs/architecture.md](docs/architecture.md) | Goals, technology choices, component diagram, components, security model, frontend strategy, deployment profiles (local and AKS), open questions |
| [docs/mvp-plan.md](docs/mvp-plan.md) | Six delivery phases with scope and exit checks |
| [docs/adr/](docs/adr/) | Architecture decision records |
| [CHANGELOG.md](CHANGELOG.md) | Release notes and version history, newest first (also on the admin console's **Releases** page) |
| [docs/runbooks/releasing.md](docs/runbooks/releasing.md) | How to add release notes and cut a release |

## Roadmap

| Phase | Theme |
|---|---|
| 0 | Local Kubernetes foundations: one-command install on a laptop, local sign-in, local model |
| 1 | **MVP / POC**: themed builder, per-agent gateway keys, model switching and fallbacks, unified admin console, publishing, all local |
| 2 | Governance, integrations and Entra ID sign-in |
| 3 | Enterprise deployment on AKS (same chart, `enterprise` profile) |
| 4 | React portal shell: catalogs, marketplace, dashboards, embedded canvas |
| 5 | Multi-agent teams on LangGraph, frontier models, evals |

## License

To be decided. All core dependencies are MIT, Apache-2.0 or MPL-2.0.
