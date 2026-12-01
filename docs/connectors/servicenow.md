# ServiceNow

Incidents and knowledge: "my VPN keeps dropping" (search knowledge, then open an incident if asked), "what's the status of INC0010001".

## In ServiceNow

1. Create an integration user (for example `loom.integration`) with only the roles the actions need: `itil` for incidents and `knowledge` for articles. Tick **Web service access only**.
2. Pick a sign-in method:
   - **OAuth client credentials** (recommended, Washington DC release or later): in **System OAuth > Application Registry**, create an OAuth API endpoint for external clients. Turn on the client credentials grant and set the integration user as the OAuth application user. Note the client ID and secret.
   - **Basic**: the integration user's name and password.

## In Posterra

1. Enter the **Instance URL** (`https://<company>.service-now.com`) and the credentials.
2. Optional: set the **Assignment group** for incidents agents open.
3. Optional: set **Tables the generic query may read**. The *Query a table* action refuses every other table.

Incidents an agent opens record the integration user as the opener. Pass the person's email as `caller` so ServiceNow records who it's for.
