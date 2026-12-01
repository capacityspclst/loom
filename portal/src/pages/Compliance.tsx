// Compliance: EU AI Act, ISO/IEC 42001 and NIST AI RMF controls rated from
// Posterra's own runtime records (inventory, policies, audit log, alerts, the
// prompt record), notes for what Posterra can't see, and signed evidence packs.
import { useState } from "react";
import { api, type ComplianceControl, type ComplianceOverview, type ControlStatus, type CompliancePack, type PackCheck } from "../api";
import { Alert, Badge, Button, Card, Empty, Field, Modal, PageHeader, useLoad, when } from "../ui";

const STATUS: Record<ControlStatus, { tone: "ok" | "warn" | "bad" | "info" | "muted"; label: string }> = {
  met: { tone: "ok", label: "Met" },
  attested: { tone: "ok", label: "Attested" },
  partial: { tone: "warn", label: "Partial" },
  gap: { tone: "bad", label: "Gap" },
  manual: { tone: "muted", label: "Needs a note" },
};
const ORDER: ControlStatus[] = ["met", "attested", "partial", "gap", "manual"];
const EVIDENCE: Record<string, string> = {
  inventory: "Agent inventory",
  policies: "Policies",
  record: "Prompt record",
  audit: "Audit log",
  incidents: "Incidents",
  usage: "Model use",
  keys: "Keys",
  estate: "AI estate",
  evaluation: "Evaluations",
  connectors: "Connections",
};
const PERIODS = [30, 90, 180, 365];

function Summary({ summary }: { summary: Record<ControlStatus, number> }) {
  return (
    <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
      {ORDER.filter((k) => summary[k]).map((k) => (
        <Badge key={k} tone={STATUS[k].tone}>
          {STATUS[k].label} {summary[k]}
        </Badge>
      ))}
    </div>
  );
}

export default function Compliance() {
  const [days, setDays] = useState(90);
  const data = useLoad(() => api.get<ComplianceOverview>(`/api/compliance?days=${days}`), [days]);
  const [fwId, setFwId] = useState("eu-ai-act");
  const [making, setMaking] = useState(false);
  const [editing, setEditing] = useState<ComplianceControl | null>(null);
  const [checking, setChecking] = useState(false);
  const d = data.data;
  const fw = d?.frameworks.find((f) => f.id === fwId) ?? d?.frameworks[0];

  return (
    <div className="stack">
      <PageHeader
        title="Compliance"
        lead="Controls from the EU AI Act, ISO/IEC 42001 and the NIST AI RMF, rated from what Posterra records as it runs: the agent inventory, policies and what they blocked, the audit log, alerts and the hash-chained prompt record. Add notes for what Posterra can't see, then make a signed evidence pack for your assessor."
        actions={
          <>
            <select value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Period" style={{ width: "auto" }}>
              {PERIODS.map((n) => (
                <option key={n} value={n}>
                  Last {n} days
                </option>
              ))}
            </select>
            <Button onClick={() => setChecking(true)}>Verify a pack</Button>
            <Button variant="primary" onClick={() => setMaking(true)} disabled={!d}>
              Make evidence pack
            </Button>
          </>
        }
      />
      <Alert>{data.error}</Alert>
      {d && (
        <div className="grid grid-3">
          {d.frameworks.map((f) => (
            <button key={f.id} className={`card kpi card-button ${f.id === fw?.id ? "selected" : ""}`} onClick={() => setFwId(f.id)} aria-pressed={f.id === fw?.id}>
              <div className="kpi-label">{f.short}</div>
              <div className="kpi-value num">
                {f.summary.met + f.summary.attested}
                <span className="muted small"> of {f.controls.length} controls covered</span>
              </div>
              <Summary summary={f.summary} />
            </button>
          ))}
        </div>
      )}
      {fw && (
        <Card className="flush" title={fw.name}>
          <p className="muted small" style={{ padding: "0 16px" }}>
            {fw.scope}
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th style={{ width: 110 }}>Reference</th>
                  <th>Control and what Posterra found</th>
                  <th style={{ width: 120 }}>Status</th>
                  <th style={{ width: 90 }} />
                </tr>
              </thead>
              <tbody>
                {fw.controls.map((c) => (
                  <tr key={c.id}>
                    <td className="num">{c.ref}</td>
                    <td>
                      <strong>{c.title}</strong>
                      <div className="muted small">{c.asks}</div>
                      {c.findings.length > 0 && (
                        <ul className="small" style={{ margin: "6px 0 0", paddingLeft: 18 }}>
                          {c.findings.map((x, i) => (
                            <li key={i}>{x}</li>
                          ))}
                        </ul>
                      )}
                      {c.note && (
                        <div className="small note-box">
                          <strong>Note</strong> from {c.note.by}, {when(c.note.at)}: {c.note.text}
                        </div>
                      )}
                      {c.evidence.length > 0 && <div className="muted small">Evidence: {c.evidence.map((e) => EVIDENCE[e] ?? e).join(", ")}</div>}
                    </td>
                    <td>
                      <Badge tone={STATUS[c.status].tone}>{STATUS[c.status].label}</Badge>
                    </td>
                    <td>
                      <Button variant="ghost" onClick={() => setEditing(c)}>
                        {c.note ? "Edit note" : "Add note"}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
      {d && <Packs packs={d.packs} onChange={data.reload} />}
      {making && d && (
        <MakePack
          frameworks={d.frameworks.map((f) => ({ id: f.id, name: f.name }))}
          initial={fw?.id ?? "eu-ai-act"}
          days={days}
          onClose={() => setMaking(false)}
          onDone={() => (setMaking(false), data.reload())}
        />
      )}
      {editing && fw && <NoteEditor framework={fw.id} control={editing} onClose={() => setEditing(null)} onDone={() => (setEditing(null), data.reload())} />}
      {checking && <VerifyPack onClose={() => setChecking(false)} />}
    </div>
  );
}

function Packs({ packs, onChange }: { packs: CompliancePack[]; onChange: () => void }) {
  const [error, setError] = useState("");
  const remove = async (p: CompliancePack) => {
    if (!window.confirm(`Delete the ${p.framework_name} pack made ${when(p.created_at)}? Copies already downloaded still verify.`)) return;
    try {
      await api.del(`/api/compliance/packs/${p.id}`);
      onChange();
    } catch (e) {
      setError((e as Error).message);
    }
  };
  return (
    <Card className="flush" title="Evidence packs">
      <Alert>{error}</Alert>
      {packs.length === 0 ? (
        <Empty>No packs yet. A pack freezes every control and the evidence behind it for a period, checks the prompt record's hash chain, and signs the result.</Empty>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Framework</th>
                <th>Period</th>
                <th>Made</th>
                <th>Controls</th>
                <th>SHA-256</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {packs.map((p) => (
                <tr key={p.id}>
                  <td>{p.framework_name}</td>
                  <td className="num small">
                    {p.period_start.slice(0, 10)} to {p.period_end.slice(0, 10)}
                  </td>
                  <td className="small">
                    {when(p.created_at)} by {p.created_by}
                  </td>
                  <td>
                    <Summary summary={p.summary} />
                  </td>
                  <td>
                    <code className="small" title={p.sha256}>
                      {p.sha256.slice(0, 12)}…
                    </code>
                  </td>
                  <td className="row" style={{ gap: 6, justifyContent: "flex-end" }}>
                    <a className="btn btn-secondary" style={{ textDecoration: "none" }} href={`/api/compliance/packs/${p.id}/download?format=html`}>
                      Report
                    </a>
                    <a className="btn btn-secondary" style={{ textDecoration: "none" }} href={`/api/compliance/packs/${p.id}/download?format=json`}>
                      JSON
                    </a>
                    <Button variant="ghost" onClick={() => remove(p)}>
                      Delete
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

function MakePack({
  frameworks,
  initial,
  days: initialDays,
  onClose,
  onDone,
}: {
  frameworks: { id: string; name: string }[];
  initial: string;
  days: number;
  onClose: () => void;
  onDone: () => void;
}) {
  const [framework, setFramework] = useState(initial);
  const [days, setDays] = useState(initialDays);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const make = async () => {
    setBusy(true);
    setError("");
    try {
      await api.post("/api/compliance/packs", { framework, days });
      onDone();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };
  return (
    <Modal
      title="Make an evidence pack"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" onClick={make} disabled={busy}>
            {busy ? "Checking the record…" : "Make pack"}
          </Button>
        </>
      }
    >
      <Alert>{error}</Alert>
      <div className="form-grid">
        <Field label="Framework">
          <select value={framework} onChange={(e) => setFramework(e.target.value)}>
            {frameworks.map((f) => (
              <option key={f.id} value={f.id}>
                {f.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Period">
          <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {PERIODS.map((n) => (
              <option key={n} value={n}>
                Last {n} days
              </option>
            ))}
          </select>
        </Field>
        <p className="full muted small">
          Posterra rates every control on the period's records, verifies the whole prompt record hash chain, then hashes and signs the pack with this installation's key. The pack holds
          counts and names, never prompt or response text. Download it as a printable report or as JSON to verify later.
        </p>
      </div>
    </Modal>
  );
}

function NoteEditor({ framework, control, onClose, onDone }: { framework: string; control: ComplianceControl; onClose: () => void; onDone: () => void }) {
  const [text, setText] = useState(control.note?.text ?? "");
  const [error, setError] = useState("");
  const save = async (value: string) => {
    try {
      await api.put(`/api/compliance/frameworks/${framework}/controls/${control.id}/note`, { text: value });
      onDone();
    } catch (e) {
      setError((e as Error).message);
    }
  };
  return (
    <Modal
      title={`${control.ref}: ${control.title}`}
      onClose={onClose}
      footer={
        <>
          {control.note && <Button onClick={() => save("")}>Remove note</Button>}
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" onClick={() => save(text)} disabled={!text.trim()}>
            Save note
          </Button>
        </>
      }
    >
      <Alert>{error}</Alert>
      <p className="muted small">{control.asks}</p>
      <Field
        label="Note"
        hint={
          control.status === "manual" || control.status === "attested"
            ? "Posterra can't see this one. Point to the evidence: a policy, a training record, a notice to users. The note goes into every pack."
            : "Add context or a link to the document this control also needs. The rating still comes from Posterra's records."
        }
      >
        <textarea
          rows={5}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="For example: AI literacy course AI-101 in the LMS, 94% of staff completed by 1 October."
        />
      </Field>
    </Modal>
  );
}

function VerifyPack({ onClose }: { onClose: () => void }) {
  const [result, setResult] = useState<PackCheck | null>(null);
  const [error, setError] = useState("");
  const read = async (file?: File) => {
    setResult(null);
    setError("");
    if (!file) return;
    try {
      const body = JSON.parse(await file.text());
      setResult(await api.post<PackCheck>("/api/compliance/packs/verify", body));
    } catch (e) {
      setError(e instanceof SyntaxError ? "That file isn't a pack's JSON download." : (e as Error).message);
    }
  };
  return (
    <Modal title="Verify an evidence pack" onClose={onClose} footer={<Button onClick={onClose}>Close</Button>}>
      <Alert>{error}</Alert>
      <Field label="Pack JSON" hint="The JSON download of a pack. Posterra recomputes its hash and checks the signature with this installation's key.">
        <input type="file" accept=".json,application/json" onChange={(e) => read(e.target.files?.[0])} />
      </Field>
      {result && (
        <Alert tone={result.ok ? "ok" : "bad"}>
          {result.ok
            ? `Genuine and unchanged: the content matches its hash and the signature is this installation's.${result.on_record ? " Posterra still holds this pack." : ""}`
            : !result.content_ok
              ? "Changed after it was made: the content doesn't match its hash."
              : "The signature doesn't match: this pack wasn't made by this Posterra installation."}
        </Alert>
      )}
    </Modal>
  );
}
