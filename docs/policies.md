# Policies: Rego rules at the gateway, replayed on past calls first

The **Policies** page in the Loom Admin Console holds the rules the gateway checks before every chat call. A policy can **block** a call with a reason, **redact** personal data or secrets from it, or run in **monitor** mode and only log what it would have done. Before a policy goes live, Loom **replays** it against the calls in the legal record and shows exactly which ones it would have blocked or redacted. This is roadmap item 4 (release 0.5). This first part covers the gateway. Connector Hub actions, MCP tool calls and published agents follow.

## How a call is checked

1. The gateway's pre-call hook (`loom_policy.py`, loaded by LiteLLM) sends the caller, key, workspace, agent, model alias and messages to the Platform API.
2. Loom's built-in checks scan the text for **personal data** (email addresses, phone numbers, payment cards checked with Luhn, IBANs checked with their checksum, US Social Security numbers, IP addresses), **secrets** (cloud and API keys, GitHub, Slack and Google tokens, private keys, JWTs, password assignments) and **jailbreak** phrasing. Policies see counts per type, never the matched text. The entity names are Microsoft Presidio's.
3. The live policies run on **Open Policy Agent**, a sidecar of the Platform API that only listens on the pod's localhost. Loom pushes the policies to it and reloads them if OPA restarts.
4. Loom combines the answers: any **deny** from an enforcing policy blocks the call (HTTP 400 with the reasons). Otherwise any **redact** replaces those types in the messages with `<EMAIL_ADDRESS>`, `<AWS_ACCESS_KEY>` and so on. Monitoring policies change nothing.
5. Every block, redaction, would-block and would-redact is logged with the policy, its version, the caller and the model, but not the text. The page shows the last 7 days per policy and the latest decisions.

If the Platform API doesn't answer within `platform.policy.timeoutSeconds` (3 s), the call goes through when `platform.policy.failOpen` is true (the default), or is refused when it's false.

## Writing a policy

A policy is a Rego v1 module. Loom writes the `package` line (`loom.policies.<name>`) and `import rego.v1`; you write the rules:

```rego
# Block calls that carry a secret.
deny contains sprintf("contains a secret (%s)", [kind]) if {
	some kind, n in input.detections.secrets
	n > 0
}

# Keep personal data away from cloud models.
redact contains kind if {
	input.model_location == "cloud"
	some kind, n in input.detections.pii
	n > 0
}
```

The input:

| Field | What it is |
|---|---|
| `point` | `gateway` (more points follow) |
| `user`, `key`, `workspace`, `agent` | Who's calling, as the gateway key says |
| `model` | The model alias asked for |
| `model_location` | `cloud` if the alias or any of its fallbacks can reach a cloud provider, `local` if it only reaches local models |
| `providers` | The cloud providers it can reach (`anthropic`, `openai`, `azure`, ...) |
| `call_type`, `text` | The kind of call and the text of its messages |
| `detections` | `pii` and `secrets`: counts per type. `jailbreak`: `score` (0 to 1) and `signals` |

Templates to start from: block secrets, no personal data to cloud models, block jailbreak attempts, never send card numbers, models allowed per workspace, and a blank policy.

**Try it** runs the draft on a prompt you type, and shows what was detected and the redacted text.

## Replay, then publish

Edits are saved as a draft; the published version keeps running until you publish again.

- **Replay** runs the draft on the last 1, 7 or 30 days of calls in the legal record (the newest 20,000 at most, `LOOM_POLICY_REPLAY_MAX_RECORDS`). It shows how many calls it would block or redact, why, which people and workspaces it would affect, and up to 200 example calls by id. Calls whose content retention already purged are counted but can't be checked. The page never shows prompt text. Compliance officers can hold or export the example calls by id in Legal discovery.
- **Publish** needs a replay of that exact draft, or a deliberate "publish without a replay", which the audit log records. Publish to **monitor** first to watch real traffic, then switch to **enforce**. **Turn off** stops a policy without deleting it.

Every create, edit, replay, publish, mode change and delete is in the audit log (`policy.*`), with a hash of the policy text.

## In development

Without `LOOM_OPA_URL` (local development, tests), the Platform API runs the same Rego in-process on [rego-cpp](https://github.com/microsoft/rego-cpp), in a separate worker process. It supports almost all of Rego. One known gap: regular expressions with flags such as `(?i)`; use `lower()` instead. CI runs the policy tests on both rego-cpp and a real OPA server.

## Not yet

- Connector Hub actions, MCP tool calls and published agents as enforcement points (next).
- A Presidio analyzer as an extra detector, and partner guardrails.
- Checking model responses (output guardrails).
- Policy bundles from Git.
