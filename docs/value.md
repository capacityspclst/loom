# Value: what AI bought

The **Value** page in the Posterra Admin Console answers the question the [AI ledger](ai-ledger.md) can't: what did the spend buy? It groups AI cost into **use cases**, the business purposes AI is used for. It counts the **outcomes** each use case produced, and from those shows cost per outcome, hours saved, value and return on investment. The executive report carries the same numbers in its **What AI bought** section.

## Use cases

A use case is something like *IT support deflection*, *Sales proposals* or *Contract summaries*. Each has:

- **What it covers:** rules that pick its cost out of the month's AI ledger. They match the same things ledger rules do: workspace, person, gateway key, Studio agent, a key or app outside Posterra, an AI usage source, a seat plan, or an AI vendor on cards and expenses. Patterns are exact values or wildcards (`sales-*`), not case-sensitive.
  - Every kind of ledger cost can belong to a use case: gateway calls, local GPU time, use outside Posterra, seats, and AI paid on cards.
  - A cost goes to the first use case in the list whose rules match it. **Move up** changes the order.
- **One outcome:** what a unit of work is called, such as *resolved ticket*, *drafted proposal* or *merged pull request*.
- **How outcomes are counted:**
  - **Recorded or posted counts:** people record them on the page, or another system posts them (see below). Use this for work that is finished outside Posterra, such as tickets an agent resolved in ServiceNow.
  - **Model calls:** each model call on the use case's cost is one outcome. Use this when one call is one piece of work, such as summarising a document.
- **What an outcome is worth:**
  - A dollar value, if it brings in revenue or avoids a cost.
  - The minutes of work it saves.
  - The loaded cost of an hour for the people whose time it saves (60 dollars unless you change it).

## The numbers

For a month, for each use case:

| Number | How it's worked out |
|---|---|
| AI cost | The ledger cost its rules match |
| Outcomes | Recorded and posted counts in the month, or its model calls |
| Cost each | AI cost ÷ outcomes |
| Hours saved | Outcomes × minutes saved ÷ 60 |
| Value | Outcomes × (value of one + minutes saved ÷ 60 × cost of an hour) |
| Return | (value − AI cost) ÷ AI cost. `3×` means each dollar returned three dollars on top of itself |

The page's overall return only counts use cases that have outcomes and a value. That way, a use case nobody has measured yet doesn't drag the number down or make it look better than it is. **Spend with no use case yet** lists the biggest costs that no use case covers, each with a button to start one.

The report flags use cases that cost more than they return, and use cases that are spending without any outcomes counted.

## Recording outcomes from another system

Any system that knows the outcomes can post them, for example:

- a ServiceNow flow that counts incidents an agent resolved each day;
- a Salesforce report of cases deflected;
- a nightly job over a data warehouse.

```
POST /api/value/outcomes
{"use_case_id": "support-deflection", "day": "2026-12-01", "count": 42, "note": "ServiceNow: resolved by IT helper"}
```

or several at once:

```
POST /api/value/outcomes
{"outcomes": [{"use_case_id": "support-deflection", "day": "2026-12-01", "count": 42}, {"use_case_id": "sales-proposals", "count": 7}]}
```

Some details:

- The day defaults to today (UTC).
- Each post adds to what's already recorded, so send each day's count once.
- A wrong row can be removed on the page under **Outcomes**.
- Posting needs a platform admin's token.

## API

| Call | What |
|---|---|
| `GET /api/value?month=YYYY-MM` | Use cases with their cost, outcomes, value and return; totals; the biggest unassigned costs |
| `POST /api/value/use-cases`, `PUT`/`DELETE /api/value/use-cases/{id}` | Add, change or remove a use case (removing it removes its outcomes) |
| `POST /api/value/use-cases/{id}/move` | Move it up one place |
| `GET /api/value/outcomes?use_case_id=&month=` | Recorded outcomes |
| `POST /api/value/outcomes`, `DELETE /api/value/outcomes/{id}` | Record or remove outcomes |

All of these need a platform admin. Changes are in the audit log as `value.*`.

## Not yet

- Counting outcomes straight from ServiceNow, Salesforce or Copilot Studio analytics without a flow or job in between.
- Value and return over several months, and targets per use case.
