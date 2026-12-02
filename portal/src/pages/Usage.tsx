// AI usage: what people and apps spend on AI across every provider and
// gateway, and how much of it already goes through Posterra.
import { useState } from "react";
import { api, emptyUsageDay, type UsageKind, type UsageOverview, type UsageSource } from "../api";
import { Alert, Badge, Button, Card, Copy, Empty, Field, Modal, PageHeader, tokens, useLoad, usd, when } from "../ui";
import { AreaChart, BarList, Donut, SERIES, compact, fillDays, money } from "../charts";
import { periodLabel, usePeriod } from "../period";

const PERIODS = [7, 30, 90];

function pct(x: number | null | undefined) {
  return x == null ? "n/a" : `${Math.round(x * 100)}%`;
}

export default function Usage() {
  const [period, setDays] = usePeriod();
  // The usage API covers up to 90 days.
  const days = Math.min(period, 90);
  const [by, setBy] = useState<"cost" | "tokens">("cost");
  const data = useLoad(() => api.get<UsageOverview>(`/api/usage?days=${days}`), [days], 60000);
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<UsageSource | null>(null);
  const [token, setToken] = useState<UsageSource | null>(null);
  const [message, setMessage] = useState<{ tone: "ok" | "bad"; text: string } | null>(null);
  const [busy, setBusy] = useState("");

  const d = data.data;
  const share = d ? (by === "cost" ? d.totals.share_through_loom.by_cost : d.totals.share_through_loom.by_tokens) : null;
  const fmt = (n: number) => (by === "cost" ? usd(n) : tokens(n));

  const sync = async (s: UsageSource) => {
    setBusy(s.id);
    try {
      const r = await api.post<UsageSource>(`/api/usage/sources/${s.id}/sync`, { days: Math.max(days, 7) });
      setMessage({ tone: "ok", text: `${s.name}: ${r.last_message}` });
    } catch (e) {
      setMessage({ tone: "bad", text: `${s.name}: ${(e as Error).message}` });
    }
    setBusy("");
    data.reload();
  };

  return (
    <div className="stack">
      <PageHeader
        title="AI usage"
        lead="All AI use across providers and gateways, including keys bought outside Posterra, and how much of it already goes through Posterra."
        actions={
          <>
            <select value={days} onChange={(e) => setDays(Number(e.target.value))} style={{ width: "auto" }} aria-label="Period">
              {PERIODS.map((p) => (
                <option key={p} value={p}>
                  {periodLabel(p)}
                </option>
              ))}
            </select>
            <select value={by} onChange={(e) => setBy(e.target.value as typeof by)} style={{ width: "auto" }} aria-label="Measure">
              <option value="cost">By cost</option>
              <option value="tokens">By tokens</option>
            </select>
            <Button variant="primary" onClick={() => setAdding(true)}>
              Add a source
            </Button>
          </>
        }
      />
      <Alert>{data.error}</Alert>
      {message && <Alert tone={message.tone}>{message.text}</Alert>}

      {d && (
        <div className="grid grid-4">
          <Card className="kpi">
            <div className="kpi-label">Through Posterra</div>
            <div className="kpi-value num">{pct(share)}</div>
          </Card>
          <Card className="kpi">
            <div className="kpi-label">Posterra gateway</div>
            <div className="kpi-value num">{by === "cost" ? usd(d.totals.loom.cost_usd) : tokens(d.totals.loom.tokens)}</div>
          </Card>
          <Card className="kpi">
            <div className="kpi-label">Outside Posterra</div>
            <div className="kpi-value num">{by === "cost" ? usd(d.totals.outside.cost_usd) : tokens(d.totals.outside.tokens)}</div>
          </Card>
          <Card className="kpi">
            <div className="kpi-label">Sources</div>
            <div className="kpi-value num">{d.sources.filter((s) => s.enabled).length}</div>
          </Card>
        </div>
      )}

      {d && d.sources.length === 0 && (
        <Card>
          <Empty>
            Posterra only sees its own gateway so far. Add an OpenAI or Anthropic organisation to see every key's use, point another gateway's OpenTelemetry
            exporter at Posterra, or import a usage export.
          </Empty>
        </Card>
      )}

      {d && d.daily.length > 0 && (
        <div className="dash dash-2-1">
          <Card title={`Daily ${by === "cost" ? "spend" : "tokens"}`}>
            {d.period.days > 1 ? (
              <AreaChart
                label={`Daily ${by === "cost" ? "spend" : "tokens"}, through Posterra and outside it`}
                data={fillDays(d.daily, d.period.days, emptyUsageDay)}
                x="day"
                stacked
                format={by === "cost" ? money : compact}
                height={240}
                series={[
                  { key: by === "cost" ? "loom_cost_usd" : "loom_tokens", label: "Through Posterra" },
                  { key: by === "cost" ? "outside_cost_usd" : "outside_tokens", label: "Outside Posterra" },
                ]}
              />
            ) : (
              <Daily daily={d.daily} by={by} />
            )}
          </Card>
          <Card title="Top models">
            <div className="stack" style={{ gap: 16 }}>
              <Donut
                label={`Share of ${by === "cost" ? "spend" : "tokens"} through Posterra`}
                size={120}
                format={by === "cost" ? money : compact}
                center={pct(share)}
                centerLabel="through Posterra"
                items={[
                  { label: "Through Posterra", value: by === "cost" ? d.totals.loom.cost_usd : d.totals.loom.tokens, color: SERIES[0] },
                  { label: "Outside Posterra", value: by === "cost" ? d.totals.outside.cost_usd : d.totals.outside.tokens, color: SERIES[1] },
                ]}
              />
              <BarList
                label="Models with the most use"
                format={by === "cost" ? money : compact}
                items={[...d.top_models]
                  .sort((a, b) => (by === "cost" ? b.cost_usd - a.cost_usd : b.tokens - a.tokens))
                  .slice(0, 5)
                  .map((m) => ({ key: `${m.provider}/${m.model}`, label: m.model, sub: m.provider, value: by === "cost" ? m.cost_usd : m.tokens }))}
              />
            </div>
          </Card>
        </div>
      )}

      {d && d.overlap_providers.length > 0 && (
        <Alert tone="info">
          Posterra's own gateway traffic is taken out of {d.overlap_providers.join(", ")} organisation totals, because those organisations also hold Posterra's
          key.
        </Alert>
      )}

      {d && (
        <div className="grid grid-2">
          <Card className="flush" title="By provider">
            {d.by_provider.length === 0 ? (
              <Empty>No usage in this period.</Empty>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Provider</th>
                      <th className="num">Posterra</th>
                      <th className="num">Outside</th>
                      <th className="num">Through Posterra</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.by_provider.map((p) => {
                      const loom = by === "cost" ? p.loom_cost_usd : p.loom_tokens;
                      const out = by === "cost" ? p.outside_cost_usd : p.outside_tokens;
                      return (
                        <tr key={p.provider}>
                          <td>{p.provider}</td>
                          <td className="num">{fmt(loom)}</td>
                          <td className="num">{fmt(out)}</td>
                          <td className="num">{pct(loom + out > 0 ? loom / (loom + out) : null)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
          <Card className="flush" title="Biggest users outside Posterra">
            {d.top_principals.length === 0 ? (
              <Empty>Sources that report keys, users or apps show here.</Empty>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Key, user or app</th>
                      <th>Source</th>
                      <th className="num">Tokens</th>
                      <th className="num">Cost</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.top_principals.map((p) => (
                      <tr key={`${p.source}/${p.provider}/${p.principal}`}>
                        <td className="mono">{p.principal}</td>
                        <td className="small">
                          {p.source} · {p.provider}
                        </td>
                        <td className="num">{tokens(p.tokens)}</td>
                        <td className="num">{p.cost_usd ? usd(p.cost_usd) : <span className="muted">billed per org</span>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      )}

      {d && d.sources.length > 0 && (
        <Card className="flush" title="Sources">
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Source</th>
                  <th className="num">Tokens</th>
                  <th className="num">Cost</th>
                  <th>Last data</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {d.sources.map((s) => {
                  const t = d.by_source.find((x) => x.id === s.id);
                  return (
                    <tr key={s.id}>
                      <td>
                        <strong>{s.name}</strong> {!s.enabled && <Badge>off</Badge>}
                        <div className="muted small">
                          {s.kind_name}
                          {s.includes_loom && " · holds Posterra's key"}
                        </div>
                      </td>
                      <td className="num">{t ? tokens(t.tokens) : "0"}</td>
                      <td className="num">{t?.cost_known ? usd(t.cost_usd) : <span className="muted">not reported</span>}</td>
                      <td className="small">
                        {s.last_outcome && <Badge tone={s.last_outcome === "ok" ? "ok" : "bad"}>{s.last_outcome}</Badge>} {when(s.last_sync_at)}
                        {s.last_message && <div className="muted small">{s.last_message}</div>}
                      </td>
                      <td className="actions-cell">
                        {(s.kind === "openai" || s.kind === "anthropic") && (
                          <Button variant="ghost" disabled={busy === s.id} onClick={() => sync(s)}>
                            {busy === s.id ? "Syncing…" : "Sync now"}
                          </Button>
                        )}
                        <Button variant="ghost" onClick={() => setEditing(s)}>
                          {s.kind === "csv" ? "Import" : "Settings"}
                        </Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {adding && d && (
        <AddSource
          kinds={d.kinds}
          onClose={() => setAdding(false)}
          onDone={(s) => {
            setAdding(false);
            if (s.ingest_token) setToken(s);
            else if (s.kind === "csv") setEditing(s);
            else sync(s);
            data.reload();
          }}
        />
      )}
      {editing && (
        <EditSource
          source={editing}
          onClose={() => setEditing(null)}
          onToken={(s) => {
            setEditing(null);
            setToken(s);
          }}
          onDone={(text) => {
            setEditing(null);
            setMessage({ tone: "ok", text });
            data.reload();
          }}
        />
      )}
      {token && <TokenShown source={token} onClose={() => setToken(null)} />}
    </div>
  );
}

function Daily({ daily, by }: { daily: UsageOverview["daily"]; by: "cost" | "tokens" }) {
  const vals = daily.map((x) => (by === "cost" ? [x.loom_cost_usd, x.outside_cost_usd] : [x.loom_tokens, x.outside_tokens]));
  const max = Math.max(...vals.map(([a, b]) => a + b), 0) || 1;
  const h = 140;
  const w = 100 / daily.length;
  return (
    <div>
      <svg
        viewBox={`0 0 100 ${h}`}
        preserveAspectRatio="none"
        style={{ width: "100%", height: h, display: "block" }}
        role="img"
        aria-label="Daily usage, Posterra and outside Posterra"
      >
        {daily.map((x, i) => {
          const [loom, out] = vals[i];
          const hl = (loom / max) * (h - 4);
          const ho = (out / max) * (h - 4);
          const label = `${x.day}: Posterra ${by === "cost" ? usd(loom) : tokens(loom)}, outside ${by === "cost" ? usd(out) : tokens(out)}`;
          return (
            <g key={x.day}>
              <title>{label}</title>
              <rect x={i * w + w * 0.15} width={w * 0.7} y={h - hl} height={hl} style={{ fill: "hsl(var(--primary))" }} />
              <rect x={i * w + w * 0.15} width={w * 0.7} y={h - hl - ho} height={ho} style={{ fill: "hsl(var(--muted-foreground) / 0.45)" }} />
            </g>
          );
        })}
      </svg>
      <div className="row small muted" style={{ justifyContent: "space-between", marginTop: 6 }}>
        <span>{daily[0].day}</span>
        <span className="row" style={{ gap: 12 }}>
          <span>
            <span style={{ display: "inline-block", width: 10, height: 10, background: "hsl(var(--primary))", borderRadius: 2 }} /> Posterra
          </span>
          <span>
            <span style={{ display: "inline-block", width: 10, height: 10, background: "hsl(var(--muted-foreground) / 0.45)", borderRadius: 2 }} /> Outside
            Posterra
          </span>
        </span>
        <span>{daily[daily.length - 1].day}</span>
      </div>
    </div>
  );
}

const KIND_HINT: Record<UsageKind, string> = {
  openai: "Reads every API key's tokens and the billed cost from OpenAI's organisation usage and costs reports. Needs an organisation admin key (sk-admin-…).",
  anthropic: "Reads every API key's tokens and the billed cost from Anthropic's usage and cost reports. Needs an Admin API key (sk-ant-admin…).",
  otlp: "Another AI gateway or app (Kong, Azure APIM, Portkey, an agent framework) sends OpenTelemetry GenAI spans to Posterra. Posterra keeps the counts, never the prompts.",
  csv: "Upload a usage or billing export from any gateway or cloud: a date column, plus any of model, provider, user or app, tokens, requests and cost.",
};

function AddSource({ kinds, onClose, onDone }: { kinds: Record<UsageKind, string>; onClose: () => void; onDone: (s: UsageSource) => void }) {
  const [kind, setKind] = useState<UsageKind>("openai");
  const [name, setName] = useState("");
  const [key, setKey] = useState("");
  const [provider, setProvider] = useState("");
  const [includesLoom, setIncludesLoom] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const pulls = kind === "openai" || kind === "anthropic";
  const save = async () => {
    setBusy(true);
    setError("");
    try {
      const s = await api.post<UsageSource>("/api/usage/sources", {
        kind,
        name: name || kinds[kind],
        admin_key: pulls ? key : "",
        provider: pulls ? "" : provider,
        includes_loom: pulls && includesLoom,
      });
      onDone(s);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };
  return (
    <Modal
      title="Add a usage source"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={busy || (pulls && !key)} onClick={save}>
            {busy ? "Adding…" : pulls ? "Add and sync" : "Add"}
          </Button>
        </>
      }
    >
      <Alert>{error}</Alert>
      <Field label="Where the usage comes from" hint={KIND_HINT[kind]}>
        <select value={kind} onChange={(e) => setKind(e.target.value as UsageKind)}>
          {(Object.keys(kinds) as UsageKind[]).map((k) => (
            <option key={k} value={k}>
              {kinds[k]}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Name">
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder={kinds[kind]} />
      </Field>
      {pulls ? (
        <>
          <Field label="Admin key" hint="Stored encrypted. Read-only use: Posterra only reads the usage and cost reports.">
            <input type="password" value={key} onChange={(e) => setKey(e.target.value)} autoComplete="off" />
          </Field>
          <label className="checks small" style={{ flexWrap: "nowrap", alignItems: "center" }}>
            <input type="checkbox" checked={includesLoom} onChange={(e) => setIncludesLoom(e.target.checked)} />
            This organisation also holds the key Posterra's gateway uses (Posterra takes its own traffic back out, so nothing is counted twice)
          </label>
        </>
      ) : (
        <Field label="Provider, when the data doesn't say" hint="For example azure, openai, aws.bedrock. Leave empty if each span or row names it.">
          <input value={provider} onChange={(e) => setProvider(e.target.value)} />
        </Field>
      )}
    </Modal>
  );
}

function EditSource({
  source,
  onClose,
  onToken,
  onDone,
}: {
  source: UsageSource;
  onClose: () => void;
  onToken: (s: UsageSource) => void;
  onDone: (text: string) => void;
}) {
  const [name, setName] = useState(source.name);
  const [enabled, setEnabled] = useState(source.enabled);
  const [key, setKey] = useState("");
  const [includesLoom, setIncludesLoom] = useState(source.includes_loom);
  const [content, setContent] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const pulls = source.kind === "openai" || source.kind === "anthropic";

  const run = async (fn: () => Promise<string>) => {
    setBusy(true);
    setError("");
    try {
      onDone(await fn());
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };
  const save = () =>
    run(async () => {
      await api.patch(`/api/usage/sources/${source.id}`, { name, enabled, includes_loom: includesLoom, ...(key ? { admin_key: key } : {}) });
      if (content) {
        const r = await api.post<UsageSource>(`/api/usage/sources/${source.id}/import`, { content });
        return `${source.name}: ${r.last_message}`;
      }
      return `${name} saved.`;
    });
  const readFile = (f: File | undefined) => {
    if (!f) return;
    f.text().then(setContent, () => setError("Couldn't read that file."));
  };

  return (
    <Modal
      title={source.name}
      onClose={onClose}
      footer={
        <>
          {confirmDelete ? (
            <Button
              variant="danger"
              disabled={busy}
              onClick={() => run(async () => (await api.del(`/api/usage/sources/${source.id}`), `${source.name} and its usage were removed.`))}
            >
              Remove source and its usage
            </Button>
          ) : (
            <Button variant="ghost" onClick={() => setConfirmDelete(true)}>
              Remove…
            </Button>
          )}
          <span style={{ flex: 1 }} />
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={busy} onClick={save}>
            {busy ? "Saving…" : content ? "Save and import" : "Save"}
          </Button>
        </>
      }
    >
      <Alert>{error}</Alert>
      <p className="muted small">{source.kind_name}</p>
      <Field label="Name">
        <input value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
      <label className="checks small" style={{ flexWrap: "nowrap", alignItems: "center" }}>
        <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
        Count this source's usage
      </label>
      {pulls && (
        <>
          <Field label="New admin key" hint={source.secret_hint ? `Current key ends ${source.secret_hint}. Leave empty to keep it.` : undefined}>
            <input type="password" value={key} onChange={(e) => setKey(e.target.value)} autoComplete="off" />
          </Field>
          <label className="checks small" style={{ flexWrap: "nowrap", alignItems: "center" }}>
            <input type="checkbox" checked={includesLoom} onChange={(e) => setIncludesLoom(e.target.checked)} />
            This organisation also holds the key Posterra's gateway uses
          </label>
        </>
      )}
      {source.kind === "otlp" && (
        <>
          <Setup source={source} />
          <Button
            disabled={busy}
            onClick={async () => {
              try {
                onToken(await api.post<UsageSource>(`/api/usage/sources/${source.id}/token`));
              } catch (e) {
                setError((e as Error).message);
              }
            }}
          >
            New ingest token
          </Button>
          <p className="muted small">A new token stops the old one at once.</p>
        </>
      )}
      {source.kind === "csv" && (
        <Field label="Import a usage export" hint="CSV with a header row. Comma, semicolon or tab separated. Rows add to what's already here.">
          <input type="file" accept=".csv,.tsv,.txt,text/csv" onChange={(e) => readFile(e.target.files?.[0])} />
        </Field>
      )}
    </Modal>
  );
}

function Setup({ source, token }: { source: UsageSource; token?: string }) {
  const env = `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=${source.ingest_url}/v1/traces\nOTEL_EXPORTER_OTLP_TRACES_HEADERS=Authorization=Bearer ${token ?? "<ingest token>"}`;
  return (
    <div className="stack" style={{ gap: 6 }}>
      <div className="small">
        Point the gateway's or app's OpenTelemetry trace exporter at Posterra. Posterra reads the <code>gen_ai.*</code> attributes (provider, model, token
        counts) and the user or service name, and drops everything else.
      </div>
      <pre className="mono small" style={{ whiteSpace: "pre-wrap", wordBreak: "break-all" }}>
        {env}
      </pre>
      <div>
        <Copy text={env} label="Copy settings" />
      </div>
    </div>
  );
}

function TokenShown({ source, onClose }: { source: UsageSource; onClose: () => void }) {
  return (
    <Modal
      title={`Send usage from ${source.name}`}
      onClose={onClose}
      footer={
        <Button variant="primary" onClick={onClose}>
          Done
        </Button>
      }
    >
      <Alert tone="info">Copy the token now. Posterra only keeps a hash of it and can't show it again.</Alert>
      <Setup source={source} token={source.ingest_token} />
    </Modal>
  );
}
