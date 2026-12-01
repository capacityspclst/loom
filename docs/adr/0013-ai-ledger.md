# ADR-0013: A computed AI ledger with rule-based cost centres and FOCUS export

**Status:** Accepted · **Date:** 2026-11-30

## Context

Release 0.4, item 3 asks for one bill of AI cost per team: gateway spend, usage outside Posterra, per-seat SaaS subscriptions and the cost of local GPUs, exported to finance. Posterra already records every gateway call with its cost (the prompt record) and, since ADR-0012, daily usage from outside sources. Gateways bill only what they proxied, and nobody prices a local token.

## Decision

- **Compute the ledger on read, per month.** Lines are built from the prompt record, usage rows, seat plans and GPU costs each time the page or an export asks. Nothing is copied, so a new rule or a corrected GPU cost applies to past months at once. A month is small enough to aggregate on demand (the gateway lines are grouped in SQL).
- **Cost centres and ordered rules, first match wins.** Rules match a workspace, person, gateway key, agent, outside principal, usage source or seat plan, by exact value or wildcard. This covers how companies tag AI use without a tagging scheme of their own. What nothing matches stays visible as Unallocated.
- **Local GPU cost is amortised per token.** Admins give each model server a monthly cost; Posterra divides it by the tokens the server answered that month (accrued over the elapsed part of the current month). Idle capacity is its own unallocated line rather than spread over nobody.
- **Provider cost is shared by tokens.** OpenAI and Anthropic report billed cost per line item, not per key, so a source's month of cost is split over its keys by token share, after taking out Posterra's own spend when the organisation holds Posterra's key.
- **Invoices reconcile, they don't add.** Adding invoice totals to measured usage would count it twice.
- **FOCUS 1.0 for export**, with Posterra's own `x_` columns for the cost centre. GPU lines are internal allocations: `BilledCost` 0, `EffectiveCost` the allocated cost.

## Consequences

- Finance gets one file per month with every AI cost attributed, including seats and on-prem GPUs, in a format FinOps tools already read.
- Rules are global and ordered, which is simple to reason about but needs care as they grow. The page shows the biggest unallocated costs to keep coverage high.
- Ledger numbers for a past month change if rules, GPU costs or seat plans change. Exports are the record of what was sent to finance, and each export is audited.
- Cost centres from an HR or ERP system, seat counts from vendor APIs, and budgets per cost centre are left for later.
