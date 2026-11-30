# ADR-0003: Activepieces as the integration layer

**Status:** Superseded by [ADR-0007](0007-connector-hub.md) · **Date:** 2026-11-29

## Context

Agents need governed access to business systems (email, chat, CRM, ITSM, databases). Building connectors ourselves is slow. The two main open candidates are n8n and Activepieces.

| | n8n | Activepieces |
|---|---|---|
| License | Sustainable Use License (source-available, restricts use in a product offered to others) | MIT for the community edition (enterprise features in a separate folder) |
| Connectors | 400+ | 280+, growing |
| Citizen-friendly UI | Good, more technical | Simpler, aimed at business users |
| Agent integration | AI nodes, MCP trigger node | Pieces exposed as MCP servers |
| Extending | JS/TS nodes | TypeScript pieces, published as npm packages |

## Decision (proposed)

Use **Activepieces** as the integration layer. Approved pieces and workflows are exposed to agents as MCP tools. Credentials stay in Activepieces, backed by the secrets store.

If the organization already runs n8n internally, it can be connected behind the same MCP tool interface for internal use, but the platform will not depend on it.

## Consequences

- Clean licensing for theming, extending and redistributing the platform.
- Fewer connectors than n8n today; gaps are filled with custom pieces or MCP servers.
- Agents depend on a stable MCP tool interface, so the integration engine can be swapped later.
