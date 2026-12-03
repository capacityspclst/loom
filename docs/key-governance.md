# Key governance: key hygiene, leaked keys and one identity per agent

The **Key governance** page (Governance in the console sidebar) checks every live gateway key against the **key policy** and finds keys that have leaked. Keys for people, workspaces, services and Studio agents are all covered; keys are issued, rotated and revoked on the Gateway page as before.

## What is checked

| Finding | When | Severity |
| --- | --- | --- |
| **Leaked** | The key was found in a prompt or a model's answer, or reported by a secret scanner, and hasn't been rotated since. | Critical |
| **Expired, not revoked** | Past its expiry date but still on record. | High |
| **Shared by agents** | More than one agent called with the key in the last 30 days. Each agent should have its own key, so it can be traced, limited and stopped on its own. | High |
| **A person's key in an agent** | An agent called with someone's personal key: it acts as that person, and stops working when they leave. | High |
| **Rotation overdue** | Issued, or last rotated, longer ago than the policy's maximum key age. | Medium |
| **Expires soon** | Expires within the warning period. | Medium |
| **Shared by people** | A personal key used under more than one person's name in 30 days. | Medium |
| **No expiry date** | A person, workspace or service key that never expires. Studio agents' keys rotate with the agent instead. | Low |
| **Unused** | No calls for the idle period. A key nobody uses is only a risk. | Low |

Who and which agent used a key come from the prompt record: each call carries the key's hash, the agent and the person.

## The key policy

**Key policy** on the page sets:

- **Rotate keys at least every** (90 days by default; 0 for no limit).
- **Warn before expiry** (14 days).
- **Flag keys unused for** (60 days; 0 to never flag).
- **New keys must have an expiry date**, at most a set number of days (off by default). When on, issuing a person, workspace or service key without an expiry, or with a longer one, is refused.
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

Every hour Posterra sends an **AIKeyExpiring** alert when a key enters the warning period, and another if it expires without being revoked: once each per key and expiry date.

## Compliance

The Compliance page rates a new control in each framework from this evidence:

- **EU AI Act, Article 15(5)**: cybersecurity, access to AI systems.
- **ISO/IEC 42001, A.6.2.6**: AI system operation, access and credentials.
- **NIST AI RMF, MEASURE 2.7**: security and resilience evaluated.

The control is **met** when no key has leaked or expired unrevoked, no key is shared between agents or lent to one by a person, none is overdue or without an expiry, prompts are scanned and a maximum key age is set. Open leaks or expired keys make it a **gap**; anything else short of that is **partial**, with the findings listed.

## API

| Call | What it does |
| --- | --- |
| `GET /api/key-governance` | The policy, every key with its findings, totals, and the last 50 leaks |
| `PUT /api/key-governance/policy` | Change the policy |
| `POST /api/key-governance/leaks/report` | `{key}` or `{key_sha256}`, and `where`. 404 if it isn't a live key Posterra issued |
| `POST /api/key-governance/leaks/{id}/resolve` | Mark a leak handled |
| `POST /api/key-governance/check` | Scan new prompts and send key alerts now |

## Not yet

- Rotating a key automatically when it leaks or its rotation is due. Rotation gives the owner a new key, which they have to put in place, so a person starts it.
- Receiving GitHub's secret scanning webhook directly. Today a workflow or scanner calls the report API.
