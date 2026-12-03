// Budgets: monthly AI budgets for cost centres, use cases, workspaces, keys or
// card vendors, the month-end forecast, and days of unusual spend. Posterra
// checks every hour and alerts through the Observability destinations.
import { useState } from "react";
import { api, type BudgetRow, type BudgetScope, type FinOpsOverview, type Ledger, type ValueOverview } from "../api";
import type { PageId } from "../App";
import { Alert, Badge, Button, Card, Empty, Field, Modal, PageHeader, useLoad, usd } from "../ui";
import { BarList, SERIES, STATUS, money } from "../charts";

const STATUS_BADGE: Record<BudgetRow["status"], { tone: "ok" | "warn" | "bad" | "info"; label: string }> = {
  ok: { tone: "ok", label: "On track" },
  near: { tone: "warn", label: "Near the limit" },
  will_exceed: { tone: "warn", label: "Will run over" },
  over: { tone: "bad", label: "Over budget" },
};

function months(): string[] {
  const d = new Date();
  return Array.from({ length: 12 }, (_, i) => new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() - i, 1)).toISOString().slice(0, 7));
}

function monthName(key: string) {
  const [y, m] = key.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString(undefined, { month: "long", year: "numeric", timeZone: "UTC" });
}

function BudgetBar({ b }: { b: BudgetRow }) {
  const max = Math.max(b.monthly_usd, b.forecast_usd, b.spent_usd) || 1;
  const spent = (100 * b.spent_usd) / max;
  const fc = (100 * b.forecast_usd) / max;
  const limit = (100 * b.monthly_usd) / max;
  const tone = b.status === "over" ? STATUS.bad : b.status === "ok" ? STATUS.ok : STATUS.warn;
  return (
    <div className="budget-bar" role="img" aria-label={`${usd(b.spent_usd)} spent and ${usd(b.forecast_usd)} forecast of a ${usd(b.monthly_usd)} budget`}>
      <div className="budget-forecast" style={{ width: `${fc}%`, background: tone }} />
      <div className="budget-spent" style={{ width: `${spent}%`, background: tone }} />
      <div className="budget-limit" style={{ left: `${limit}%` }} />
    </div>
  );
}

export default function FinOps({ go }: { go: (id: PageId) => void }) {
  const [month, setMonth] = useState(months()[0]);
  const data = useLoad(() => api.get<FinOpsOverview>(`/api/finops?month=${month}`), [month], 120000);
  const [dialog, setDialog] = useState<{ b?: BudgetRow; scope?: BudgetScope; target?: string } | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const d = data.data;
  const current = month === months()[0];
  const checkNow = async () => {
    setBusy(true);
    try {
      const r = await api.post<{ alerts: unknown[] }>("/api/finops/check");
      setNote(r.alerts.length ? `Sent ${r.alerts.length} alert${r.alerts.length === 1 ? "" : "s"}.` : "Nothing new to alert on.");
      data.reload();
    } catch (e) {
      setNote((e as Error).message);
    }
    setBusy(false);
  };

  return (
    <div className="stack">
      <PageHeader
        title="Budgets"
        lead="Monthly AI budgets for teams, use cases, workspaces, keys or card vendors, with a forecast to the month end. Posterra checks every hour and alerts your Observability destinations (Teams, ServiceNow, PagerDuty) when a budget crosses a threshold, is on course to run over, or spend jumps on a day."
        actions={
          <>
            <select value={month} onChange={(e) => setMonth(e.target.value)} style={{ width: "auto" }} aria-label="Month">
              {months().map((m) => (
                <option key={m} value={m}>
                  {monthName(m)}
                </option>
              ))}
            </select>
            {current && (
              <Button onClick={checkNow} disabled={busy || !d}>
                {busy ? "Checking…" : "Check now"}
              </Button>
            )}
            <Button variant="primary" onClick={() => setDialog({})} disabled={!d}>
              Add budget
            </Button>
          </>
        }
      />
      <Alert>{data.error}</Alert>
      {note && <Alert tone="info">{note}</Alert>}

      {d && (
        <div className="grid grid-4">
          <Card className="kpi">
            <div className="kpi-label">{current ? "Spent so far" : `Spent in ${monthName(d.month)}`}</div>
            <div className="kpi-value num">{usd(d.forecast.month_to_date_usd)}</div>
            <div className="muted small">{current ? `${Math.round(d.forecast.elapsed * 100)}% of the month gone` : "The whole month"}</div>
          </Card>
          <Card className="kpi">
            <div className="kpi-label">Forecast for the month</div>
            <div className="kpi-value num">{usd(d.forecast.forecast_usd)}</div>
            <div className="muted small">{current ? `${d.forecast.days_left} days left, at the rate so far` : "Final"}</div>
          </Card>
          <Card className="kpi">
            <div className="kpi-label">Budgets at risk</div>
            <div className="kpi-value num">{d.totals.at_risk}</div>
            <div className="muted small">
              of {d.budgets.length} budget{d.budgets.length === 1 ? "" : "s"}, over or on course to be
            </div>
          </Card>
          <Card className="kpi">
            <div className="kpi-label">Unusual days, last week</div>
            <div className="kpi-value num">{current ? d.anomalies.length : "–"}</div>
            <div className="muted small">Spend at least double its usual day</div>
          </Card>
        </div>
      )}

      {d && (
        <Card className="flush" title="Budgets">
          {d.budgets.length === 0 ? (
            <Empty>No budgets yet. Add one for all AI spend, a cost centre, a use case, or a workspace, key or card vendor.</Empty>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Budget</th>
                    <th style={{ width: "32%" }}>Spent and forecast</th>
                    <th className="num">Spent</th>
                    <th className="num">Forecast</th>
                    <th className="num">Budget</th>
                    <th>Status</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {d.budgets.map((b) => (
                    <tr key={b.id}>
                      <td>
                        <strong>{b.name}</strong>
                        <div className="muted small">{[b.target_name !== b.name ? b.target_name : "", b.owner].filter(Boolean).join(" · ")}</div>
                      </td>
                      <td>
                        <BudgetBar b={b} />
                      </td>
                      <td className="num">{usd(b.spent_usd)}</td>
                      <td className="num">{usd(b.forecast_usd)}</td>
                      <td className="num">{usd(b.monthly_usd)}</td>
                      <td>
                        <Badge tone={STATUS_BADGE[b.status].tone}>{STATUS_BADGE[b.status].label}</Badge>
                      </td>
                      <td className="actions-cell">
                        <button className="link-btn" onClick={() => setDialog({ b })}>
                          Edit
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {d && (
        <div className="dash dash-2-1">
          <Card title="Unusual spend, last 7 days">
            {!current ? (
              <Empty>Unusual days are shown for the current month.</Empty>
            ) : d.anomalies.length === 0 ? (
              <Empty>Nothing unusual. A day is flagged when it is at least double its usual spend and {usd(d.min_anomaly_usd)} more.</Empty>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Day</th>
                      <th>What</th>
                      <th className="num">Spent</th>
                      <th className="num">Usual day</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {d.anomalies.map((a) => (
                      <tr key={`${a.day}:${a.match}:${a.value}`}>
                        <td style={{ whiteSpace: "nowrap" }}>{a.day}</td>
                        <td>
                          <span className="muted small">{a.match_name}</span> <strong>{a.value}</strong>
                        </td>
                        <td className="num">
                          {usd(a.spent_usd)} {a.times != null && <Badge tone="warn">{a.times}×</Badge>}
                        </td>
                        <td className="num">{usd(a.usual_usd)}</td>
                        <td className="actions-cell">
                          <button className="link-btn" onClick={() => setDialog({ scope: a.match, target: a.value })}>
                            Set a budget…
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
          <Card title="This month by kind">
            <BarList
              label="Spend so far this month by kind"
              format={money}
              items={[
                { label: "Gateway", value: d.by_category.gateway, color: SERIES[0] },
                { label: "Outside Posterra", value: d.by_category.outside, color: SERIES[1] },
                { label: "Local GPU", value: d.by_category.gpu, color: SERIES[2] },
                { label: "Seats", value: d.by_category.seats, color: SERIES[3] },
                { label: "Cards and expenses", value: d.by_category.expenses ?? 0, color: SERIES[4] },
              ].filter((x) => x.value > 0)}
            />
            <p className="muted small" style={{ marginBottom: 0 }}>
              Cheaper models that pass a quality test are on{" "}
              <button className="link-btn" onClick={() => go("savings")}>
                Savings
              </button>
              . Alerts go to the destinations on{" "}
              <button className="link-btn" onClick={() => go("observability")}>
                Observability
              </button>
              .
            </p>
          </Card>
        </div>
      )}

      {dialog && d && (
        <BudgetDialog
          data={d}
          month={month}
          b={dialog.b}
          scope={dialog.scope}
          target={dialog.target}
          onClose={() => setDialog(null)}
          onDone={() => {
            setDialog(null);
            data.reload();
          }}
        />
      )}
    </div>
  );
}

function BudgetDialog({
  data,
  month,
  b,
  scope,
  target,
  onClose,
  onDone,
}: {
  data: FinOpsOverview;
  month: string;
  b?: BudgetRow;
  scope?: BudgetScope;
  target?: string;
  onClose: () => void;
  onDone: () => void;
}) {
  const [f, setF] = useState({
    name: b?.name ?? "",
    scope: (b?.scope ?? scope ?? "cost_centre") as BudgetScope,
    target: b?.target ?? target ?? "",
    monthly_usd: String(b?.monthly_usd ?? ""),
    thresholds: (b?.thresholds ?? [0.8, 1]).map((t) => Math.round(t * 100)).join(", "),
    alert_on_forecast: b?.alert_on_forecast ?? true,
    owner: b?.owner ?? "",
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [removing, setRemoving] = useState(false);
  const ledger = useLoad(() => (f.scope === "cost_centre" ? api.get<Ledger>(`/api/ledger?month=${month}`) : Promise.resolve(null)), [f.scope]);
  const value = useLoad(() => (f.scope === "use_case" ? api.get<ValueOverview>(`/api/value?month=${month}`) : Promise.resolve(null)), [f.scope]);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const save = async () => {
    setBusy(true);
    setError("");
    const body = {
      ...f,
      monthly_usd: Number(f.monthly_usd),
      thresholds: f.thresholds
        .split(/[,\s]+/)
        .filter(Boolean)
        .map((x) => Number(x) / 100),
    };
    try {
      if (b) await api.put(`/api/finops/budgets/${b.id}`, body);
      else await api.post("/api/finops/budgets", body);
      onDone();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };
  const ready = Number(f.monthly_usd) > 0 && (f.scope === "total" || f.target.trim());
  return (
    <Modal
      title={b ? `Edit ${b.name}` : "Add a budget"}
      onClose={onClose}
      footer={
        <>
          {b &&
            (removing ? (
              <Button variant="danger" onClick={() => api.del(`/api/finops/budgets/${b.id}`).then(onDone)}>
                Remove budget
              </Button>
            ) : (
              <Button onClick={() => setRemoving(true)}>Remove…</Button>
            ))}
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={busy || !ready} onClick={save}>
            {busy ? "Saving…" : "Save"}
          </Button>
        </>
      }
    >
      <Alert>{error}</Alert>
      <Field label="Budget for">
        <select value={f.scope} onChange={(e) => setF({ ...f, scope: e.target.value as BudgetScope, target: "" })}>
          {(Object.keys(data.scopes) as BudgetScope[]).map((s) => (
            <option key={s} value={s}>
              {data.scopes[s]}
            </option>
          ))}
        </select>
      </Field>
      {f.scope === "cost_centre" ? (
        <Field label="Cost centre">
          <select value={f.target} onChange={set("target")}>
            <option value="">Choose…</option>
            {(ledger.data?.cost_centres ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </Field>
      ) : f.scope === "use_case" ? (
        <Field label="Use case">
          <select value={f.target} onChange={set("target")}>
            <option value="">Choose…</option>
            {(value.data?.use_cases ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </Field>
      ) : f.scope !== "total" ? (
        <Field label="Which" hint="An exact value or a wildcard, like sales-*.">
          <input value={f.target} onChange={set("target")} />
        </Field>
      ) : null}
      <Field label="Name" hint="Optional. Shown on alerts.">
        <input value={f.name} onChange={set("name")} />
      </Field>
      <div className="grid grid-2">
        <Field label="Monthly budget, $">
          <input type="number" min={1} value={f.monthly_usd} onChange={set("monthly_usd")} />
        </Field>
        <Field label="Alert at (% of budget)" hint="Comma-separated, like 80, 100.">
          <input value={f.thresholds} onChange={set("thresholds")} />
        </Field>
      </div>
      <Field label="Owner" hint="Who answers for this spend.">
        <input value={f.owner} onChange={set("owner")} />
      </Field>
      <label className="small row" style={{ gap: 6 }}>
        <input type="checkbox" checked={f.alert_on_forecast} onChange={(e) => setF({ ...f, alert_on_forecast: e.target.checked })} /> Also alert when the
        month-end forecast goes over the budget
      </label>
    </Modal>
  );
}
