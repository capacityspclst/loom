# ADR-0011: AI estate discovery through Entra ID and log imports, with onboarding to the gateway

**Status:** Accepted · **Date:** 2026-11-30

## Context

Posterra governs the AI use that goes through its gateway. Most AI use in a company doesn't: people sign in to ChatGPT, Otter.ai or Cursor with their work account, or call model APIs with keys bought on a card. Shadow-AI tools find this use but can only block or allow it. AI gateways govern only what is routed to them. Posterra has both halves: the Entra ID connector and the gateway with keys and budgets. The roadmap (release 0.4, item 1) asks for discovery that ends in a decision, including moving the app behind Posterra.

## Decision

- **Sources without endpoint software.** Read Entra ID enterprise apps, delegated consent grants and sign-in logs through the existing `microsoft-graph` connection, and accept proxy, firewall or DNS log exports. A browser extension is out of scope for now.
- **The scan runs in the Connector Hub** (`/internal/hub/connections/{id}/ai-estate-scan`), because the Hub is the only service that reaches business systems. It is recorded as a connector call (`ai_estate_scan`) without its data. It returns only matches to the AI catalog, never the tenant's other apps or sign-ins.
- **A catalog in code** (`estate/catalog.py`) recognises apps by domain and Entra ID app name, and says whether Posterra can carry the app's traffic (`gateway`) or not (`sanction`). Enterprise apps whose names look like AI but aren't in the catalog are kept as "possible AI apps".
- **Findings are merged, not appended.** One row per app, and one per app, person and source, so a rescan of the same window doesn't double count.
- **Onboarding reuses key management.** *Move behind Posterra* calls the same code as **Issue a key**, so onboarded apps have the same budgets, scopes, rotation and audit as every other key.
- **Blocking in Entra ID is a connector write action** (`disable_enterprise_app`), so it obeys the connection's allow-changes switch and action approvals like any other write.

## Consequences

- Admins see unsanctioned AI use on day one with permissions most tenants can grant. Sign-in logs need Entra ID P1 or P2. Without them, consent grants still show who uses each app.
- Apps that never touch Entra ID (personal accounts) are found only through logs.
- The catalog needs upkeep as AI apps appear. It is plain data and covered by tests.
- People's names are kept in the Platform API database for admins. Telemetry and AIOps destinations never get them.
