# ADR-0001: Langflow as the builder, LangChain/LangGraph as the runtime

**Status:** Accepted · **Date:** 2026-11-29

## Context

We need a visual, no-code builder for agents that citizen developers can use, built on permissively licensed open source, with a path to robust multi-agent orchestration.

Options considered: Langflow, Flowise, n8n (AI nodes), Dify, building our own canvas on LangGraph.

## Decision

- Use **Langflow** (MIT) as the visual builder and the runtime for single agents and agents-as-tools.
- Use the **LangGraph** library (MIT) in our own runtime service for durable multi-agent teams (Phase 4).
- Do not adopt the commercial LangGraph Platform.

## Consequences

- Fast start: Langflow already covers the canvas, LangChain components, flow APIs and MCP.
- We take on a fork and must track upstream closely, especially security fixes.
- Two execution engines (Langflow and LangGraph) until Phase 4 proves whether team flows should move entirely to LangGraph.
- n8n is excluded as core because its Sustainable Use License is not open source.
