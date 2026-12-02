// Use Posterra in your coding tools: a builder creates their own key and
// copies the setup for Cline, Continue, Cursor or Claude Code. The key is shown
// once; the snippets fill it in until the page is left.
import { useState } from "react";
import { ApiError, api, type CodingTools as Info } from "../api";
import { Alert, Badge, Button, Card, Copy, useLoad, usd, when } from "../ui";

type Tool = "cline" | "continue" | "cursor" | "claude" | "other";
const TOOLS: [Tool, string][] = [
  ["cline", "Cline"],
  ["continue", "Continue"],
  ["cursor", "Cursor"],
  ["claude", "Claude Code"],
  ["other", "Other tools"],
];

interface Step {
  title: string;
  text?: string;
  code?: string;
}

function steps(tool: Tool, d: Info, key: string, model: string): Step[] {
  const k = key || "<your key>";
  const mcpJson = (extra: Record<string, string> = {}) =>
    JSON.stringify({ mcpServers: { posterra: { ...extra, url: d.mcp_url, headers: { Authorization: `Bearer ${k}` } } } }, null, 2);
  const fast = d.chat_models.find((m) => /fast/.test(m)) ?? model;
  switch (tool) {
    case "cline":
      return [
        {
          title: "Models",
          text: "In Cline, open Settings. Choose OpenAI Compatible as the API provider and fill in:",
          code: `Base URL: ${d.openai_base_url}\nAPI key:  ${k}\nModel ID: ${model}`,
        },
        {
          title: "Your organisation's tools (optional)",
          text: "In Cline, open MCP Servers, then Configure, and add this to cline_mcp_settings.json:",
          code: mcpJson({ type: "streamableHttp" }),
        },
      ];
    case "continue":
      return [
        {
          title: "Models and tools",
          text: "Add this to ~/.continue/config.yaml (or your Continue assistant):",
          code: [
            "name: Posterra",
            "version: 1.0.0",
            "schema: v1",
            "models:",
            `  - name: Posterra ${model}`,
            "    provider: openai",
            `    model: ${model}`,
            `    apiBase: ${d.openai_base_url}`,
            `    apiKey: ${k}`,
            "    roles: [chat, edit, apply]",
            "mcpServers:",
            "  - name: Posterra",
            "    type: streamable-http",
            `    url: ${d.mcp_url}`,
            "    requestOptions:",
            "      headers:",
            `        Authorization: Bearer ${k}`,
          ].join("\n"),
        },
      ];
    case "cursor":
      return [
        {
          title: "Models",
          text: `Open Cursor Settings, then Models. Paste the key as the OpenAI API key, turn on Override OpenAI Base URL, and add ${d.chat_models.join(", ")} as custom models.`,
          code: `Base URL: ${d.openai_base_url}\nAPI key:  ${k}`,
        },
        {
          title: "Your organisation's tools (optional)",
          text: "Add this to ~/.cursor/mcp.json:",
          code: mcpJson(),
        },
        {
          title: "Good to know",
          text: "Cursor sends these model calls from its own servers, so the gateway must be reachable from the internet. On a private network, use Cline or Continue. Tab completion still uses Cursor's own service.",
        },
      ];
    case "claude":
      return [
        {
          title: "Models",
          text: "Set these in your shell profile, or in the env section of ~/.claude/settings.json:",
          code: `export ANTHROPIC_BASE_URL=${d.gateway_url}\nexport ANTHROPIC_AUTH_TOKEN=${k}\nexport ANTHROPIC_MODEL=${model}\nexport ANTHROPIC_DEFAULT_HAIKU_MODEL=${fast}`,
        },
        {
          title: "Your organisation's tools (optional)",
          code: `claude mcp add --transport http posterra ${d.mcp_url} \\\n  --header "Authorization: Bearer ${k}"`,
        },
      ];
    default:
      return [
        {
          title: "Any OpenAI-compatible tool",
          text: "Aider, Zed, JetBrains AI Assistant, Open WebUI and the OpenAI SDKs all take a base URL and a key:",
          code: `export OPENAI_BASE_URL=${d.openai_base_url}\nexport OPENAI_API_KEY=${k}\n\ncurl $OPENAI_BASE_URL/chat/completions -H "Authorization: Bearer $OPENAI_API_KEY" \\\n  -H "Content-Type: application/json" -d '{"model": "${model}", "messages": [{"role": "user", "content": "Hi"}]}'`,
        },
        {
          title: "Your organisation's tools over MCP",
          text: "Any MCP client that speaks streamable HTTP can connect with the same key:",
          code: `URL:    ${d.mcp_url}\nHeader: Authorization: Bearer ${k}`,
        },
      ];
  }
}

export function CodingTools() {
  const info = useLoad(() => api.get<Info>("/api/my-ai/coding-tools").catch((e) => (e instanceof ApiError && e.status === 403 ? null : Promise.reject(e))));
  const [key, setKey] = useState("");
  const [tool, setTool] = useState<Tool>("cline");
  const [model, setModel] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const d = info.data;
  if (!d) return info.error ? <Alert>{info.error}</Alert> : null;
  const chosen = model || d.chat_models.find((m) => /reason|frontier/.test(m)) || d.chat_models[0] || "agent-default";

  const create = async () => {
    if (d.key && !window.confirm("Your old key stops working everywhere it's set up. Create a new one?")) return;
    setBusy(true);
    setError("");
    try {
      const r = await api.post<{ key: string }>("/api/my-ai/coding-tools/key", {});
      setKey(r.key);
      info.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const revoke = async () => {
    if (!window.confirm("Revoke your coding-tools key? Every tool using it stops working.")) return;
    setBusy(true);
    setError("");
    try {
      await api.del("/api/my-ai/coding-tools/key");
      setKey("");
      info.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card
      title="Use Posterra in your coding tools"
      actions={
        <>
          {d.key && !key && (
            <Button variant="ghost" disabled={busy} onClick={revoke}>
              Revoke
            </Button>
          )}
          <Button variant={d.key ? "secondary" : "primary"} disabled={busy} onClick={create}>
            {d.key ? "Create a new key" : "Create my key"}
          </Button>
        </>
      }
    >
      <p className="small" style={{ marginTop: 0 }}>
        Point Cline, Continue, Cursor, Claude Code or any OpenAI-compatible tool at Posterra with your own key. Your coding then uses the models your organisation approved, counts against your budget, follows its policies,
        and shows up on this page. The same key gives your coding agent your organisation's connections as MCP tools.
      </p>
      <Alert>{error}</Alert>
      {key ? (
        <div className="coding-key">
          <div className="small">
            <strong>Your key.</strong> Copy it now: Posterra shows it only once. The setup below already includes it.
          </div>
          <div className="row" style={{ gap: 8 }}>
            <code className="secret">{key}</code>
            <Copy text={key} />
          </div>
        </div>
      ) : d.key ? (
        <div className="small muted">
          Your key <code>{d.key.hint}</code> <Badge tone={d.key.status === "active" ? "ok" : "bad"}>{d.key.status}</Badge> · created {when(d.key.created_at)}
          {d.key.expires_at && ` · expires ${when(d.key.expires_at)}`} · {usd(d.key.spent_30d_usd)} in the last 30 days
          {d.key.budget_usd ? ` of a ${usd(d.key.budget_usd)} budget every ${d.key.budget_duration}` : ""}. Lost it? Create a new key.
        </div>
      ) : (
        <div className="small muted">Create your key, then follow the steps for your tool.</div>
      )}

      <div className="coding-head">
        <div className="tabs" role="tablist" aria-label="Coding tool">
          {TOOLS.map(([id, label]) => (
            <button key={id} role="tab" aria-selected={tool === id} className={`tab ${tool === id ? "active" : ""}`} onClick={() => setTool(id)}>
              {label}
            </button>
          ))}
        </div>
        {d.chat_models.length > 1 && (
          <label className="small muted row" style={{ gap: 6 }}>
            Model
            <select value={chosen} onChange={(e) => setModel(e.target.value)} style={{ width: "auto" }}>
              {d.chat_models.map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          </label>
        )}
      </div>
      <ol className="steps">
        {steps(tool, d, key, chosen).map((s) => (
          <li key={s.title}>
            <strong>{s.title}</strong>
            {s.text && <div className="small">{s.text}</div>}
            {s.code && (
              <>
                <pre className="result">{s.code}</pre>
                <Copy text={s.code} />
              </>
            )}
          </li>
        ))}
      </ol>
    </Card>
  );
}
