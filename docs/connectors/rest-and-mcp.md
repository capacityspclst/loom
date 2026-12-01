# Any REST API, and external MCP servers

## REST API

Use this for internal services, or for systems without their own connector yet.

- **Base URL:** for example `https://api.example.com/v1`.
- **Allowed paths:** path prefixes agents may call, for example `/tickets,/customers`. Anything else is refused, including paths that try to leave with `..` and full URLs.
- **Read (GET)** is a read action. **Change** (POST, PUT, PATCH, DELETE) is a write action, so it only runs when changes are allowed.
- **Sign-in:** OAuth client credentials, a bearer token, an API key in a header, basic auth, or none.

## External MCP server

Bring in tools from a vendor's MCP server, such as ServiceNow, Salesforce, Microsoft or Atlassian, or from one you run yourself.

1. Enter the server's Streamable HTTP URL and how to sign in.
2. Choose **Test connection**. Posterra lists the server's tools.
   - Tools the server marks read-only count as reads. Every other tool counts as a change until you mark it **read**.
   - Read tools are approved at first.
3. Test again after the server adds tools. Your read or change choices are kept.

Calls go through the Hub like any other connection. The same approval, workspace, rate limit and call log rules apply.
