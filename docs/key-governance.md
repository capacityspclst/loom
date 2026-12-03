# Key governance: key hygiene, leaked keys and one identity per agent

The **Key governance** page (Governance in the console sidebar) checks every live gateway key against the **key policy** and finds keys that have leaked. Keys for people, workspaces, services and Studio agents are all covered; keys are issued, changed, rotated and revoked on the Gateway page as before.

## Keys are long-lived and changed in place

A key's owner should rarely need a new one. An admin changes a key's models, budget, limits and expiry on the Gateway page (**Edit**), and the owner keeps using the same key. The policy doesn't make keys rotate on a schedule unless you ask it to. The one time an owner gets a new secret is when their key leaks: **Rotate** keeps the key's name, models, budget and limits and replaces only the secret.

**Expired keys are frozen, not deleted.** When a key passes its expiry date the gateway refuses its calls, and the key shows as **frozen**. It stays on record with its settings. An admin can then:

- **Restart** it, by giving it a new expiry (on the Gateway page, or **Restart** on the Key governance page). The same key works again: nothing to hand out.
- **Edit** it, to change what it can use before restarting it.
- **Revoke** it, if nobody needs it.

## What is checked

| Finding | When | Severity |
| --- | --- | --- |
| **Leaked** | The key was found in a prompt or a model's answer, or reported by a secret scanner, and hasn't been rotated since. | Critical |
| **Frozen: expired** | Past its expiry date. Calls are refused until an admin restarts it with a new expiry, changes it, or revokes it. | High |
| **Shared by agents** | More than one agent called with the key in the last 30 days. Each agent should have its own key, so it can be traced, limited and stopped on its own. | High |
| **A person's key in an agent** | An agent called with someone's personal key: it acts as that person, and stops working when they leave. | High |
| **Rotation overdue** | Only when the policy sets a maximum key age (off by default): issued, or last rotated, longer ago than that. | Medium |
| **Expires soon** | Expires within the warning period. **Extend** it on the Key governance page and the owner keeps the same key. | Medium |
| **Shared by people** | A personal key used under more than one person's name in 30 days. | Medium |
| **No expiry date** | Only when the policy requires an expiry: a person, workspace or service key that never expires. Studio agents' keys rotate with the agent instead. | Low |
| **Unused** | No calls for the idle period. A key nobody uses is only a risk. | Low |

Who and which agent used a key come from the prompt record: each call carries the key's hash, the agent and the person.

## The key policy

**Key policy** on the page sets:

- **Replace keys with a new secret every** (0 by default: never. Keys are kept and changed in place).
- **Warn before expiry** (14 days).
- **Flag keys unused for** (60 days; 0 to never flag).
- **New keys must have an expiry date**, at most a set number of days (off by default). When on, issuing a person, workspace or service key without an expiry, or with a longer one, is refused, and so is extending a key beyond that.
- **Look for keys in prompts and answers** (on).
- **Block a leaked key as soon as it is found** (on).

## Leaked keys

Posterra never stores a key, only the SHA-256 hash the gateway (LiteLLM) keeps. Every hour it reads new prompt records, picks out anything shaped like a gateway key (`sk-...`), hashes it and compares it with the keys it issued. A secret scanner (GitHub secret scanning, Gitleaks, TruffleHog in CI) or a person can also report a key, with the key or its SHA-256, by **Report a leaked key** or `POST /api/key-governance/leaks/report`.

When a key Posterra issued is found:

1. It is blocked at the gateway at once, if the policy says so. Calls with it then fail.
2. An **AIKeyLeaked** alert (critical) goes to the Observability destinations (Teams, ServiceNow, PagerDuty, a webhook) and the console's alerts bell, once per leak.
3. The leak stays open until the key is rotated or revoked on the Gateway page, which closes it on the next hourly check, or someone marks it handled.

A key that isn't one Posterra issued is ignored: nothing is stored about it.

## Expiry alerts

Every hour Posterra sends an **AIKeyExpiring** alert when a key enters the warning period, and another when it expires and is frozen: once each per key and expiry date. Extending or restarting a key gives it a new expiry date, so its alerts start again from there.

## Compliance

The Compliance page rates a new control in each framework from this evidence:

- **EU AI Act, Article 15(5)**: cybersecurity, access to AI systems.
- **ISO/IEC 42001, A.6.2.6**: AI system operation, access and credentials.
- **NIST AI RMF, MEASURE 2.7**: security and resilience evaluated.

The control is **met** when no leaked key is still open, no key is shared between agents or lent to one by a person, none is overdue for rotation or without an expiry where the policy requires those, and prompts are scanned. Frozen keys are listed but don't count against it: they can't be used. Open leaks make it a **gap**; anything else short of that is **partial**, with the findings listed.

## API

| Call | What it does |
| --- | --- |
| `GET /api/key-governance` | The policy, every key with its findings, totals, and the last 50 leaks |
| `PUT /api/key-governance/policy` | Change the policy |
| `POST /api/key-governance/leaks/report` | `{key}` or `{key_sha256}`, and `where`. 404 if it isn't a live key Posterra issued |
| `POST /api/key-governance/leaks/{id}/resolve` | Mark a leak handled |
| `POST /api/key-governance/check` | Scan new prompts and send key alerts now |

## Not yet

- Rotating a key automatically when it leaks. Rotation gives the owner a new secret, which they have to put in place, so a person starts it.
- Receiving GitHub's secret scanning webhook directly. Today a workflow or scanner calls the report API.
