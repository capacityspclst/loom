# ADR-0002: Frontend strategy (themed Langflow first, React shell later)

**Status:** Accepted · **Date:** 2026-11-29

## Context

The product must look and feel like our own themed application. Langflow's UI is React (with React Flow) and can be customized, but deep changes make the fork hard to keep up to date.

Options considered:

1. Theme Langflow only.
2. Build a custom React UI from day one on Langflow's backend API.
3. Theme Langflow now, then build a React shell around it, and replace the canvas only if needed.

## Decision

Option 3.

- **MVP:** thin themed fork (branding, hidden components, our component bundle).
- **Phase 3:** a separate React + TypeScript portal that owns navigation, catalogs, approvals and dashboards, and embeds the Langflow canvas on the same domain and SSO session.
- **Later, if needed:** our own React Flow canvas reading and writing Langflow flow JSON, keeping Langflow's backend as the engine.

## Consequences

- Shortest time to a usable MVP, without locking in Langflow's UI forever.
- The portal is the long-term investment and survives any canvas change.
- Re-evaluate at the end of Phase 3 with real user feedback.
