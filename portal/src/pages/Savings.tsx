// Savings: shadow tests replay a sample of real calls on a cheaper or local
// model, a judge model compares the answers, and when quality holds the route
// switches in one click (with the old models kept as a fallback, and undo).
import { Fragment, useState } from "react";
import { api, type SavingsOverview, type ShadowResults, type ShadowSampleRow, type ShadowTest } from "../api";
import { Alert, Badge, Button, Card, Empty, Field, Modal, PageHeader, useLoad, usd, when } from "../ui";
import { BarList, SegmentBar, SERIES, STATUS, money } from "../charts";

const REC: Record<ShadowResults["recommendation"], { tone: "ok" | "warn" | "bad" | "info" | "muted"; label: string }> = {
  waiting: { tone: "muted", label: "Waiting for calls" },
  collecting: { tone: "info", label: "Collecting samples" },
  switch: { tone: "ok", label: "Ready to switch" },
  no_saving: { tone: "muted", label: "Same quality, no saving" },
  keep: { tone: "warn", label: "Quality too low" },
};
const VERDICT: Record<ShadowSampleRow["verdict"], { tone: "ok" | "warn" | "bad" | "muted"; label: string }> = {
  better_or_same: { tone: "ok", label: "As good" },
  acceptable: { tone: "warn", label: "Acceptable" },
  worse: { tone: "bad", label: "Worse" },
  error: { tone: "muted", label: "Error" },
};

function pct(n: number | null | undefined) {
  return n == null ? "n/a" : `${Math.round(n * 100)}%`;
}

function cost(n: number) {
  return n >= 0.01 ? usd(n) : `$${n.toFixed(5)}`;
}

export default function Savings() {
  const data = useLoad(() => api.get<SavingsOverview>("/api/savings"), [], 30000);
  const [creating, setCreating] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const d = data.data;

  if (open) return <TestDetail id={open} onBack={() => (setOpen(null), data.reload())} />;

  return (
    <div className="stack">
      <PageHeader
        title="Savings"
        lead="Try a cheaper or local model on a sample of real calls before switching. Posterra replays each sampled call in the background, a judge model compares the two answers, and when quality holds you switch the route in one click."
        actions={
          <Button variant="primary" onClick={() => setCreating(true)} disabled={!d}>
            New shadow test
          </Button>
        }
      />
      <Alert>{data.error}</Alert>
      {d && (
        <div className="grid grid-4">
          <Card className="kpi">
            <div className="kpi-label">Ready to save per month</div>
            <div className="kpi-value num">{usd(d.totals.projected_monthly_saving)}</div>
            <div className="muted small">From tests that passed their quality bar</div>
          </Card>
          <Card className="kpi">
            <div className="kpi-label">Saved since switching</div>
            <div className="kpi-value num">{usd(d.totals.saved_since_applied)}</div>
            <div className="muted small">
              {d.totals.applied} route{d.totals.applied === 1 ? "" : "s"} switched
            </div>
          </Card>
          <Card className="kpi">
            <div className="kpi-label">Tests running</div>
            <div className="kpi-value num">{d.totals.running}</div>
          </Card>
          <Card className="kpi">
            <div className="kpi-label">Model spend, last 30 days</div>
            <div className="kpi-value num">{usd(d.aliases.reduce((a, x) => a + x.cost_30d, 0))}</div>
          </Card>
        </div>
      )}
      {d && d.tests.length > 0 && (
        <div className="dash dash-1-1">
          <Card title="Projected saving per month">
            <BarList
              label="Projected monthly saving for each shadow test"
              format={money}
              color={SERIES[2]}
              items={d.tests.map((t) => ({
                key: t.id,
                label: t.name,
                sub: `${t.source_alias} → ${t.candidate_alias}`,
                value: t.results.projected_monthly_saving,
              }))}
            />
          </Card>
          <Card title="How the candidate answers compared">
            <div className="stack" style={{ gap: 16 }}>
              {d.tests.map((t) => (
                <div key={t.id}>
                  <div className="row spread small" style={{ marginBottom: 6 }}>
                    <strong>{t.name}</strong>
                    <span className="muted">
                      quality {t.results.quality == null ? "n/a" : pct(t.results.quality)} · bar {pct(t.quality_bar)}
                    </span>
                  </div>
                  <SegmentBar
                    thin
                    label={`${t.name}: judge verdicts`}
                    parts={[
                      { label: "As good or better", value: t.results.verdicts.better_or_same, color: STATUS.ok },
                      { label: "Acceptable", value: t.results.verdicts.acceptable, color: STATUS.warn },
                      { label: "Worse", value: t.results.verdicts.worse, color: STATUS.bad },
                    ]}
                  />
                </div>
              ))}
              <div className="legend" style={{ marginTop: 4 }}>
                <li>
                  <span className="swatch" style={{ background: STATUS.ok }} />
                  As good or better
                </li>
                <li>
                  <span className="swatch" style={{ background: STATUS.warn }} />
                  Acceptable
                </li>
                <li>
                  <span className="swatch" style={{ background: STATUS.bad }} />
                  Worse
                </li>
              </div>
            </div>
          </Card>
        </div>
      )}
      {d && (
        <Card className="flush" title="Shadow tests">
          {d.tests.length === 0 ? (
            <Empty>No shadow tests yet. Start one on your busiest cloud alias, with a local or cheaper alias as the candidate.</Empty>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Test</th>
                    <th>Samples</th>
                    <th>Quality</th>
                    <th>Cost per call</th>
                    <th>Per month</th>
                    <th>Status</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {d.tests.map((t) => (
                    <tr key={t.id}>
                      <td>
                        <strong>{t.name}</strong>
                        {t.name !== `${t.source_alias} → ${t.candidate_alias}` && (
                          <div className="muted small mono">
                            {t.source_alias} → {t.candidate_alias}
                          </div>
                        )}
                      </td>
                      <td className="num">{t.results.scored}</td>
                      <td>
                        {pct(t.results.quality)} <span className="muted small">bar {pct(t.quality_bar)}</span>
                      </td>
                      <td className="small">
                        {cost(t.results.avg_cost_current)} → {cost(t.results.avg_cost_candidate)}
                      </td>
                      <td className="num">{t.applied_at ? <span className="small">Switched</span> : usd(t.results.projected_monthly_saving)}</td>
                      <td>
                        {t.applied_at ? (
                          <Badge tone="ok">Switched</Badge>
                        ) : (
                          <Badge tone={REC[t.results.recommendation].tone}>{REC[t.results.recommendation].label}</Badge>
                        )}
                        {t.status === "paused" && <div className="muted small">Paused</div>}
                      </td>
                      <td className="actions-cell">
                        <Button variant="ghost" onClick={() => setOpen(t.id)}>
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
      {creating && d && (
        <NewTest
          aliases={d.aliases}
          onClose={() => setCreating(false)}
          onDone={(id) => {
            setCreating(false);
            setOpen(id);
          }}
        />
      )}
    </div>
  );
}

function NewTest({ aliases, onClose, onDone }: { aliases: SavingsOverview["aliases"]; onClose: () => void; onDone: (id: string) => void }) {
  const busiest = [...aliases].sort((a, b) => b.cost_30d - a.cost_30d)[0]?.name ?? "";
  const [source, setSource] = useState(busiest);
  const [candidate, setCandidate] = useState(aliases.find((a) => a.location === "local" && a.name !== busiest)?.name ?? "");
  const [judge, setJudge] = useState(busiest);
  const [rate, setRate] = useState(10);
  const [max, setMax] = useState(200);
  const [bar, setBar] = useState(90);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const label = (a: SavingsOverview["aliases"][number]) =>
    `${a.name} (${a.location === "local" ? "local" : a.location === "cloud" ? a.providers.join(", ") || "cloud" : "no models"}${a.calls_30d ? `, ${a.calls_30d} calls` : ""})`;
  const save = async () => {
    setBusy(true);
    setError("");
    try {
      const t = await api.post<ShadowTest>("/api/savings/tests", {
        source_alias: source,
        candidate_alias: candidate,
        judge_alias: judge,
        sample_rate: rate / 100,
        max_samples: max,
        quality_bar: bar / 100,
      });
      onDone(t.id);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };
  const pick = (value: string, set: (v: string) => void, aria: string) => (
    <select value={value} onChange={(e) => set(e.target.value)} aria-label={aria}>
      <option value="">Choose…</option>
      {aliases.map((a) => (
        <option key={a.name} value={a.name}>
          {label(a)}
        </option>
      ))}
    </select>
  );
  return (
    <Modal
      title="New shadow test"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={busy || !source || !candidate || !judge} onClick={save}>
            {busy ? "Starting…" : "Start test"}
          </Button>
        </>
      }
    >
      <Alert>{error}</Alert>
      <Field label="Calls to this alias" hint="Real calls are read from the legal record after they happen. Callers are never slowed down or affected.">
        {pick(source, setSource, "Source alias")}
      </Field>
      <Field label="Try them on" hint="A cheaper or local alias. It may only reach providers the first alias already uses, so data never goes somewhere new.">
        {pick(candidate, setCandidate, "Candidate alias")}
      </Field>
      <Field label="Judge" hint="A strong model that compares the two answers. Same rule: no new providers.">
        {pick(judge, setJudge, "Judge alias")}
      </Field>
      <div className="form-grid">
        <Field label="Share of calls (%)">
          <input type="number" min={1} max={100} value={rate} onChange={(e) => setRate(Number(e.target.value))} />
        </Field>
        <Field label="Stop after (samples)">
          <input type="number" min={10} max={5000} value={max} onChange={(e) => setMax(Number(e.target.value))} />
        </Field>
        <Field label="Quality bar (%)" hint="Mean judge score needed to recommend switching">
          <input type="number" min={50} max={100} value={bar} onChange={(e) => setBar(Number(e.target.value))} />
        </Field>
      </div>
      <p className="muted small">Shadow calls and judge calls are tagged loom-shadow and don&apos;t count as usage. Their cost shows on your provider bill.</p>
    </Modal>
  );
}

function TestDetail({ id, onBack }: { id: string; onBack: () => void }) {
  const data = useLoad(() => api.get<ShadowTest & { samples: ShadowSampleRow[] }>(`/api/savings/tests/${id}`), [id], 30000);
  const [message, setMessage] = useState<{ tone: "ok" | "bad"; text: string } | null>(null);
  const [busy, setBusy] = useState("");
  const [anyway, setAnyway] = useState(false);
  const [shown, setShown] = useState<number | null>(null);
  const t = data.data;
  const r = t?.results;
  const act = async (key: string, fn: () => Promise<unknown>, ok: string) => {
    setBusy(key);
    setMessage(null);
    try {
      await fn();
      setMessage({ tone: "ok", text: ok });
    } catch (e) {
      setMessage({ tone: "bad", text: (e as Error).message });
    }
    setBusy("");
    data.reload();
  };
  return (
    <div className="stack">
      <PageHeader
        title={t?.name ?? "Shadow test"}
        lead={
          t
            ? `Real calls to ${t.source_alias}, replayed on ${t.candidate_alias} and judged by ${t.judge_alias}. ${Math.round(t.sample_rate * 100)}% of calls, up to ${t.max_samples}.`
            : ""
        }
        actions={<Button onClick={onBack}>Back to savings</Button>}
      />
      <Alert>{data.error}</Alert>
      {message && <Alert tone={message.tone}>{message.text}</Alert>}
      {t && r && (
        <>
          <div className="grid grid-4">
            <Card className="kpi">
              <div className="kpi-label">Quality</div>
              <div className="kpi-value num">{pct(r.quality)}</div>
              <div className="muted small">
                {r.verdicts.better_or_same} as good, {r.verdicts.acceptable} acceptable, {r.verdicts.worse} worse
                {r.errors ? `, ${r.errors} errors` : ""}
              </div>
            </Card>
            <Card className="kpi">
              <div className="kpi-label">Cost per call</div>
              <div className="kpi-value num">{cost(r.avg_cost_candidate)}</div>
              <div className="muted small">
                vs {cost(r.avg_cost_current)} today{r.cost_change != null && ` (${r.cost_change > 0 ? "+" : ""}${Math.round(r.cost_change * 100)}%)`}
              </div>
            </Card>
            <Card className="kpi">
              <div className="kpi-label">{t.applied_at ? "Saved since switching" : "Saving per month"}</div>
              <div className="kpi-value num">{usd(t.applied_at ? r.estimated_saved_since_applied : r.projected_monthly_saving)}</div>
              <div className="muted small">
                {t.applied_at ? `${r.calls_since_applied} calls since ${when(t.applied_at)}` : `At ${r.monthly_calls} calls in the last 30 days`}
              </div>
            </Card>
            <Card className="kpi">
              <div className="kpi-label">Median latency</div>
              <div className="kpi-value num">{(r.p50_ms_candidate / 1000).toFixed(1)} s</div>
              <div className="muted small">vs {(r.p50_ms_current / 1000).toFixed(1)} s today</div>
            </Card>
          </div>

          <Card
            title="Decision"
            actions={
              <span className="row" style={{ gap: 6 }}>
                {t.status === "running" && (
                  <Button disabled={busy !== ""} onClick={() => act("run", () => api.post(`/api/savings/tests/${id}/run`), "Ran the next sampled calls.")}>
                    Run now
                  </Button>
                )}
                {t.status !== "done" && (
                  <Button
                    disabled={busy !== ""}
                    onClick={() =>
                      act(
                        "status",
                        () => api.post(`/api/savings/tests/${id}/status`, { status: t.status === "running" ? "paused" : "running" }),
                        t.status === "running" ? "Paused." : "Running.",
                      )
                    }
                  >
                    {t.status === "running" ? "Pause" : "Resume"}
                  </Button>
                )}
                {!t.applied_at && (
                  <Button
                    variant="ghost"
                    disabled={busy !== ""}
                    onClick={() => act("delete", () => api.del(`/api/savings/tests/${id}`), "Deleted.").then(onBack)}
                  >
                    Delete
                  </Button>
                )}
              </span>
            }
          >
            {t.applied_at ? (
              <>
                <p className="small">
                  Switched {when(t.applied_at)} by {t.applied_by}. {t.source_alias} now uses {t.candidate_alias}&apos;s models, and falls back to its old models
                  ({t.source_alias}
                  -previous) if they fail.
                </p>
                <Button
                  disabled={busy !== ""}
                  onClick={() => act("undo", () => api.post(`/api/savings/tests/${id}/undo`), `${t.source_alias} is back on its old models.`)}
                >
                  Undo the switch
                </Button>
              </>
            ) : (
              <>
                <p className="small">
                  <Badge tone={REC[r.recommendation].tone}>{REC[r.recommendation].label}</Badge>{" "}
                  {r.recommendation === "switch"
                    ? `${t.candidate_alias} matched ${pct(r.quality)} of ${t.source_alias}'s quality on ${r.scored} real calls, above the ${pct(t.quality_bar)} bar.`
                    : r.recommendation === "keep"
                      ? `${t.candidate_alias} scored ${pct(r.quality)}, below the ${pct(t.quality_bar)} bar. Look at the worse answers below before deciding.`
                      : r.recommendation === "collecting"
                        ? `Posterra recommends a switch after at least 20 judged calls (${r.scored} so far).`
                        : r.recommendation === "no_saving"
                          ? "Quality holds, but the candidate isn't cheaper."
                          : "No calls to this alias have been sampled yet."}
                  {t.message && ` ${t.message}`}
                </p>
                {r.recommendation !== "switch" && (
                  <label className="checks small">
                    <input type="checkbox" checked={anyway} onChange={(e) => setAnyway(e.target.checked)} /> Switch anyway (recorded in the audit log)
                  </label>
                )}
                <Button
                  variant="primary"
                  disabled={busy !== "" || (r.recommendation !== "switch" && !anyway)}
                  onClick={() =>
                    act("apply", () => api.post(`/api/savings/tests/${id}/apply`, { anyway }), `${t.source_alias} now uses ${t.candidate_alias}'s models.`)
                  }
                >
                  Switch {t.source_alias} to {t.candidate_alias}
                </Button>
                <p className="muted small">The old models stay as a fallback alias, and you can undo the switch here.</p>
              </>
            )}
          </Card>

          <Card className="flush" title="Judged calls">
            {t.samples.length === 0 ? (
              <Empty>Nothing yet. Posterra checks for new calls every minute.</Empty>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Call</th>
                      <th>When</th>
                      <th>Verdict</th>
                      <th>Why</th>
                      <th>Cost</th>
                      <th>Latency</th>
                    </tr>
                  </thead>
                  <tbody>
                    {t.samples.map((s) => (
                      <Fragment key={s.id}>
                        <tr onClick={() => setShown(shown === s.id ? null : s.id)} style={{ cursor: "pointer" }}>
                          <td className="mono small">{s.record_id}</td>
                          <td className="small">{when(s.at)}</td>
                          <td>
                            <Badge tone={VERDICT[s.verdict].tone}>{VERDICT[s.verdict].label}</Badge>
                          </td>
                          <td className="small">{s.error || s.reason}</td>
                          <td className="small">
                            {cost(s.cost_current)} → {cost(s.cost_candidate)}
                          </td>
                          <td className="small">
                            {(s.ms_current / 1000).toFixed(1)} → {(s.ms_candidate / 1000).toFixed(1)} s
                          </td>
                        </tr>
                        {shown === s.id && (
                          <tr>
                            <td colSpan={6}>
                              <div className="muted small">Candidate&apos;s answer (the original is in Legal discovery under {s.record_id}):</div>
                              <pre className="mono small" style={{ whiteSpace: "pre-wrap" }}>
                                {s.candidate_answer || "(none)"}
                              </pre>
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
