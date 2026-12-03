# Budgets: forecasts and spend alerts

The **Budgets** page in the Posterra Admin Console sets monthly AI budgets. It forecasts each one to the end of the month and flags days of unusual spend. Posterra checks every hour and sends alerts to the alert destinations on the **Observability** page, such as Microsoft Teams, ServiceNow, PagerDuty or a webhook. The same alerts appear under the bell in the top bar. Spend comes from the [AI ledger](ai-ledger.md), so a budget covers every kind of AI cost: gateway calls, local GPUs, use outside Posterra, seats, and AI paid on cards and expenses.

## What a budget can cover

| Budget for | Counts |
|---|---|
| All AI spend | The whole ledger |
| Cost centre | Everything charged to it by the ledger's rules |
| Use case | Everything on that [use case](value.md) |
| Workspace, person, gateway key, agent, key or app outside Posterra, AI usage source, seat plan, AI vendor on cards and expenses | Ledger lines that match, by exact value or wildcard (`sales-*`) |

Budgets are separate from the spending limit on a gateway key. A key's limit stops calls through that key. A budget here doesn't stop anything: it forecasts and alerts, across every source of cost.

## The forecast

The forecast for the month is:

- seats for the whole month, because they are a fixed cost;
- plus everything else at the rate so far, which is the spend to date divided by the share of the month that has passed.

A budget is:

- **Near the limit** when spend has reached its lowest alert threshold.
- **Will run over** when the forecast is over the budget.
- **Over budget** once spend passes it.

Past months show what was actually spent.

## Alerts

Each hour Posterra sends:

- **AIBudget** when a budget's spend crosses one of its thresholds. The default thresholds are 80% and 100%. This alert is `critical` at 100% or more and `warning` below that. It is sent once for each threshold each month.
- **AIBudget** when a budget's forecast first goes over the budget in a month, unless you turn this off for that budget.
- **AIUnusualSpend** for each unusual day, once.

**Check now** runs the check straight away.

## Unusual spend

Posterra compares each day's spend with the 14 days before it. It does this separately for each workspace, each gateway key, each outside source (its billed cost) and each card vendor. A day is unusual when it is all of these:

- at least double its usual day;
- more than three standard deviations above it;
- at least the minimum change above it. The minimum is 25 dollars by default and can be changed with `PUT /api/finops/settings {"min_anomaly_usd": 100}`.

The page shows the last seven full days. Each one has a button to set a budget on what spiked.

## API

| Call | What |
|---|---|
| `GET /api/finops?month=YYYY-MM` | Month to date, forecast, budgets with spent, forecast and status, unusual days |
| `POST /api/finops/budgets`, `PUT`/`DELETE /api/finops/budgets/{id}` | `{name, scope, target, monthly_usd, thresholds: [0.8, 1], alert_on_forecast, owner}` |
| `POST /api/finops/check` | Check now and send any alerts due |
| `PUT /api/finops/settings` | `{min_anomaly_usd}` |

All of these need a platform admin. Changes are in the audit log as `finops.*`.

## Not yet

- Forecasts from the trend of recent days rather than the month's average rate.
- Budgets that roll over or change through the year.
- Alerting a budget's owner directly rather than the shared destinations.
