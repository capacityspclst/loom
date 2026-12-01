# ADR-0015: One agent inventory computed from Posterra's records, with leaver freeze

**Status:** Accepted · **Date:** 2026-11-30

## Context

Roadmap item 5 asks for every agent in one list:

- Studio agents, outside apps holding Posterra keys, MCP clients, and agents built in Azure AI Foundry or Copilot Studio.
- Each with a risk score and a kill switch.
- Owners who re-attest each quarter.
- When Workday or Entra ID shows an owner has left, the agent is flagged and its keys are frozen.

Posterra already records:

- Studio agents and keys.
- Every model call (the prompt record).
- Every Connector Hub action (the call log).
- Policy decisions.

## Decision

- **Discover, don't register.** The inventory is built from what Posterra already has, refreshed on read. It stores only what Posterra can't work out: owner, attestation, kill and freeze state, and the keys it blocked. A Studio agent, app or MCP client appears without anyone filling in a form.
- **An MCP client is a person, not a program.** The Hub knows the signed-in user, not which client they run. So the entry is "MCP clients of sam", and its kill switch stops that person's MCP use.
- **An app is a key lineage.** Rotations keep one entry, and killing it blocks every live key in the lineage.
- **Imports for platforms outside Posterra.** Foundry and Copilot Studio agents come in from their exports, with fields normalised from the usual column names. Live sync from their APIs is left for later.
- **An explainable, additive risk score.** Fixed points per signal: writes, sensitive data, cloud models, spend, failures, policy hits, owner state, attestation. Each reason is shown. Admins can see why an agent is high risk, and the weights are easy to change in one place.
- **The kill switch acts where Posterra controls the call.** It blocks LiteLLM keys and makes the Connector Hub refuse the caller (`hub.switched_off`, checked before the connection's own rules). Imported agents only get the decision recorded, and the page says so.
- **Leavers freeze, an admin unfreezes by reassigning.** HR lookups run in the Connector Hub through the existing Workday and Entra ID connections, so no new credentials are needed. "Left" from any source wins. Reassigning the owner is the only way out of a freeze, because a leaver's agent needs a new accountable person rather than a button press.

## Consequences

- The inventory is only as complete as Posterra's view:
  - Agents that never touch Posterra appear only if imported.
  - An MCP client used without Posterra's connections is invisible (the AI estate page covers those apps).
- Scores are recomputed on every page load from the last 30 days. They change as behaviour changes, and the stored score is only a cache for sorting.
- Freezing blocks keys in LiteLLM. If an admin unblocks a key by hand on the Keys page, the inventory still shows the agent as frozen, and the Hub still refuses its actions until it is reassigned.
- Owner lookups are by email. Owners known only by a username need the email domain setting, or an email set by hand.
