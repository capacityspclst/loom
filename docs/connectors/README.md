# Connections

Admins connect Posterra to business systems once, on the console's **Connections** page. Builders then use the approved actions as tools in Studio, through the **Posterra Connector** component. Any MCP client can use them too. The **Connector Hub** runs every call: it checks the connection's rules and records who did what. See [ADR-0008](../adr/0008-connector-hub.md).

| Connector | What agents can do | Sign-in | Setup |
|---|---|---|---|
| Microsoft Entra ID | Find people, get a manager, direct reports and groups, list group members. Writes: add or remove group members. | OAuth client credentials (app registration) | [microsoft-graph.md](microsoft-graph.md) |
| ServiceNow | Search, read, open and update incidents, search knowledge, query allowed tables | OAuth client credentials or basic | [servicenow.md](servicenow.md) |
| Workday | Find workers, read a worker, time off balances, run allowed custom reports | OAuth refresh token (API client for integrations) or basic (ISU) | [workday.md](workday.md) |
| Salesforce | SOQL, search, get a record. Writes: create and update records. | OAuth client credentials (External Client App) | [salesforce.md](salesforce.md) |
| REST API | GET, or send changes to, allowed paths | OAuth, bearer, API key, basic or none | [rest-and-mcp.md](rest-and-mcp.md) |
| External MCP server | The server's tools, discovered when you test the connection | Bearer, OAuth client credentials, API key or none | [rest-and-mcp.md](rest-and-mcp.md) |

## The rules on every connection

- **Approved actions.** Read actions are on and actions that make changes are off when a connection is created.
- **Allow changes.** Write actions only run when this is on, even if they are approved.
- **Workspaces.** Published agents in these workspaces may use the connection. If no workspace is ticked, every workspace may.
- **Draft agents.** What an unpublished agent may do: nothing, read only (the default), or the same as a published agent.
- **Calls per minute.** One limit across all agents.
- **Secrets** are encrypted and never shown again. Instead of a value, you can write `${secret:name}`. The Hub then reads the key `name` from the Secret named in `connectors.existingSecret`, which External Secrets can sync from Key Vault or OpenBao.

Every call shows on the **Calls** tab with the agent, the person, the action, the outcome and the time. Data is never recorded. Changes to connections go to the **Activity** log.

## Try it without real systems

The `personal` and DGX Spark profiles run a mock of Entra ID, ServiceNow, Workday and Salesforce, plus a small MCP server (`connectors.mockSaas.enabled`). On first install they create a demo connection to each one. In Studio, start from the **IT help desk** template and pick *ServiceNow (demo)* and *Entra ID (demo)* in the two Posterra Connector nodes. Turn `connectors.mockSaas.enabled` off before connecting real systems.

## Use the connections from an MCP client

- One connection: `http://connectors.<base domain>/mcp/<connection id>`
- Every connection you may use: `http://connectors.<base domain>/mcp` (tool names are prefixed with the connection id)

Send a Posterra access token as `Authorization: Bearer <token>`. The token must belong to a builder or admin. The server is stateless Streamable HTTP and answers in JSON.
