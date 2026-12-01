import { Fragment, useState } from "react";
import { api, type AuditEntry } from "../api";
import { Alert, Badge, Button, Card, Empty, PageHeader, useLoad, when } from "../ui";

const AREAS: [string, string][] = [
  ["", "Everything"],
  ["models", "Models"],
  ["gateway", "Gateway"],
  ["agents", "Agents"],
  ["users", "Users"],
  ["workspaces", "Workspaces"],
  ["studio", "Studio"],
  ["discovery", "Legal discovery"],
];

function describe(e: AuditEntry): string {
  const verbs: Record<string, string> = {
    "models.pull": "started downloading",
    "models.pull.done": "finished downloading",
    "models.deploy": "deployed",
    "models.register": "added",
    "models.remove": "removed",
    "models.stop": "stopped",
    "models.start": "started",
    "models.retry": "retried",
    "models.server.add": "connected the server",
    "models.server.remove": "disconnected the server",
    "gateway.alias.update": "changed the alias",
    "gateway.alias.delete": "deleted the alias",
    "gateway.alias.test": "tested the alias",
    "gateway.reconcile": "re-applied the gateway settings",
    "gateway.key.update": "changed the limits of",
    "agents.publish": "published",
    "agents.republish": "republished",
    "agents.retire": "retired",
    "users.create": "added the user",
    "users.update": "changed the user",
    "users.delete": "deleted the user",
    "users.reset_password": "reset the password of",
    "workspaces.create": "created the workspace",
    "workspaces.delete": "deleted the workspace",
    "studio.catalog": "changed the approved components in",
    "discovery.search": "ran a legal discovery search",
    "discovery.view": "opened a prompt record",
    "discovery.export": "exported prompt records",
    "discovery.hold.create": "placed a legal hold",
    "discovery.hold.release": "released a legal hold",
    "discovery.denied": "was refused legal discovery access",
    "discovery.retention.purge": "purged expired prompt records",
    "discovery.overview": "opened legal discovery",
    "discovery.facets": "loaded the legal discovery filters",
    "discovery.holds.list": "listed legal holds",
    "discovery.hold.records": "changed the records in a legal hold",
    "discovery.exports.list": "listed discovery exports",
    "discovery.export.verify": "checked a discovery export",
    "discovery.integrity": "checked prompt record integrity",
  };
  return `${e.actor} ${verbs[e.action] ?? e.action} ${e.target}`.trim();
}

export default function Activity() {
  const [area, setArea] = useState("");
  const { data, error, reload } = useLoad(() => api.get<AuditEntry[]>(`/api/audit?limit=200${area ? `&action=${area}` : ""}`), [area]);
  const [open, setOpen] = useState<number | null>(null);
  return (
    <>
      <PageHeader title="Activity" lead="Every change made through Posterra: who did it, when, and whether it worked." actions={<Button onClick={reload}>Refresh</Button>} />
      <Alert>{error}</Alert>
      <div className="tabs">
        {AREAS.map(([id, label]) => (
          <button key={id} className={`tab ${area === id ? "active" : ""}`} onClick={() => setArea(id)}>
            {label}
          </button>
        ))}
      </div>
      <Card className="flush">
        {data && data.length === 0 && <Empty>Nothing here yet.</Empty>}
        {data && data.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>When</th>
                  <th>What happened</th>
                  <th>Result</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.map((e) => (
                  <Fragment key={e.id}>
                    <tr>
                      <td className="small" title={new Date(e.at).toLocaleString()}>
                        {when(e.at)}
                      </td>
                      <td>{describe(e)}</td>
                      <td>
                        <Badge tone={e.outcome === "ok" ? "ok" : "bad"}>{e.outcome === "ok" ? "Done" : "Failed"}</Badge>
                      </td>
                      <td className="actions-cell">
                        {Object.keys(e.detail || {}).length > 0 && (
                          <Button variant="ghost" onClick={() => setOpen(open === e.id ? null : e.id)}>
                            {open === e.id ? "Hide details" : "Details"}
                          </Button>
                        )}
                      </td>
                    </tr>
                    {open === e.id && (
                      <tr>
                        <td colSpan={4}>
                          <pre className="secret small" style={{ margin: 0, whiteSpace: "pre-wrap" }}>
                            {JSON.stringify(e.detail, null, 2)}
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
  );
}
