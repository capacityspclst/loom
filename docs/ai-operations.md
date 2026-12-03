# AI operations: agent runs, health targets and fallbacks

The **AI operations** page (Operations in the console sidebar) shows how agents and models are running, and alerts when they stop running well. It answers: which agents are failing, how slow they are, what a run costs, and which model aliases have nothing to fail over to.

## Where the data comes from

| Source | What it gives | Set up |
| --- | --- | --- |
| **Agent traces** | One **run** per trace: how long it took, whether it failed and why, its model and tool calls, tokens and cost. | Agents (or the platform they run on) export OpenTelemetry traces to an OpenTelemetry source on the AI usage page. See [Sending OpenTelemetry to Posterra](ai-usage.md#sending-opentelemetry-to-posterra). |
| **Gateway calls** | Every model call through Posterra: latency, failures and cost, by agent, alias, key and workspace. | Nothing: it comes from the prompt record. Studio agents and apps on Posterra keys show up on their own. |

An agent that sends traces is shown and judged on its runs; others on their model calls.

### How a trace becomes a run

Posterra reads the [OpenTelemetry GenAI semantic conventions](https://opentelemetry.io/docs/specs/semconv/gen-ai/) and never keeps prompt or response content:

| What | Attributes |
| --- | --- |
| The agent | `gen_ai.agent.name` (and `gen_ai.agent.id`) on any span of the trace, else the resource's `service.name` |
| Model calls | Spans with `gen_ai.request.model` or `gen_ai.response.model`, with their tokens and cost |
| Tool calls | Spans with `gen_ai.operation.name` = `execute_tool` |
| Duration | From the earliest span start to the latest span end |
| Failed | The trace's root span or an `invoke_agent` span has an error status. A model or tool call that failed but that the agent recovered from is counted as a failed call, not a failed run. The error message is the span status message. |

Spans of one trace can arrive in several batches; Posterra merges them into the same run.

## Health targets

A health target keeps one measure under a limit over a rolling window:

- **Error rate**: the share of runs (or calls) that failed, for example under 2%;
- **p95 latency**: 95% of runs (or calls) finish within, for example, 8 seconds;
- **Cost per run**: for example under $0.05.

It can be for everything through Posterra, an agent, a model alias, a gateway key or a workspace (an exact name or a pattern such as `claims-*`). Below a minimum number of runs or calls in the window (20 by default) Posterra doesn't judge, so a quiet hour doesn't page anyone.

Every 5 minutes Posterra measures each target. When one is breached it sends an **AIHealthTarget** alert to the destinations on the Observability page (Teams, ServiceNow, PagerDuty, a webhook) and the console's alerts bell, once. When it is back within target it sends a resolved alert, which closes the PagerDuty incident or ServiceNow event. **Check targets now** measures them at once.

## Fallbacks

**Model aliases and fallbacks** lists each chat alias with its calls, error rate and p95 latency, and what it falls back to. An alias carrying traffic with no fallback is flagged: if its provider goes down, every agent on it fails. Add a fallback on the Gateway page; the gateway then retries a failed call on the next alias in the chain.

## Ask Posterra

Ask Posterra has an `agent_health` tool, so "which agents are failing today?" or "why is the claims assistant slow?" are answered from the same data.

## API

| Call | What it does |
| --- | --- |
| `GET /api/aiops?hours=24` | The page's data: totals, calls and runs per hour, agents, aliases, recent failed runs, targets |
| `GET /api/aiops/runs?agent=&status=error` | Recent agent runs |
| `POST /api/aiops/targets` | Add a target: `{scope, target, metric, threshold, window_minutes, min_volume, owner, enabled}`; `threshold` is a share for `error_rate` (0.02), milliseconds for `p95_ms`, dollars for `cost_per_run_usd` |
| `PUT` / `DELETE /api/aiops/targets/{id}` | Change or remove one |
| `POST /api/aiops/check` | Measure every target now and send alerts due |

## Not yet

- Opening a run's full trace: the page shows the trace id to look up in Langfuse or your tracing tool.
- Switching an alias to its fallback automatically when a health target is breached. Today the gateway fails over call by call.
