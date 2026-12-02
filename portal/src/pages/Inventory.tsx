// Agent inventory: every agent in one list (Studio agents, apps holding Posterra
// keys, MCP clients, imported Foundry and Copilot Studio agents), with a risk
// score, an owner who re-attests each quarter, a kill switch, and leaver
// detection from Workday or Entra ID.
import { useMemo, useState } from "react";
import { api, type InventoryAgent, type InventoryKind, type InventoryOverview, type InventorySettings, type LeaverCheck, type OwnerStatus } from "../api";
import { Alert, Badge, Button, Card, Empty, Field, Modal, PageHeader, useLoad, usd, when } from "../ui";
import { BarList, Donut, OTHER, SERIES, STATUS, money } from "../charts";

const KIND_LABEL: Record<InventoryKind, string> = {
  studio: "Studio agent",
  app: "App with a Posterra key",
  mcp: "MCP client",
  foundry: "Azure AI Foundry",
  "copilot-studio": "Copilot Studio",
  other: "Imported",
};
const KIND_COUNT: Record<InventoryKind, string> = {
  studio: "Studio",
  app: "apps with keys",
  mcp: "MCP",
  foundry: "Foundry",
  "copilot-studio": "Copilot Studio",
  other: "imported",
};
const RISK_TONE = { high: "bad", medium: "warn", low: "muted" } as const;
const OWNER_LABEL: Record<OwnerStatus, string> = { active: "", left: "Left", not_found: "Not in HR", unknown: "" };

function StateBadge({ a }: { a: InventoryAgent }) {
  if (a.killed) return <Badge tone="bad">Switched off</Badge>;
  if (a.frozen) return <Badge tone="bad">Frozen</Badge>;
  if (a.status === "retired") return <Badge tone="muted">Retired</Badge>;
  return <Badge tone="ok">Active</Badge>;
}

function Owner({ a }: { a: InventoryAgent }) {
  if (!a.owner) return <Badge tone="warn">No owner</Badge>;
  return (
    <>
      {a.owner} {OWNER_LABEL[a.owner_status] && <Badge tone={a.owner_status === "left" ? "bad" : "warn"}>{OWNER_LABEL[a.owner_status]}</Badge>}
    </>
  );
}

export default function Inventory() {
  const data = useLoad(() => api.get<InventoryOverview>("/api/inventory"), [], 60000);
  const [kind, setKind] = useState<InventoryKind | "">("");
  const [risk, setRisk] = useState("");
  const [q, setQ] = useState("");
  const [showRetired, setShowRetired] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [importing, setImporting] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [message, setMessage] = useState<{ tone: "ok" | "bad"; text: string } | null>(null);
  const [checking, setChecking] = useState(false);
  const d = data.data;

  const rows = useMemo(() => {
    const term = q.trim().toLowerCase();
    return (d?.agents ?? []).filter(
      (a) =>
        (showRetired || a.status === "active") &&
        (!kind || a.kind === kind) &&
        (!risk || a.risk_level === risk || (risk === "attention" && (a.attestation_overdue || a.owner_status === "left" || !a.owner))) &&
        (!term || [a.name, a.owner, a.workspace, a.description].some((x) => x.toLowerCase().includes(term))),
    );
  }, [d, kind, risk, q, showRetired]);

  const checkLeavers = async () => {
    setChecking(true);
    setMessage(null);
    try {
      const r = await api.post<LeaverCheck>("/api/inventory/check-leavers");
      const errs = r.errors.length ? ` ${r.errors.join("; ")}` : "";
      setMessage({
        tone: r.errors.length && !r.checked ? "bad" : "ok",
        text: `Checked ${r.checked} owner${r.checked === 1 ? "" : "s"} in ${r.sources.join(" and ") || "no source"}: ${r.left} left, ${r.frozen} agent${r.frozen === 1 ? "" : "s"} frozen.${errs}`,
      });
    } catch (e) {
      setMessage({ tone: "bad", text: (e as Error).message });
    }
    setChecking(false);
    data.reload();
  };

  const current = d?.agents.find((a) => a.id === open);

  return (
    <div className="stack">
      <PageHeader
        title="Agents"
        lead="Every agent that acts for the company, wherever it was built: Studio agents, apps holding Posterra keys, MCP clients and agents imported from Azure AI Foundry or Copilot Studio. Each has a risk score, an owner who confirms it every quarter, and a switch to turn it off."
        actions={
          <>
            <Button onClick={() => setSettingsOpen(true)}>Owner checks</Button>
            <Button onClick={() => setImporting(true)}>Import agents</Button>
          </>
        }
      />
      <Alert>{data.error}</Alert>
      {message && <Alert tone={message.tone}>{message.text}</Alert>}

      {d && (
        <div className="grid grid-4">
          <Card className="kpi">
            <div className="kpi-label">Agents</div>
            <div className="kpi-value num">{d.summary.total}</div>
            <div className="muted small">
              {(Object.entries(d.summary.by_kind) as [InventoryKind, number][]).map(([k, n]) => `${n} ${KIND_COUNT[k]}`).join(", ") || "None yet"}
            </div>
          </Card>
          <Card className="kpi">
            <div className="kpi-label">High risk</div>
            <div className="kpi-value num">{d.summary.high_risk}</div>
          </Card>
          <Card className="kpi">
            <div className="kpi-label">Owner left or missing</div>
            <div className="kpi-value num">{d.summary.owner_left + d.summary.no_owner}</div>
            <div className="muted small">
              {d.settings.hr_connections.length ? (
                <Button variant="ghost" onClick={checkLeavers} disabled={checking}>
                  {checking ? "Checking…" : "Check owners now"}
                </Button>
              ) : (
                "Choose an HR source under Owner checks"
              )}
            </div>
          </Card>
          <Card className="kpi">
            <div className="kpi-label">Attestation overdue</div>
            <div className="kpi-value num">{d.summary.attestation_overdue}</div>
            <div className="muted small">Owners confirm every {d.settings.attest_days} days</div>
          </Card>
        </div>
      )}

      {d && d.agents.length > 0 && (
        <div className="dash dash-3">
          <Card title="Risk">
            <Donut
              label="Agents by risk level"
              size={116}
              format={(n) => String(n)}
              centerLabel="agents"
              items={[
                { label: "High", value: d.agents.filter((a) => a.risk_level === "high" && a.state !== "retired").length, color: STATUS.bad },
                { label: "Medium", value: d.agents.filter((a) => a.risk_level === "medium" && a.state !== "retired").length, color: STATUS.warn },
                { label: "Low", value: d.agents.filter((a) => a.risk_level === "low" && a.state !== "retired").length, color: STATUS.ok },
              ]}
            />
          </Card>
          <Card title="Riskiest agents">
            <BarList
              label="Agents with the highest risk score"
              format={(n) => String(n)}
              max={100}
              onSelect={(id) => setOpen(id)}
              items={[...d.agents]
                .filter((a) => a.state !== "retired")
                .sort((a, b) => b.risk_score - a.risk_score)
                .slice(0, 5)
                .map((a) => ({
                  key: a.id,
                  label: a.name,
                  sub: a.owner,
                  value: a.risk_score,
                  color: a.risk_level === "high" ? STATUS.bad : a.risk_level === "medium" ? STATUS.warn : STATUS.ok,
                }))}
            />
          </Card>
          <Card title="Spend, last 30 days">
            <BarList
              label="Agents that spent the most in 30 days"
              format={money}
              onSelect={(id) => setOpen(id)}
              items={[...d.agents]
                .filter((a) => a.signals.spend_usd > 0)
                .sort((a, b) => b.signals.spend_usd - a.signals.spend_usd)
                .slice(0, 5)
                .map((a, i) => ({ key: a.id, label: a.name, sub: KIND_LABEL[a.kind], value: a.signals.spend_usd, color: i < 5 ? SERIES[0] : OTHER }))}
            />
          </Card>
        </div>
      )}

      {d && (
        <Card
          className="flush"
          title="Inventory"
          actions={
            <span className="row" style={{ gap: 6, flexWrap: "wrap" }}>
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search" aria-label="Search agents" style={{ width: 160 }} />
              <select value={kind} onChange={(e) => setKind(e.target.value as InventoryKind | "")} aria-label="Kind" style={{ width: "auto" }}>
                <option value="">All kinds</option>
                {(Object.keys(KIND_LABEL) as InventoryKind[]).map((k) => (
                  <option key={k} value={k}>
                    {KIND_LABEL[k]}
                  </option>
                ))}
              </select>
              <select value={risk} onChange={(e) => setRisk(e.target.value)} aria-label="Risk" style={{ width: "auto" }}>
                <option value="">Any risk</option>
                <option value="high">High risk</option>
                <option value="medium">Medium risk</option>
                <option value="low">Low risk</option>
                <option value="attention">Needs an owner's attention</option>
              </select>
              <label className="small row" style={{ gap: 4 }}>
                <input type="checkbox" checked={showRetired} onChange={(e) => setShowRetired(e.target.checked)} /> Retired
              </label>
            </span>
          }
        >
          {rows.length === 0 ? (
            <Empty>
              {d.agents.length === 0
                ? "No agents yet. Posterra lists Studio agents when they're published, apps when they get a Posterra key, and MCP clients when they first use a connection. Import Foundry or Copilot Studio agents from an export."
                : "No agents match."}
            </Empty>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Agent</th>
                    <th>Owner</th>
                    <th>Risk</th>
                    <th>Last 30 days</th>
                    <th>Attestation</th>
                    <th>State</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {rows.map((a) => (
                    <tr key={a.id}>
                      <td>
                        <strong>{a.name}</strong>
                        <div className="muted small">
                          {KIND_LABEL[a.kind]}
                          {a.workspace && ` · ${a.workspace}`}
                        </div>
                      </td>
                      <td className="small">
                        <Owner a={a} />
                      </td>
                      <td>
                        <Badge tone={RISK_TONE[a.risk_level]}>
                          {a.risk_level} · {a.risk_score}
                        </Badge>
                        <div className="muted small">{a.risk_reasons[0]?.reason}</div>
                      </td>
                      <td className="small">
                        {[
                          a.signals.model_calls && `${a.signals.model_calls} model calls`,
                          a.signals.actions && `${a.signals.actions} actions`,
                          a.signals.spend_usd > 0 && usd(a.signals.spend_usd),
                        ]
                          .filter(Boolean)
                          .join(", ") || <span className="muted">No activity</span>}
                      </td>
                      <td className="small">
                        {a.status !== "active" ? (
                          <span className="muted">n/a</span>
                        ) : a.attestation_overdue ? (
                          <Badge tone="warn">Overdue</Badge>
                        ) : (
                          <span>Due {new Date(a.attestation_due).toLocaleDateString()}</span>
                        )}
                      </td>
                      <td>
                        <StateBadge a={a} />
                      </td>
                      <td className="actions-cell">
                        <Button variant="ghost" onClick={() => setOpen(a.id)}>
                          Open
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {current && (
        <AgentDetail
          a={current}
          onClose={() => setOpen(null)}
          onChanged={(text) => {
            setMessage(text ? { tone: "ok", text } : null);
            data.reload();
          }}
        />
      )}
      {importing && (
        <ImportAgents
          onClose={() => setImporting(false)}
          onDone={(text) => {
            setImporting(false);
            setMessage({ tone: "ok", text });
            data.reload();
          }}
        />
      )}
      {settingsOpen && d && (
        <OwnerChecks
          settings={d.settings}
          sources={d.hr_sources}
          onClose={() => setSettingsOpen(false)}
          onDone={() => {
            setSettingsOpen(false);
            data.reload();
          }}
        />
      )}
    </div>
  );
}

function AgentDetail({ a, onClose, onChanged }: { a: InventoryAgent; onClose: () => void; onChanged: (text: string) => void }) {
  const [reason, setReason] = useState("");
  const [owner, setOwner] = useState(a.owner);
  const [email, setEmail] = useState(a.owner_email);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const s = a.signals;
  const act = async (key: string, fn: () => Promise<unknown>, ok: string) => {
    setBusy(key);
    setError("");
    try {
      const r = (await fn()) as { errors?: string[]; outside_loom?: boolean } | undefined;
      const extra = r?.errors?.length
        ? ` Some keys couldn't be changed: ${r.errors.join("; ")}`
        : r?.outside_loom
          ? " Turn it off where it runs too: Posterra can't reach it."
          : "";
      onChanged(ok + extra);
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy("");
  };
  const enc = encodeURIComponent(a.id);
  return (
    <Modal
      title={a.name}
      onClose={onClose}
      footer={
        <>
          {a.kind !== "studio" && a.kind !== "app" && a.kind !== "mcp" && (
            <Button
              variant="ghost"
              disabled={busy !== ""}
              onClick={() => act("delete", () => api.del(`/api/inventory/${enc}`), `${a.name} removed from the inventory.`).then(onClose)}
            >
              Remove
            </Button>
          )}
          <span style={{ flex: 1 }} />
          <Button onClick={onClose}>Close</Button>
        </>
      }
    >
      <Alert>{error}</Alert>
      <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
        <StateBadge a={a} />
        <Badge tone={RISK_TONE[a.risk_level]}>
          {a.risk_level} risk · {a.risk_score}/100
        </Badge>
        <span className="muted small">
          {KIND_LABEL[a.kind]}
          {a.workspace && ` · ${a.workspace}`} · first seen {when(a.first_seen)}
        </span>
      </div>
      {a.description && <p className="small">{a.description}</p>}
      {a.killed && (
        <Alert tone="info">
          Switched off {when(a.killed_at)} by {a.killed_by}: {a.kill_reason}
        </Alert>
      )}
      {a.frozen && <Alert tone="info">Frozen {when(a.frozen_at)} because its owner left. Give it a new owner to unfreeze it.</Alert>}

      <h3>Why this score</h3>
      {a.risk_reasons.length ? (
        <ul className="small">
          {a.risk_reasons.map((r) => (
            <li key={r.reason}>
              {r.reason} <span className="muted">+{r.points}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="small muted">Nothing that adds risk.</p>
      )}

      <h3>Last 30 days</h3>
      <ul className="small">
        <li>
          {s.model_calls} model calls, {s.actions} connector actions, {Math.round(s.error_rate * 100)}% failed, {usd(s.spend_usd)} spent
          {s.budget_usd != null && (s.budget_usd ? ` (limit ${usd(s.budget_usd)})` : " (no limit)")}
        </li>
        {s.models.length > 0 && <li>Models: {s.models.join(", ")}</li>}
        {s.writes.length > 0 && <li>Changed data: {s.writes.map((w) => `${w.target} ×${w.count}`).join(", ")}</li>}
        {s.can_write.length > 0 && <li>Can change data in: {s.can_write.join(", ")}</li>}
        {s.data.length > 0 && <li>Reaches: {s.data.join(", ")}</li>}
        {s.policy_hits > 0 && <li>{s.policy_hits} policy blocks or flags</li>}
        <li>Last used {s.last_used ? when(s.last_used) : "never"}</li>
      </ul>

      <h3>Owner</h3>
      <p className="small">
        {a.owner_status === "left" && "Workday or Entra ID says this owner has left. "}
        {a.owner_status === "not_found" && "This owner wasn't found in Workday or Entra ID. Check the email. "}
        {a.owner_checked_at && `Checked ${when(a.owner_checked_at)}. `}
        {a.attested_at
          ? `Confirmed ${when(a.attested_at)} by ${a.attested_by}${a.attestation_note ? `: "${a.attestation_note}"` : ""}. `
          : "Not confirmed yet. "}
        Next confirmation due {new Date(a.attestation_due).toLocaleDateString()}.
      </p>
      <div className="form-grid">
        <Field label="Owner">
          <input value={owner} onChange={(e) => setOwner(e.target.value)} />
        </Field>
        <Field label="Email used for HR checks">
          <input value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
      </div>
      <div className="row" style={{ gap: 8 }}>
        <Button
          disabled={busy !== "" || (owner === a.owner && email === a.owner_email)}
          onClick={() =>
            act(
              "owner",
              () => api.put(`/api/inventory/${enc}`, { owner, ...(email !== a.owner_email ? { owner_email: email } : {}) }),
              owner !== a.owner && a.frozen ? `${a.name} has a new owner and is unfrozen.` : "Owner saved.",
            )
          }
        >
          Save owner
        </Button>
        {a.status === "active" && (
          <Button
            disabled={busy !== ""}
            onClick={() =>
              act(
                "attest",
                () => api.post(`/api/inventory/${enc}/attest`, { still_needed: true, note: "Confirmed by an admin" }),
                "Confirmed for another period.",
              )
            }
          >
            Confirm for the owner
          </Button>
        )}
      </div>

      <h3 style={{ marginTop: 16 }}>Kill switch</h3>
      {a.killed ? (
        <Button disabled={busy !== ""} onClick={() => act("restore", () => api.post(`/api/inventory/${enc}/restore`), `${a.name} is switched back on.`)}>
          {busy === "restore" ? "Switching on…" : "Switch back on"}
        </Button>
      ) : (
        <>
          <p className="small muted">
            {a.kind === "studio" || a.kind === "app"
              ? "Blocks its gateway keys"
              : a.kind === "mcp"
                ? "Stops this person's MCP clients using Posterra's connections"
                : "Records the decision. Posterra can't reach this agent, so turn it off where it runs too"}
            {a.kind === "studio" && " and stops it running connector actions"}. You can switch it back on.
          </p>
          <div className="row" style={{ gap: 8 }}>
            <input
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Why (recorded in the audit log)"
              aria-label="Reason"
              style={{ flex: 1 }}
            />
            <Button
              variant="danger"
              disabled={busy !== "" || !reason.trim()}
              onClick={() => act("kill", () => api.post(`/api/inventory/${enc}/kill`, { reason }), `${a.name} is switched off.`)}
            >
              {busy === "kill" ? "Switching off…" : "Switch off"}
            </Button>
          </div>
        </>
      )}
    </Modal>
  );
}

function ImportAgents({ onClose, onDone }: { onClose: () => void; onDone: (text: string) => void }) {
  const [platform, setPlatform] = useState("copilot-studio");
  const [text, setText] = useState("");
  const [replace, setReplace] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    setError("");
    try {
      const trimmed = text.trim();
      const body = trimmed.startsWith("[") ? { platform, agents: JSON.parse(trimmed), replace } : { platform, csv: trimmed, replace };
      const r = await api.post<{ added: number; updated: number; retired: number }>("/api/inventory/import", body);
      onDone(`Imported: ${r.added} new, ${r.updated} updated${r.retired ? `, ${r.retired} retired` : ""}.`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };
  return (
    <Modal
      title="Import agents"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={busy || !text.trim()} onClick={save}>
            {busy ? "Importing…" : "Import"}
          </Button>
        </>
      }
    >
      <Alert>{error}</Alert>
      <Field label="From">
        <select value={platform} onChange={(e) => setPlatform(e.target.value)}>
          <option value="copilot-studio">Copilot Studio</option>
          <option value="foundry">Azure AI Foundry</option>
          <option value="other">Another platform</option>
        </select>
      </Field>
      <Field
        label="CSV or JSON"
        hint="A header row with id (or botid), name, owner, environment, model, writes_to, data_classes. Export Copilot Studio agents from the Power Platform admin center, or Foundry agents from the project's agent list."
      >
        <textarea className="mono" value={text} onChange={(e) => setText(e.target.value)} rows={8} style={{ width: "100%" }} />
      </Field>
      <label className="checks small">
        <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} /> Retire this platform&apos;s agents that aren&apos;t in this
        import
      </label>
    </Modal>
  );
}

function OwnerChecks({
  settings,
  sources,
  onClose,
  onDone,
}: {
  settings: InventorySettings;
  sources: InventoryOverview["hr_sources"];
  onClose: () => void;
  onDone: () => void;
}) {
  const [hr, setHr] = useState(settings.hr_connections);
  const [domain, setDomain] = useState(settings.owner_domain);
  const [days, setDays] = useState(settings.attest_days);
  const [error, setError] = useState("");
  const save = async () => {
    setError("");
    try {
      await api.put("/api/inventory/settings", { hr_connections: hr, owner_domain: domain, attest_days: days });
      onDone();
    } catch (e) {
      setError((e as Error).message);
    }
  };
  return (
    <Modal
      title="Owner checks"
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
      <Field
        label="Where to check that owners still work here"
        hint="Posterra looks owners up once a day. When one has left, their agents are frozen: keys blocked and connector actions refused until you give them a new owner."
      >
        {sources.length === 0 ? (
          <p className="small muted">Add a Workday or Microsoft Entra ID connection on the Connections page first.</p>
        ) : (
          <div className="checks">
            {sources.map((s) => (
              <label key={s.id}>
                <input type="checkbox" checked={hr.includes(s.id)} onChange={(e) => setHr(e.target.checked ? [...hr, s.id] : hr.filter((x) => x !== s.id))} />{" "}
                {s.name} <span className="muted small">({s.type === "workday" ? "Workday" : "Entra ID"})</span>
              </label>
            ))}
          </div>
        )}
      </Field>
      <div className="form-grid">
        <Field label="Email domain" hint="For owners known only by username: sam becomes sam@this-domain.">
          <input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="acme.example" />
        </Field>
        <Field label="Owners confirm every" hint="Days">
          <input type="number" min={7} max={366} value={days} onChange={(e) => setDays(Number(e.target.value))} />
        </Field>
      </div>
    </Modal>
  );
}

// Shown to signed-in people who aren't admins: the agents they own, to confirm.
export function MyAgents() {
  const data = useLoad(() => api.get<InventoryAgent[]>("/api/inventory/mine"), []);
  const [message, setMessage] = useState("");
  if (!data.data || data.data.length === 0) return null;
  const attest = async (a: InventoryAgent, still: boolean) => {
    try {
      await api.post(`/api/inventory/${encodeURIComponent(a.id)}/attest`, { still_needed: still });
      setMessage(still ? `Thanks. ${a.name} is confirmed for another quarter.` : `${a.name} is switched off.`);
    } catch (e) {
      setMessage((e as Error).message);
    }
    data.reload();
  };
  return (
    <Card title="Agents you own">
      {message && <Alert tone="info">{message}</Alert>}
      <p className="small">Each quarter, confirm that the agents you own are still needed and still yours.</p>
      <div className="table-wrap">
        <table>
          <tbody>
            {data.data.map((a) => (
              <tr key={a.id}>
                <td>
                  <strong>{a.name}</strong>
                  <div className="muted small">{KIND_LABEL[a.kind]}</div>
                </td>
                <td className="small">
                  {a.attestation_overdue ? (
                    <Badge tone="warn">Confirmation overdue</Badge>
                  ) : (
                    `Confirmed until ${new Date(a.attestation_due).toLocaleDateString()}`
                  )}
                </td>
                <td className="actions-cell">
                  {a.state === "active" && (
                    <span className="row" style={{ gap: 6 }}>
                      <Button onClick={() => attest(a, true)}>Still needed</Button>
                      <Button variant="ghost" onClick={() => attest(a, false)}>
                        Not needed, switch off
                      </Button>
                    </span>
                  )}
                  {a.state !== "active" && <StateBadge a={a} />}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
