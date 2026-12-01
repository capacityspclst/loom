# ADR-0018: An AIOps copilot with read-only tools, and a My AI page for everyone

**Status:** Accepted · **Date:** 2026-11-30

## Context

Roadmap item 8 asks for:

- a Posterra agent that answers ops questions over Posterra's own telemetry ("why did spend spike on Tuesday?") and opens a ServiceNow incident with the trace attached;
- a page where each person sees their own usage, budget and the policies that apply to them.

## Decision

- **Tool calling over Posterra's database, not free-form SQL or log search.** Nine fixed, read-only tools cover spend, change explanation, failures, alerts, admin changes, policies, agent risk and budgets. Each returns small JSON. Fixed tools keep answers grounded, keep prompt text out by construction, and make the evidence easy to show. `explain_spend_change` does the analysis itself (one day against a baseline, by every dimension, plus the admin changes around then), so a small local model can answer well.
- **Runs in the Platform API, on Posterra's own gateway.** The copilot is a bounded loop (six rounds) in the API, not a Studio flow. It needs direct database access, which flows don't have. It uses an alias admins choose, and they can choose a local one to keep operational data on site. Its calls are tagged and recorded like any other.
- **Propose, then a person opens.** The model can only draft an incident. An admin edits and opens it, through the Connector Hub's normal checks and audit. Posterra adds the trace ids.
- **My AI is the same metadata admins already see, about yourself.** It covers your calls, keys, the live policies and their decisions on your calls, estate apps tied to your sign-in, and the retention rule. It never shows prompt text, even your own, so it can't become a way around legal discovery's access rules.

## Consequences

- Answers depend on the chosen model's tool-calling ability. The answer always lists the tools called and their results, so a wrong summary can be checked.
- The tool results sent to the model include usernames and spend. The page says so and suggests a local alias.
- Matching your calls by username and email misses calls made with keys that carry no user. Those show under the key on admins' pages.
