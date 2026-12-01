# Demo: connect Posterra to enterprise systems

This demo uses the mock Entra ID, ServiceNow, Workday and Salesforce that come with the `personal` and DGX Spark profiles (`connectors.mockSaas.enabled`). It takes about 15 minutes.

## 1. An admin sees the connections

1. Open the console (`http://console.<base domain>`) and go to **Connections**.
   - Five demo connections show as **Working**: Entra ID, ServiceNow, Workday, Salesforce and a status page MCP server.
2. Open **ServiceNow (demo)**.
   - The read actions are approved, and *Open an incident* and *Update an incident* are not.
   - The connection is **read only**.
3. Under **Try an action**, run *Search knowledge articles* with `{"query": "vpn"}`. The article *Fix VPN drops on public wifi* comes back.

## 2. A builder makes a help desk agent

1. In Studio, choose **New agent**, then **IT help desk**.
2. In the first **Posterra Connector**, pick *ServiceNow (demo)*. In the second, pick *Entra ID (demo)*.
   - The node's **Actions** table lists the tools the agent gets.
3. In the **Playground**, ask *My VPN keeps dropping on hotel wifi*. The agent answers from KB0010001.
4. Ask *Who is Sam Rivera's manager?* The agent answers Jordan Patel, using Entra ID.
5. Ask it to open an incident. It can't, for two reasons: the agent is a draft, and the connection is read only.

## 3. An admin allows changes, and the published agent uses them

1. In the console, on **ServiceNow (demo)**:
   - tick *Open an incident*,
   - tick **Allow actions that make changes**,
   - optionally limit **Workspaces** to the builder's workspace,
   - choose **Save**.
2. In Studio, choose **Publish**, then ask the published agent, through its endpoint or the Playground, to open an incident for the VPN problem.
3. In the console, open **Connections**, then **Calls**. Every call shows:
   - the agent and the person behind it,
   - the action, with *change* marked on the incident,
   - the result and the time.
   Blocked attempts show as **Blocked**.
4. **Activity** shows each change to the connection, with who made it.

## 4. The same tools from an MCP client

Point an MCP client at `http://connectors.<base domain>/mcp/servicenow-demo`. Send a Posterra access token as a bearer token. The client sees only the approved actions, and its calls show on the **Calls** tab with `MCP` as the source.

## 5. Entra ID sign-in, from the console

On **Connections**, open the **Entra ID sign-in** tab. It shows the redirect URI to register. Choosing **Same as the Entra ID connection** reuses that connection's app registration. On a real tenant, saving it adds **Microsoft Entra ID** to the sign-in page, with your group mappings. The mock tenant can't do this sign-in step.

## Connecting real systems

Follow [docs/connectors](../connectors/README.md). Then set `connectors.mockSaas.enabled: false`, and delete the demo connections in the console.
