# AI usage: every provider and gateway in one view

The **AI usage** page in the Posterra Admin Console shows what the company spends on AI across providers and gateways, including model API keys bought outside Posterra and traffic that goes through other gateways, next to what goes through Posterra. Its headline number is the share of AI spend (or tokens) that already goes through Posterra. It's release 0.4, item 2 ("See everything"), and it follows the [AI estate](ai-estate.md): the estate finds *who* uses AI outside Posterra, this page shows *how much*.

## Sources

| Source | How Posterra gets the data | Needs |
|---|---|---|
| **OpenAI organisation** | Posterra pulls the organisation's [usage](https://platform.openai.com/docs/api-reference/usage) report (tokens and requests by day, model and API key) and its costs report (billed USD by day and line item). | An organisation admin key (`sk-admin-…`) |
| **Anthropic organisation** | Posterra pulls the Admin API usage report (tokens by day, model and API key, cache reads and writes included) and cost report (billed amounts by day). | An Admin API key (`sk-ant-admin…`) |
| **OpenTelemetry** from another gateway or app | The gateway (Kong AI Gateway, Azure API Management, Portkey, an agent framework, ...) exports traces to Posterra. Posterra reads the [GenAI semantic conventions](https://opentelemetry.io/docs/specs/semconv/gen-ai/) on each span. | An ingest URL and token that Posterra gives you |
| **Usage export (CSV)** | Upload any gateway's or cloud's usage or billing export. | A CSV with a date column |

Pull sources sync every hour (the last 3 days, so late billing lands) and on **Sync now**. Admin keys are stored encrypted, like provider keys, and are only used to read reports.

### Sending OpenTelemetry to Posterra

Adding an OpenTelemetry source shows its ingest URL and a token, once. Set them on the gateway's or app's OTLP/HTTP trace exporter:

```bash
OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=https://<console>/ingest/usage/<source>/v1/traces
OTEL_EXPORTER_OTLP_TRACES_HEADERS=Authorization=Bearer loom_ingest_...
```

Or from an OpenTelemetry Collector, add an `otlphttp` exporter with that endpoint and header to the pipeline that carries the GenAI spans. Protobuf and JSON bodies are accepted, gzipped or not, up to 10 MB per batch.

Posterra reads these span attributes and drops everything else, including prompts and completions:

| What | Attributes, first one present wins |
|---|---|
| Provider | `gen_ai.provider.name`, `gen_ai.system`, then the source's default provider |
| Model | `gen_ai.response.model`, `gen_ai.request.model` |
| Tokens | `gen_ai.usage.input_tokens` / `output_tokens` (or the older `prompt_tokens` / `completion_tokens`) |
| Cost, if the gateway reports it | `gen_ai.usage.cost`, `gen_ai.usage.cost_usd`, `llm.usage.cost` |
| Who | `enduser.id`, `user.id`, `gen_ai.user.id`, `loom.principal`, then the resource's `service.name` |

Spans without a model or token count (health checks, HTTP spans) are ignored. The ingest endpoint is the only Posterra URL that doesn't sign in through Keycloak: the per-source token, stored as a hash, is checked on every request. **New ingest token** on the source replaces it at once.

### CSV exports

Columns are matched by name, case-insensitively; comma, semicolon and tab separators all work, up to 20 MB:

- date (required): `date`, `day`, `usage_date`, `timestamp`, `start_time`, ...
- `provider` or `vendor`; `model`, `deployment` or `model_id`
- who: `user`, `key`, `key_alias`, `project`, `team`, `workspace`, `application` or `app`
- `requests`, `input_tokens` / `prompt_tokens`, `output_tokens` / `completion_tokens`
- `cost_usd`, `cost`, `spend` or `amount` (a `$` and thousands separators are fine)

Imports add to what's there. Remove the source to start over.

## Counting once

- **Posterra's own use** comes from the gateway's prompt record, the same data as legal discovery and the Keys page.
- **Provider pulls** keep tokens and cost as separate rows, because providers report them separately (cost is per line item, not per key). Nothing is added twice.
- **An organisation that also holds Posterra's gateway key** reports Posterra's traffic too. Tick *This organisation also holds the key Posterra's gateway uses*, and Posterra takes its own tokens and cost for that provider back out of the organisation's totals. The page says when it did.
- A source that's switched off stays in the database but isn't counted.

## Access and audit

Only platform admins see the page. Adding, changing, syncing, importing and removing sources are in the audit log (`usage.source.*`). Key, user and app names from other gateways are shown only to admins and never sent to the operations pipeline.

## Not yet

- Azure OpenAI, Bedrock and Vertex AI billing APIs. Until then, use their cost exports through the CSV source, or their gateways' OpenTelemetry.
- SaaS seats (ChatGPT Enterprise, Microsoft 365 Copilot), provider invoices, local GPU cost and FOCUS export: the AI ledger (release 0.4, item 3).
- Budgets and alerts on outside spend: they follow the ledger.
