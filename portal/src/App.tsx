import { type ReactNode, useEffect, useState } from "react";
import { api, type Me } from "./api";
import Activity from "./pages/Activity";
import Connections from "./pages/Connections";
import Discovery from "./pages/Discovery";
import Estate from "./pages/Estate";
import Usage from "./pages/Usage";
import Ledger from "./pages/Ledger";
import Policies from "./pages/Policies";
import Inventory, { MyAgents } from "./pages/Inventory";
import Savings from "./pages/Savings";
import Compliance from "./pages/Compliance";
import Copilot from "./pages/Copilot";
import MyAi, { MyAiPanel } from "./pages/MyAi";
import Gateway from "./pages/Gateway";
import Health from "./pages/Health";
import Models from "./pages/Models";
import Observability from "./pages/Observability";
import Releases from "./pages/Releases";
import Studio from "./pages/Studio";
import Users from "./pages/Users";
import { Alert } from "./ui";

type PageId =
  | "health"
  | "estate"
  | "usage"
  | "ledger"
  | "policies"
  | "inventory"
  | "savings"
  | "compliance"
  | "copilot"
  | "my-ai"
  | "models"
  | "gateway"
  | "studio"
  | "connections"
  | "observability"
  | "users"
  | "activity"
  | "discovery"
  | "releases";

const icon = (d: string) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={d} />
  </svg>
);

const PAGES: { id: PageId; label: string; icon: ReactNode }[] = [
  { id: "health", label: "Health", icon: icon("M3 12h4l3-8 4 16 3-8h4") },
  { id: "copilot", label: "Ask Posterra", icon: icon("M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12zM9 11h.01M12 11h.01M15 11h.01") },
  { id: "estate", label: "AI estate", icon: icon("M3 12a9 9 0 1 0 18 0 9 9 0 0 0-18 0zM12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18M3.5 9h17M3.5 15h17") },
  { id: "usage", label: "AI usage", icon: icon("M4 20V10M10 20V4M16 20v-7M22 20H2") },
  { id: "ledger", label: "AI ledger", icon: icon("M4 4h16v16H4zM4 9h16M9 9v11") },
  { id: "policies", label: "Policies", icon: icon("M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6zM9 12l2 2 4-4") },
  { id: "inventory", label: "Agents", icon: icon("M9 3h6M12 3v3M5 9a3 3 0 0 1 3-3h8a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3zM9.5 12h.01M14.5 12h.01M9 16h6") },
  { id: "savings", label: "Savings", icon: icon("M12 2v20M17 6H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6") },
  {
    id: "compliance",
    label: "Compliance",
    icon: icon("M9 3h6a1 1 0 0 1 1 1v1H8V4a1 1 0 0 1 1-1zM8 5H6a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1h-2M9 13l2 2 4-4"),
  },
  { id: "models", label: "Models", icon: icon("M4 7l8-4 8 4-8 4-8-4zm0 5l8 4 8-4M4 17l8 4 8-4") },
  { id: "gateway", label: "Gateway", icon: icon("M4 6h16M4 12h16M4 18h10M18 15l3 3-3 3") },
  { id: "studio", label: "Studio", icon: icon("M4 5h7v7H4zM13 5h7v4h-7zM13 11h7v8h-7zM4 14h7v5H4z") },
  { id: "connections", label: "Connections", icon: icon("M9 7V3M15 7V3M7 7h10v4a5 5 0 0 1-10 0V7zM12 16v5") },
  { id: "observability", label: "Observability", icon: icon("M3 3v18h18M7 15l4-4 3 3 5-6") },
  { id: "users", label: "Users", icon: icon("M16 19v-1a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v1M9 10a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM22 19v-1a4 4 0 0 0-3-3.9M16 4.1a3 3 0 0 1 0 5.8") },
  { id: "activity", label: "Activity", icon: icon("M12 8v4l3 2M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z") },
  { id: "discovery", label: "Legal discovery", icon: icon("M12 3l8 3v6c0 4.5-3.4 8.4-8 9-4.6-.6-8-4.5-8-9V6l8-3zM10 11a2 2 0 1 0 4 0 2 2 0 0 0-4 0zM13.5 12.5L16 15") },
  { id: "my-ai", label: "My AI", icon: icon("M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21a8 8 0 0 1 16 0") },
  {
    id: "releases",
    label: "Releases",
    icon: icon("M7 7h.01M3 12.6V4a1 1 0 0 1 1-1h8.6a1 1 0 0 1 .7.3l7.4 7.4a1 1 0 0 1 0 1.4l-8.6 8.6a1 1 0 0 1-1.4 0l-7.4-7.4a1 1 0 0 1-.3-.7z"),
  },
];

// Platform admins see everything except legal discovery; compliance officers
// see legal discovery and compliance (and only those, unless they're also admins). Everyone
// who can open the console sees Releases.
function allowed(me: Me | null): PageId[] {
  if (!me) return PAGES.filter((p) => p.id !== "discovery").map((p) => p.id);
  return PAGES.filter((p) =>
    p.id === "releases" || p.id === "my-ai" ? true : p.id === "discovery" ? me.is_compliance : p.id === "compliance" ? me.is_admin || me.is_compliance : me.is_admin,
  ).map((p) => p.id);
}

function pageFromPath(): PageId {
  const p = window.location.pathname.replace(/^\/+/, "").split("/")[0];
  return (PAGES.find((x) => x.id === p)?.id ?? "health") as PageId;
}

function useDarkMode() {
  useEffect(() => {
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const apply = () => document.documentElement.classList.toggle("dark", mq.matches);
    apply();
    mq.addEventListener("change", apply);
    return () => mq.removeEventListener("change", apply);
  }, []);
}

export default function App() {
  useDarkMode();
  const [page, setPage] = useState<PageId>(pageFromPath());
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .get<Me>("/api/me")
      .then(setMe)
      .catch((e) => setError(e.message));
    const onPop = () => setPage(pageFromPath());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const go = (id: PageId) => {
    window.history.pushState({}, "", `/${id}`);
    setPage(id);
  };

  const dark = document.documentElement.classList.contains("dark");

  const pages = allowed(me);
  useEffect(() => {
    if (me && pages.length && !pages.includes(page)) setPage(pages[0]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [me]);

  if (me && !me.is_admin && !me.is_compliance) {
    return (
      <main>
        <h1>Posterra Admin</h1>
        <p className="lead">
          This console is for platform admins. You're signed in as {me.username}. To build agents, open <a href={me.studio_url}>Posterra Studio</a>.
        </p>
        <h2>My AI</h2>
        <MyAiPanel />
        <MyAgents />
      </main>
    );
  }

  return (
    <div className="shell">
      <nav className="sidebar" aria-label="Admin sections">
        <div className="brand">
          <img src={dark ? "/theme/loom-mark-dark.svg" : "/theme/loom-mark.svg"} alt="" />
          <span className="wordmark">posterra</span>
          <span className="brand-sub">Admin</span>
        </div>
        {PAGES.filter((p) => pages.includes(p.id)).map((p) => (
          <button key={p.id} className={`nav-item ${page === p.id ? "active" : ""}`} onClick={() => go(p.id)} aria-current={page === p.id ? "page" : undefined}>
            {p.icon}
            {p.label}
          </button>
        ))}
        {me?.tools && me.tools.length > 0 && (
          <div className="nav-group" aria-label="Tools">
            <div className="nav-group-label">Tools</div>
            {me.tools.map((t) => (
              <a key={t.id} className="nav-item nav-link" href={t.url} target="_blank" rel="noreferrer" title={t.description}>
                <span className="nav-link-name">{t.name}</span>
                <span aria-hidden="true" className="muted">
                  ↗
                </span>
              </a>
            ))}
          </div>
        )}
        <div className="sidebar-foot">
          {me && (
            <>
              <span>
                Signed in as <strong>{me.name || me.username}</strong>
              </span>
              <a href={me.studio_url}>Open Posterra Studio</a>
              <a href="/oauth2/sign_out?rd=/">Sign out</a>
              <button className="version-link small" onClick={() => go("releases")} title="See what's new in each release">
                Posterra {me.version}
              </button>
            </>
          )}
        </div>
      </nav>
      <main>
        <Alert>{error}</Alert>
        {pages.includes(page) && (
          <>
            {page === "health" && <Health />}
            {page === "estate" && <Estate />}
            {page === "usage" && <Usage />}
            {page === "ledger" && <Ledger />}
            {page === "policies" && <Policies />}
            {page === "inventory" && <Inventory />}
            {page === "savings" && <Savings />}
            {page === "compliance" && <Compliance />}
            {page === "copilot" && <Copilot />}
            {page === "my-ai" && <MyAi />}
            {page === "models" && <Models />}
            {page === "gateway" && <Gateway />}
            {page === "studio" && <Studio />}
            {page === "connections" && <Connections />}
            {page === "observability" && <Observability />}
            {page === "users" && <Users me={me} />}
            {page === "activity" && <Activity />}
            {page === "discovery" && <Discovery />}
            {page === "releases" && <Releases />}
          </>
        )}
      </main>
    </div>
  );
}
