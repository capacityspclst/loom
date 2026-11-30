import { useState } from "react";
import { type AgentKey, type AliasEntry, api, type ModelServer, type SpendRow } from "../api";
import { Alert, Badge, Button, Card, Empty, Field, Meter, Modal, PageHeader, statusTone, tokens, useLoad, when } from "../ui";

interface GatewayData {
  gateway: { reachable: boolean; error: string };
  aliases: AliasEntry[];
}

interface TestResult {
  ok: boolean;
  latency_ms: number;
  answer: string;
  served_by: string;
  error: string;
}

export default function Gateway() {
  const [tab, setTab] = useState<"aliases" | "keys" | "calls">("aliases");
  return (
    <>
      <PageHeader
        title="Gateway"
        lead="Agents only ask for an alias like agent-default. Here you decide which model answers, what happens when it fails, and how much each agent may use."
      />
      <div className="tabs" role="tablist">
        {(
          [
            ["aliases", "Aliases and fallbacks"],
            ["keys", "Agent keys and budgets"],
            ["calls", "Recent calls"],
          ] as const
        ).map(([id, label]) => (
          <button key={id} role="tab" aria-selected={tab === id} className={`tab ${tab === id ? "active" : ""}`} onClick={() => setTab(id)}>
            {label}
          </button>
        ))}
      </div>
      {tab === "aliases" && <Aliases />}
      {tab === "keys" && <Keys />}
      {tab === "calls" && <Calls />}
    </>
  );
}

function Aliases() {
  const { data, error, reload } = useLoad(() => api.get<GatewayData>("/api/gateway"));
  const models = useLoad(() => api.get<{ servers: ModelServer[] }>("/api/models"));
  const [editing, setEditing] = useState<AliasEntry | "new" | null>(null);
  const [tests, setTests] = useState<Record<string, TestResult | "running">>({});
  const [message, setMessage] = useState("");

  const test = async (name: string) => {
    setTests((t) => ({ ...t, [name]: "running" }));
    try {
      const r = await api.post<TestResult>(`/api/gateway/aliases/${name}/test`);
      setTests((t) => ({ ...t, [name]: r }));
    } catch (e) {
      setTests((t) => ({ ...t, [name]: { ok: false, latency_ms: 0, answer: "", served_by: "", error: (e as Error).message } }));
    }
  };

  return (
    <>
      <Alert>{error}</Alert>
      {data && !data.gateway.reachable && <Alert>We couldn't reach the gateway. Your settings are saved and will be applied when it is back. {data.gateway.error}</Alert>}
      <Alert tone="ok">{message}</Alert>
      <Card
        className="flush"
        title="Aliases"
        actions={
          <Button variant="primary" onClick={() => setEditing("new")}>
            New alias
          </Button>
        }
      >
        {data && data.aliases.length === 0 && <Empty>No aliases yet. Create agent-default so builders have a model to pick.</Empty>}
        {data && data.aliases.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Alias</th>
                  <th>Answered by</th>
                  <th>If it fails, try</th>
                  <th>Check</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.aliases.map((a) => {
                  const t = tests[a.name];
                  return (
                    <tr key={a.name}>
                      <td>
                        <span className="chip chip-alias">{a.name}</span>
                        <div className="muted small">
                          {a.type === "embedding" ? "Embedding" : "Chat"}
                          {a.description && ` · ${a.description}`}
                        </div>
                      </td>
                      <td>
                        <div className="stack" style={{ gap: 4 }}>
                          {a.models.length === 0 && <Badge tone="bad">No model</Badge>}
                          {a.models.map((m) => (
                            <span key={m.id} className="row">
                              <span className="chip chip-model">{m.name}</span>
                              <span className="muted small">{m.server}</span>
                              {m.status !== "ready" && <Badge tone={statusTone(m.status)}>{m.status}</Badge>}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td>
                        {a.fallbacks.length ? (
                          <span className="pipeline">
                            {a.fallbacks.map((f, i) => (
                              <span key={f} className="row">
                                {i > 0 && <span className="arrow">→</span>}
                                <span className="chip chip-alias">{f}</span>
                              </span>
                            ))}
                          </span>
                        ) : (
                          <span className="muted">Nothing</span>
                        )}
                      </td>
                      <td style={{ maxWidth: 320 }}>
                        {t === "running" && <span className="muted">Asking the model…</span>}
                        {t && t !== "running" && (
                          <div className="small">
                            <Badge tone={t.ok ? "ok" : "bad"}>{t.ok ? `${t.latency_ms} ms` : "Failed"}</Badge>{" "}
                            {t.ok ? (
                              <>
                                <span className="muted">via {t.served_by}</span>
                                <div>{t.answer}</div>
                              </>
                            ) : (
                              <div>We couldn't reach the model. {t.error}</div>
                            )}
                          </div>
                        )}
                      </td>
                      <td className="actions-cell">
                        <Button variant="ghost" onClick={() => test(a.name)} disabled={t === "running"}>
                          Test
                        </Button>
                        <Button variant="ghost" onClick={() => setEditing(a)}>
                          Edit
                        </Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      {editing && data && models.data && (
        <EditAlias
          alias={editing === "new" ? null : editing}
          aliases={data.aliases}
          servers={models.data.servers}
          onClose={() => setEditing(null)}
          onDone={(text) => {
            setEditing(null);
            setMessage(text);
            reload();
          }}
        />
      )}
    </>
  );
}

function EditAlias({
  alias,
  aliases,
  servers,
  onClose,
  onDone,
}: {
  alias: AliasEntry | null;
  aliases: AliasEntry[];
  servers: ModelServer[];
  onClose: () => void;
  onDone: (text: string) => void;
}) {
  const [name, setName] = useState(alias?.name ?? "");
  const [type, setType] = useState<"chat" | "embedding">(alias?.type ?? "chat");
  const [description, setDescription] = useState(alias?.description ?? "");
  const [modelIds, setModelIds] = useState<string[]>(alias?.models.map((m) => m.id) ?? []);
  const [fallbacks, setFallbacks] = useState<string[]>(alias?.fallbacks ?? []);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const candidates = servers.flatMap((s) => s.models.filter((m) => m.type === type).map((m) => ({ ...m, server: s.name })));
  const otherAliases = aliases.filter((a) => a.name !== name && a.type === type).map((a) => a.name);

  const save = async () => {
    setSaving(true);
    setError("");
    try {
      await api.put(`/api/gateway/aliases/${name}`, { type, description, model_ids: modelIds, fallbacks });
      onDone(`${name} updated. Agents using it switch over on their next request, with no change on their side.`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const remove = async () => {
    try {
      await api.del(`/api/gateway/aliases/${name}`);
      onDone(`${name} deleted.`);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <Modal
      title={alias ? `Edit ${alias.name}` : "New alias"}
      onClose={onClose}
      footer={
        <>
          {alias && (
            <span style={{ marginRight: "auto" }}>
              {confirmDelete ? (
                <Button variant="danger" onClick={remove}>
                  Yes, delete {alias.name}
                </Button>
              ) : (
                <Button variant="ghost" onClick={() => setConfirmDelete(true)}>
                  Delete alias
                </Button>
              )}
            </span>
          )}
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" onClick={save} disabled={!name || saving}>
            Save and apply
          </Button>
        </>
      }
    >
      <Alert>{error}</Alert>
      <div className="form-grid">
        <Field label="Alias" hint="What agents ask for. Lowercase, numbers and dashes.">
          <input value={name} onChange={(e) => setName(e.target.value)} disabled={!!alias} placeholder="agent-default" autoFocus={!alias} />
        </Field>
        <Field label="Kind">
          <select value={type} onChange={(e) => { setType(e.target.value as "chat" | "embedding"); setModelIds([]); setFallbacks([]); }} disabled={!!alias}>
            <option value="chat">Chat</option>
            <option value="embedding">Embedding</option>
          </select>
        </Field>
        <div className="full">
          <Field label="Description (optional)">
            <input value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Good default for most agents" />
          </Field>
        </div>
        <div className="full">
          <Field label="Answered by" hint="Pick one model, or several to share the load between them.">
            <div className="stack" style={{ gap: 6 }}>
              {candidates.length === 0 && <span className="muted">No {type} models yet. Add one on the Models page.</span>}
              {candidates.map((m) => (
                <label key={m.id} className="row">
                  <input
                    type="checkbox"
                    checked={modelIds.includes(m.id)}
                    onChange={(e) => setModelIds(e.target.checked ? [...modelIds, m.id] : modelIds.filter((x) => x !== m.id))}
                  />
                  <span className="chip chip-model">{m.served_name}</span>
                  <span className="muted small">{m.server}</span>
                  {m.status !== "ready" && <Badge tone={statusTone(m.status)}>{m.status}</Badge>}
                </label>
              ))}
            </div>
          </Field>
        </div>
        <div className="full">
          <Field label="If it fails, try these aliases in order">
            <div className="stack" style={{ gap: 6 }}>
              {fallbacks.map((f, i) => (
                <div key={f} className="row">
                  <span className="muted num">{i + 1}.</span>
                  <span className="chip chip-alias">{f}</span>
                  <Button variant="ghost" onClick={() => setFallbacks(fallbacks.filter((x) => x !== f))}>
                    Remove
                  </Button>
                </div>
              ))}
              {otherAliases.filter((a) => !fallbacks.includes(a)).length > 0 && (
                <select value="" onChange={(e) => e.target.value && setFallbacks([...fallbacks, e.target.value])}>
                  <option value="">Add a fallback…</option>
                  {otherAliases
                    .filter((a) => !fallbacks.includes(a))
                    .map((a) => (
                      <option key={a} value={a}>
                        {a}
                      </option>
                    ))}
                </select>
              )}
            </div>
          </Field>
        </div>
      </div>
    </Modal>
  );
}

function Keys() {
  const { data, error, reload } = useLoad(() => api.get<AgentKey[]>("/api/gateway/keys"), [], 20000);
  const [editing, setEditing] = useState<AgentKey | null>(null);
  const [message, setMessage] = useState("");
  return (
    <>
      <Alert>{error}</Alert>
      <Alert tone="ok">{message}</Alert>
      <Card className="flush" title="Published agents">
        {data && data.length === 0 && <Empty>No agents published yet. When a builder publishes an agent, it gets its own key here automatically.</Empty>}
        {data && data.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Agent</th>
                  <th>Owner</th>
                  <th>Key</th>
                  <th>Usage</th>
                  <th>Limits</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.map((k) => (
                  <tr key={k.flow_id}>
                    <td>
                      <strong>{k.agent}</strong>
                      <div className="muted small">
                        {k.workspace} · published {when(k.published_at)}
                      </div>
                    </td>
                    <td>{k.owner}</td>
                    <td>
                      <span className="mono small">{k.key_alias}</span>
                      <div>
                        {k.status !== "published" ? <Badge tone="muted">{k.status}</Badge> : k.blocked ? <Badge tone="bad">Blocked</Badge> : <Badge tone="ok">Active</Badge>}
                      </div>
                    </td>
                    <td>
                      {k.token_budget ? (
                        <Meter value={k.tokens_used} max={k.token_budget} label={`${tokens(k.tokens_used)} of ${tokens(k.token_budget)} tokens`} />
                      ) : (
                        <span className="num">{tokens(k.tokens_used)} tokens</span>
                      )}
                      {k.token_budget > 0 && <div className="muted small">per {k.budget_duration}</div>}
                    </td>
                    <td className="small">
                      {k.rpm_limit ? `${k.rpm_limit} requests/min` : "No request limit"}
                      <br />
                      {k.tpm_limit ? `${tokens(k.tpm_limit)} tokens/min` : "No token rate limit"}
                    </td>
                    <td className="actions-cell">
                      {k.status === "published" && (
                        <Button variant="ghost" onClick={() => setEditing(k)}>
                          Limits
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      {editing && (
        <EditKey
          k={editing}
          onClose={() => setEditing(null)}
          onDone={(t) => {
            setEditing(null);
            setMessage(t);
            reload();
          }}
        />
      )}
    </>
  );
}

function EditKey({ k, onClose, onDone }: { k: AgentKey; onClose: () => void; onDone: (t: string) => void }) {
  const [budget, setBudget] = useState(String(k.token_budget || ""));
  const [duration, setDuration] = useState(k.budget_duration || "30d");
  const [rpm, setRpm] = useState(String(k.rpm_limit || ""));
  const [tpm, setTpm] = useState(String(k.tpm_limit || ""));
  const [blocked, setBlocked] = useState(k.blocked);
  const [error, setError] = useState("");
  const save = async () => {
    try {
      await api.patch(`/api/gateway/keys/${k.flow_id}`, {
        token_budget: Number(budget || 0),
        budget_duration: duration,
        rpm_limit: Number(rpm || 0),
        tpm_limit: Number(tpm || 0),
        blocked,
      });
      onDone(`Limits for ${k.agent} updated.`);
    } catch (e) {
      setError((e as Error).message);
    }
  };
  return (
    <Modal
      title={`Limits for ${k.agent}`}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" onClick={save}>
            Save
          </Button>
        </>
      }
    >
      <Alert>{error}</Alert>
      <div className="form-grid">
        <Field label="Token budget" hint="Leave empty for no budget.">
          <input type="number" min="0" step="10000" value={budget} onChange={(e) => setBudget(e.target.value)} placeholder="1000000" />
        </Field>
        <Field label="Budget period">
          <select value={duration} onChange={(e) => setDuration(e.target.value)}>
            <option value="1d">Daily</option>
            <option value="7d">Weekly</option>
            <option value="30d">Monthly</option>
          </select>
        </Field>
        <Field label="Requests per minute">
          <input type="number" min="0" value={rpm} onChange={(e) => setRpm(e.target.value)} placeholder="No limit" />
        </Field>
        <Field label="Tokens per minute">
          <input type="number" min="0" step="1000" value={tpm} onChange={(e) => setTpm(e.target.value)} placeholder="No limit" />
        </Field>
        <label className="row full">
          <input type="checkbox" checked={blocked} onChange={(e) => setBlocked(e.target.checked)} />
          Block this agent's key (its requests are refused until you unblock it)
        </label>
      </div>
    </Modal>
  );
}

function Calls() {
  const { data, error, reload } = useLoad(() => api.get<SpendRow[]>("/api/gateway/spend"), [], 15000);
  return (
    <>
      <Alert>{error}</Alert>
      <Card className="flush" title="Recent calls through the gateway" actions={<Button onClick={reload}>Refresh</Button>}>
        {data && data.length === 0 && <Empty>No calls yet. They show up here within a minute of being made.</Empty>}
        {data && data.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>When</th>
                  <th>Agent key</th>
                  <th>Alias</th>
                  <th>Answered by</th>
                  <th>Tokens</th>
                  <th>Result</th>
                </tr>
              </thead>
              <tbody>
                {data.map((r, i) => (
                  <tr key={i}>
                    <td className="small">{when(r.at)}</td>
                    <td className="mono small">{r.key_alias || "admin / builder"}</td>
                    <td>
                      <span className="chip chip-alias">{r.alias}</span>
                    </td>
                    <td className="mono small">{r.model}</td>
                    <td className="num">{r.tokens}</td>
                    <td>
                      <Badge tone={r.status === "success" ? "ok" : "bad"}>{r.status === "success" ? "OK" : "Failed"}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}
