<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg">
    <img alt="Loom: the control plane for all AI use" src="docs/images/banner-light.svg" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/capacityspclst/loom/releases/tag/v0.4.0"><img alt="Release 0.4.0" src="https://img.shields.io/badge/release-0.4.0-2A3A8C?style=flat-square"></a>
  <a href="https://github.com/capacityspclst/loom/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/capacityspclst/loom/ci.yml?branch=main&style=flat-square&label=ci"></a>
  <img alt="Runs on Kubernetes" src="https://img.shields.io/badge/runs%20on-Kubernetes%20%C2%B7%20Helm-D4931C?style=flat-square">
  <img alt="Local models first" src="https://img.shields.io/badge/local%20models-first-1F8A5B?style=flat-square">
  <img alt="Open source stack" src="https://img.shields.io/badge/stack-MIT%20%C2%B7%20Apache--2.0-555?style=flat-square">
</p>

<p align="center">
  <a href="#why-loom">Why Loom</a> ·
  <a href="#what-you-get">What you get</a> ·
  <a href="#a-look-inside">A look inside</a> ·
  <a href="#how-it-fits-together">Architecture</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#documentation">Docs</a>
</p>

---

Loom is one place to **build AI agents, run every model call through a governed gateway, and see all AI use in the company**, sanctioned or not. Citizen developers build agents in a themed, locked-down builder. Admins get one console for models, keys, policies, cost, compliance and the agents themselves. Everyone gets a page that shows them their own AI use.

It runs on a laptop, on an NVIDIA DGX Spark, or on AKS and any other Kubernetes cluster, from **one Helm chart**, with local open models first and frontier models behind the same aliases.

## Why Loom

Most AI gateways see only the calls that go through them. Most AI governance tools see only what someone typed into a spreadsheet. Loom joins the two.

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>🔭 See all of it</h3>
      Finds the AI apps people actually use from Entra ID and proxy logs, pulls in usage from outside the gateway, and keeps a live inventory of every agent, whoever built it.
    </td>
    <td width="33%" valign="top">
      <h3>🛡️ Govern every call</h3>
      Policies check every model call and every connector action. Block secrets, redact personal data, keep MCP clients read-only, and replay a policy on past calls before it goes live.
    </td>
    <td width="33%" valign="top">
      <h3>💷 Prove it and pay for it</h3>
      Charge every AI cost to a cost centre, prove a cheaper model is good enough before switching, and hand an assessor a signed evidence pack for the EU AI Act, ISO 42001 and the NIST AI RMF.
    </td>
  </tr>
</table>

## What you get

| | Feature | What it does |
|---|---|---|
| 🧩 | **Studio** | A themed [Langflow](https://github.com/langflow-ai/langflow) builder for citizen developers, with approved components, publishing and per-agent gateway keys. |
| 🚦 | **AI gateway** | [LiteLLM](https://github.com/BerriAI/litellm) with model aliases, fallbacks, budgets and one key per agent, app or person. |
| 🖥️ | **Local models** | Open models from [Hugging Face](https://huggingface.co) on [Ollama](https://github.com/ollama/ollama) or [vLLM](https://github.com/vllm-project/vllm), with frontier models behind the same aliases. |
| 🌍 | [**AI estate**](docs/ai-estate.md) | Discovers shadow AI from Entra ID and proxy logs, then sanctions it, moves it behind a Loom key, or blocks it. |
| 📊 | [**AI usage**](docs/ai-usage.md) | Usage and spend from inside and outside Loom in one view, by person, team, app and model. |
| 🧾 | [**AI ledger**](docs/ai-ledger.md) | Every AI cost, from gateway spend to local GPUs and seat licences, charged to cost centres and exported as FOCUS. |
| 📜 | [**Policies**](docs/policies.md) | OPA policies on model calls and connector actions, with monitor mode and replay against past calls. |
| 🤖 | [**Agents**](docs/agent-inventory.md) | One inventory of every agent, with risk scores, owners who confirm them every quarter, and a switch to turn each one off. |
| 💡 | [**Savings**](docs/savings.md) | Replays real calls on a cheaper or local model, has a judge compare the answers, and switches the alias in one click when quality holds. |
| ✅ | [**Compliance**](docs/compliance.md) | Controls rated from what Loom records, notes for the rest, and signed, verifiable evidence packs. |
| 💬 | [**Ask Loom**](docs/aiops-copilot.md) | An AIOps copilot that answers from Loom's own records, shows its working, and drafts ServiceNow incidents. |
| 🙋 | [**My AI**](docs/aiops-copilot.md#my-ai) | Every person's own use, keys, limits and the policies that apply to them. |
| ⚖️ | [**Legal discovery**](docs/legal-discovery.md) | A hash-chained record of prompts and responses, with legal holds and audited search. |
| 🔌 | [**Connector Hub**](docs/connectors/README.md) | Entra ID, ServiceNow, Workday, Salesforce, any REST API or MCP server, set up once and given to agents as governed tools. |
| 📈 | [**Observability**](docs/observability.md) | Traces, metrics and alerts across the gateway, agents and connectors, with Grafana dashboards. |

## A look inside

<table>
  <tr>
    <td width="50%"><img src="docs/images/ai-estate.png" alt="AI estate: every AI app people use, with risk and a decision for each"><br><sub><b>AI estate.</b> Shadow AI found in Entra ID and proxy logs, each with a risk score and a decision.</sub></td>
    <td width="50%"><img src="docs/images/ask-loom.png" alt="Ask Loom: the copilot explains a spend spike and drafts an incident"><br><sub><b>Ask Loom.</b> Why did spend change? The copilot shows what it looked at and drafts the incident.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/ai-ledger.png" alt="AI ledger: every AI cost charged to a cost centre"><br><sub><b>AI ledger.</b> Gateway, local GPU, outside use and seats, charged to cost centres.</sub></td>
    <td width="50%"><img src="docs/images/agents.png" alt="Agents: one inventory with risk, owners and attestation"><br><sub><b>Agents.</b> Every agent with its risk, its owner and when it was last confirmed.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/policies.png" alt="Policies: rules checked before every model call and connector action"><br><sub><b>Policies.</b> Block, redact or log, and replay each policy on past calls first.</sub></td>
    <td width="50%"><img src="docs/images/compliance.png" alt="Compliance: EU AI Act, ISO 42001 and NIST AI RMF controls"><br><sub><b>Compliance.</b> Controls rated from live records, with signed evidence packs.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/ai-usage.png" alt="AI usage across Loom and outside it"><br><sub><b>AI usage.</b> Spend and calls inside and outside Loom, in one view.</sub></td>
    <td width="50%"><img src="docs/images/my-ai.png" alt="My AI: a person's own AI use and limits"><br><sub><b>My AI.</b> What Loom records about you, shown to you.</sub></td>
  </tr>
</table>

## How it fits together

```mermaid
flowchart LR
    subgraph People
      B[Citizen developers]
      A[Admins and compliance]
      E[Everyone]
    end

    subgraph Loom["Loom on Kubernetes"]
      direction TB
      C["Console<br/>estate · usage · ledger · policies<br/>agents · compliance · Ask Loom"]
      S["Studio<br/>Langflow · LangGraph"]
      P[("Platform API<br/>record · audit · inventory")]
      G["AI gateway<br/>LiteLLM"]
      O{{"Policy<br/>OPA"}}
      H["Connector Hub<br/>tools · MCP"]
    end

    subgraph Models
      L["Local models<br/>Ollama · vLLM"]
      F["Frontier models"]
    end

    X["Business systems<br/>Entra ID · ServiceNow<br/>Workday · Salesforce"]
    Y["AI outside Loom<br/>SaaS apps · proxy logs"]

    B --> S
    A --> C
    E --> C
    S --> G
    S --> H
    G --> O
    H --> O
    G --> L
    G --> F
    H --> X
    C --> P
    G -. usage .-> P
    H -. actions .-> P
    Y -. discovery .-> P
```

Sign-in is [Keycloak](https://www.keycloak.org) (local accounts or Entra ID). Tracing goes to [Langfuse](https://langfuse.com) and OpenTelemetry. See [docs/architecture.md](docs/architecture.md) for the full picture.

## Quick start

You need Docker, [k3d](https://k3d.io), `kubectl`, `helm` and [Ollama](https://ollama.com/download) on the host, with port 80 free.

```bash
git clone https://github.com/capacityspclst/loom && cd loom
make up        # create a local cluster and install Loom
make status    # watch the pods start
make test      # sign in, build, call a model end to end
```

`make up` picks a profile for your machine. Set it yourself with `PROFILE=personal` for a laptop or `PROFILE=dgx-spark` for an NVIDIA DGX Spark. For AKS and other clusters, install the same chart with the `enterprise` profile. See [deploy/README.md](deploy/README.md).

## Documentation

| Topic | Where |
|---|---|
| Architecture, security model and deployment profiles | [docs/architecture.md](docs/architecture.md) |
| Architecture decision records | [docs/adr/](docs/adr/) |
| Feature guides | [Estate](docs/ai-estate.md) · [Usage](docs/ai-usage.md) · [Ledger](docs/ai-ledger.md) · [Policies](docs/policies.md) · [Agents](docs/agent-inventory.md) · [Savings](docs/savings.md) · [Compliance](docs/compliance.md) · [Ask Loom](docs/aiops-copilot.md) · [Legal discovery](docs/legal-discovery.md) |
| Connectors | [docs/connectors/](docs/connectors/README.md) |
| Observability | [docs/observability.md](docs/observability.md) |
| Runbooks | [docs/runbooks/](docs/runbooks/) |
| Release notes | [CHANGELOG.md](CHANGELOG.md), also on the console's **Releases** page |

## Status and roadmap

**Loom 0.4.0** turned Loom from an agent builder into the control plane for all AI use. It is a working POC on k3d and the NVIDIA DGX Spark. See the [release notes](https://github.com/capacityspclst/loom/releases/tag/v0.4.0).

| Phase | Theme |
|---|---|
| 0 | Local Kubernetes foundations: one-command install, local sign-in, local model |
| 1 | MVP: themed builder, per-agent keys, model switching, one admin console |
| 2 | Governance, integrations and Entra ID sign-in |
| 3 | Enterprise deployment on AKS (same chart, `enterprise` profile) |
| 4 | Portal: catalogs, marketplace, dashboards, embedded canvas |
| 5 | Multi-agent teams on LangGraph, frontier models, evals |

The phases are in [docs/mvp-plan.md](docs/mvp-plan.md), and each release is in the [CHANGELOG](CHANGELOG.md).

## License

To be decided. All core dependencies are MIT, Apache-2.0 or MPL-2.0.
