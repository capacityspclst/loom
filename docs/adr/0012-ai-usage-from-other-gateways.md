# ADR-0012: AI usage from providers' admin APIs, other gateways' OpenTelemetry and CSV exports

**Status:** Accepted · **Date:** 2026-11-30

## Context

Posterra measures what goes through its gateway. To be the place where admins see all AI consumption, it has to measure what doesn't: model API keys bought outside Posterra, and other AI gateways that teams already run. The roadmap (release 0.4, item 2) asks for federated telemetry, and the AI estate (ADR-0011) already finds who uses AI outside Posterra but not how much.

## Decision

- **Four source kinds.** Pull from the OpenAI organisation usage and costs APIs and the Anthropic Admin API usage and cost reports. Accept OTLP/HTTP trace exports with the OpenTelemetry GenAI conventions from any gateway or app. Import CSV exports for everything else.
- **Store daily aggregates only.** `usage_rows` keeps one row per source, day, provider, model, principal and kind (usage or cost). Span bodies, prompts and completions are never stored.
- **Pulls replace their window; pushes and imports add.** A pull reports whole days, so a re-sync replaces those days and never double counts. Pushed spans and imported rows are increments.
- **Cost and token rows are kept apart** for pull sources, because providers report billed cost per line item, not per key.
- **Posterra's own side comes from the prompt record**, not from LiteLLM's spend logs, so it matches legal discovery and works without the gateway's database.
- **Overlap is explicit.** A pull source can say its organisation also holds Posterra's key; Posterra then subtracts its own use for that provider. Guessing overlap from key ids would be wrong for keys created outside Posterra.
- **The ingest endpoint bypasses oauth2-proxy** (`/ingest/usage/<source>/v1/traces`, an exact skip-auth route) and checks a per-source bearer token, stored as SHA-256 and compared in constant time. Other gateways can't sign in through Keycloak.
- **Admin keys are encrypted** with the same key as provider credentials.

## Consequences

- Admins see the share of AI spend that goes through Posterra, by provider, and the biggest users outside it, which is the number that tells them where to move traffic next.
- Provider reports lag (OpenAI and Anthropic can take hours to bill), so recent days move. The hourly sync re-reads the last three days.
- OpenTelemetry coverage depends on the other gateway emitting GenAI attributes. Gateways that emit only HTTP spans need the CSV path.
- The console now exposes one unauthenticated-by-Keycloak path. It accepts only POSTs with a valid source token, is capped at 10 MB (40 MB once unzipped), and records each batch on its source.
- Azure, Bedrock and Vertex billing, SaaS seats and invoices are left to the AI ledger (item 3), which builds on these rows.
