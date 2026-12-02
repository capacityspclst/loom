# Coding tools through Posterra

Developers can point the coding agent they already use (Cline, Continue, Cursor, Claude Code or any OpenAI-compatible tool) at Posterra with a key of their own. Their coding then:

- uses only the models the organisation approved, by alias;
- counts against their own budget, and shows up in **My AI**, **AI usage** and the **AI ledger**;
- follows the gateway policies, such as blocking secrets or redacting personal data before cloud models;
- lands in the prompt record, like every other call through Posterra.

The same key also signs them in to the **Connector Hub's MCP server**, so the coding agent can use the organisation's connections (ServiceNow, Workday, Entra ID and others) with the actions their workspaces allow.

## For developers

1. Open the console's **My AI** page. In Studio, use the **My AI** link at the top right.
2. Under **Use Posterra in your coding tools**, click **Create my key**. Copy it: Posterra shows it only once.
3. Pick your tool and copy its setup. The snippets already include your key and the gateway address.

| Tool | Models | Organisation tools (MCP) |
|---|---|---|
| Cline | OpenAI Compatible provider: base URL, key, model id | `cline_mcp_settings.json`, `streamableHttp` |
| Continue | `config.yaml`, provider `openai` with `apiBase` | `mcpServers`, `streamable-http` |
| Cursor | Settings, then Models: OpenAI key and base URL override | `~/.cursor/mcp.json` |
| Claude Code | `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_MODEL` | `claude mcp add --transport http` |
| Others | `OPENAI_BASE_URL` and `OPENAI_API_KEY` | Any streamable-HTTP MCP client |

**Create a new key** replaces your old one everywhere at once. **Revoke** stops it. Keys last 90 days by default.

Good to know:

- **Cursor** sends custom-model calls from its own servers, so it works only when the gateway is reachable from the internet. Tab completion always uses Cursor's own service. On a private network, use Cline or Continue.
- **Claude Code** talks to the gateway's Anthropic-style `/v1/messages` endpoint, which translates to any alias. Coding agents need a model that is good at tool calling: pick your organisation's reasoning or frontier alias.

## For admins

- **Who can create a key:** builders (`loom-builders`) and platform admins. Builders can open the console, but they see only their own My AI page (`platform.selfServiceGroups`).
- **What the key gets** (chart values under `platform.codingTools`):

  | Value | Default | Meaning |
  |---|---|---|
  | `models` | `[agent-default, agent-fast, agent-reasoning, agent-frontier, embed-default]` | Aliases the key may use. Only aliases that exist count; if none do, every chat alias |
  | `budgetUsd` | `0` (none) | Budget in US dollars per `budgetDuration` (`30d`) |
  | `days` | `90` | How long a key lasts |

- **Seeing and stopping keys:** every coding-tools key is on **Gateway → Keys and budgets** as a user key named *coding tools*. Block it there to stop it at once, both at the gateway and on the MCP server. A developer can't replace a blocked key. Creating, replacing and revoking keys are all in the audit log (`keys.issue`, `keys.revoke`).
- **Prompt record:** coding prompts contain source code. They're kept like every other call, under the same retention and legal holds.

## What's next

This is step 1 of the plan in [vscode-extension.md](vscode-extension.md): stock tools, governed at the gateway and the Connector Hub. Policies on what the agent *does* (terminal commands, file writes) come next, through the agents' own hooks or a small Posterra companion extension.
