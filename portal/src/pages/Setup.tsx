// The setup checklist on Home: the few things that turn a fresh install into a
// working platform. Each step checks itself off from live data, so it is never
// out of date. Admins can skip a step that doesn't apply, or hide the list.
import { useEffect, useState } from "react";
import {
  api,
  type EntraStatus,
  type InventoryOverview,
  type Ledger,
  type ObservabilityStatus,
  type PoliciesOverview,
  type ProviderAccount,
  type UserEntry,
} from "../api";
import type { PageId } from "../App";
import { setDemo } from "../demo";
import { Button, useLoad } from "../ui";

const HIDE_KEY = "posterra.setup.hidden";
const SKIP_KEY = "posterra.setup.skipped";
const SHOW_EVENT = "posterra:show-setup";

function read<T>(key: string, fallback: T): T {
  try {
    const v = window.localStorage.getItem(key);
    return v == null ? fallback : (JSON.parse(v) as T);
  } catch {
    return fallback;
  }
}
function write(key: string, value: unknown) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* private window: the choice lasts for this page only */
  }
}

// Called from the account menu to bring a hidden checklist back.
let askedFromMenu = false;
export function showSetup() {
  askedFromMenu = true;
  write(HIDE_KEY, false);
  window.dispatchEvent(new Event(SHOW_EVENT));
}

// The sign-ins the chart creates. Anyone else means the team has been added.
const STARTER_USERS = ["loom-admin", "builder"];

interface Step {
  id: string;
  title: string;
  why: string;
  page: PageId;
  action: string;
  done: boolean | null; // null: still loading, or the check failed
}

const month = () => new Date().toISOString().slice(0, 7);

export function SetupChecklist({ go }: { go: (id: PageId) => void }) {
  const [hidden, setHidden] = useState(() => read(HIDE_KEY, false));
  const [skipped, setSkipped] = useState<string[]>(() => read(SKIP_KEY, []));
  // Opened from the account menu: show it even when every step is settled.
  const [asked, setAsked] = useState(() => askedFromMenu);
  useEffect(() => {
    const show = () => {
      setHidden(false);
      setAsked(true);
    };
    window.addEventListener(SHOW_EVENT, show);
    return () => window.removeEventListener(SHOW_EVENT, show);
  }, []);

  const providers = useLoad(() => api.get<{ accounts: ProviderAccount[] }>("/api/providers"));
  const users = useLoad(() => api.get<{ users: UserEntry[] }>("/api/users"));
  const entra = useLoad(() => api.get<EntraStatus>("/api/identity/entra"));
  const policies = useLoad(() => api.get<PoliciesOverview>("/api/policies"));
  const ledger = useLoad(() => api.get<Ledger>(`/api/ledger?month=${month()}`));
  const inventory = useLoad(() => api.get<InventoryOverview>("/api/inventory"));
  const obs = useLoad(() => api.get<ObservabilityStatus>("/api/observability"));

  const check = <T,>(l: { data: T | null }, f: (d: T) => boolean) => (l.data ? f(l.data) : null);
  const steps: Step[] = [
    {
      id: "models",
      title: "Connect a frontier model",
      why: "Add Anthropic, OpenAI, Azure OpenAI or another provider next to the local models, behind the same aliases.",
      page: "models",
      action: "Connect a provider",
      done: check(providers, (d) => d.accounts.length > 0),
    },
    {
      id: "signin",
      title: "Let people sign in with Microsoft",
      why: "Connect Entra ID so people use their work account and their groups decide what they can do.",
      page: "connections",
      action: "Set up Entra ID",
      done: check(entra, (d) => !!d.enabled),
    },
    {
      id: "team",
      title: "Add your team",
      why: "Give builders, reviewers and other admins their own sign-in and roles.",
      page: "users",
      action: "Add people",
      done: check(users, (d) => d.users.some((u) => !STARTER_USERS.includes(u.username))),
    },
    {
      id: "policy",
      title: "Turn on a policy",
      why: "Start from a template, such as no personal data to cloud models, and replay it on past calls first.",
      page: "policies",
      action: "Choose a policy",
      done: check(policies, (d) => d.policies.some((p) => p.mode === "enforce" || p.mode === "monitor")),
    },
    {
      id: "costs",
      title: "Add your cost centres",
      why: "Charge AI spend back to the teams that use it, from the first day.",
      page: "ledger",
      action: "Add cost centres",
      done: check(ledger, (d) => d.cost_centres.length > 0),
    },
    {
      id: "agent",
      title: "Publish a first agent",
      why: "Build one in Studio from a template. Publishing gives it its own key, budget and owner.",
      page: "studio",
      action: "Open Studio",
      done: check(inventory, (d) => d.agents.some((a) => a.kind === "studio" && a.state !== "retired")),
    },
    {
      id: "alerts",
      title: "Send alerts where people look",
      why: "Route alerts to Teams, PagerDuty, ServiceNow or your monitoring tool.",
      page: "observability",
      action: "Add a destination",
      done: check(obs, (d) => d.destinations.some((x) => x.enabled)),
    },
  ];

  const settled = steps.filter((s) => s.done || skipped.includes(s.id)).length;
  const loading = steps.every((s) => s.done === null);
  if (hidden || loading || (settled === steps.length && !asked)) return null;

  const skip = (id: string) => {
    const next = skipped.includes(id) ? skipped.filter((x) => x !== id) : [...skipped, id];
    setSkipped(next);
    write(SKIP_KEY, next);
  };
  const next = steps.find((s) => !s.done && !skipped.includes(s.id));

  return (
    <section className="card setup" aria-label="Set up Posterra">
      <div className="setup-head">
        <div>
          <h2>Get Posterra ready for your organisation</h2>
          <p className="muted small">
            {settled === steps.length
              ? "All set. Skipped steps stay here if you want to come back to them."
              : `${settled} of ${steps.length} done. Each step ticks itself off when it's set up.`}{" "}
            Want to look around first?{" "}
            <button className="link-btn" onClick={() => setDemo(true)}>
              Show demo data
            </button>
          </p>
        </div>
        <button
          className="link-btn"
          onClick={() => {
            setHidden(true);
            write(HIDE_KEY, true);
          }}
        >
          Hide
        </button>
      </div>
      <div className="setup-bar" role="progressbar" aria-valuemin={0} aria-valuemax={steps.length} aria-valuenow={settled}>
        <span style={{ width: `${(100 * settled) / steps.length}%` }} />
      </div>
      {next && (
        <div className="setup-next-card">
          <div className="setup-text">
            <div className="small muted">Next step</div>
            <div className="setup-next-title">{next.title}</div>
            <div className="muted small">{next.why}</div>
          </div>
          <div className="setup-actions">
            <button className="link-btn muted" onClick={() => skip(next.id)}>
              Skip
            </button>
            <Button variant="primary" onClick={() => go(next.page)}>
              {next.action}
            </Button>
          </div>
        </div>
      )}
      <ol className="setup-steps">
        {steps.map((s) => {
          const isSkipped = !s.done && skipped.includes(s.id);
          const state = s.done ? "done" : isSkipped ? "skipped" : s === next ? "next" : "todo";
          return (
            <li key={s.id} className={`setup-step setup-${state}`}>
              <button className="setup-link" onClick={() => go(s.page)} title={s.why}>
                <span className="setup-mark" aria-hidden="true">
                  {s.done ? (
                    <svg viewBox="0 0 24 24">
                      <path d="M5 12.5l4.5 4.5L19 7.5" />
                    </svg>
                  ) : null}
                </span>
                <span className="setup-title">
                  {s.title}
                  {s.done && <span className="sr-only"> (done)</span>}
                </span>
              </button>
              {isSkipped && (
                <button className="link-btn muted" onClick={() => skip(s.id)} aria-label={`Undo skipping ${s.title}`}>
                  Undo skip
                </button>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
