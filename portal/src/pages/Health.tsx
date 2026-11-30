import { api, type HealthData } from "../api";
import { Alert, Badge, bytes, Button, Card, Empty, Meter, PageHeader, statusTone, useLoad } from "../ui";

export default function Health() {
  const { data, error, reload, loading } = useLoad(() => api.get<HealthData>("/api/health"), [], 15000);
  const down = data?.components.filter((c) => c.status !== "up") ?? [];
  const notReady = data?.workloads.filter((w) => w.ready < w.desired) ?? [];

  return (
    <>
      <PageHeader
        title="Health"
        lead="Every part of Loom at a glance. This page refreshes every 15 seconds."
        actions={<Button onClick={reload}>Refresh</Button>}
      />
      <Alert>{error}</Alert>
      {data && (down.length > 0 || notReady.length > 0) && (
        <Alert tone="bad">
          {down.length > 0 && <>Not answering: {down.map((c) => c.name).join(", ")}. </>}
          {notReady.length > 0 && <>Starting or failing: {notReady.map((w) => w.component).join(", ")}.</>}
        </Alert>
      )}
      {data && down.length === 0 && notReady.length === 0 && <Alert tone="ok">Everything is running.</Alert>}

      <div className="grid grid-2">
        <Card title="Services">
          {!data && loading && <Empty>Checking services…</Empty>}
          {data && (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Service</th>
                    <th>Status</th>
                    <th>Response</th>
                  </tr>
                </thead>
                <tbody>
                  {data.components.map((c) => (
                    <tr key={c.name}>
                      <td>
                        {c.name}
                        {c.detail && <div className="muted small">{c.detail}</div>}
                      </td>
                      <td>
                        <Badge tone={statusTone(c.status)}>{c.status === "up" ? "Up" : "Down"}</Badge>
                      </td>
                      <td className="num">{c.latency_ms != null ? `${c.latency_ms} ms` : ""}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card title="Machine">
          {data && !data.kubernetes.available && <Empty>Running outside Kubernetes, so machine details aren't available.</Empty>}
          {data?.nodes.map((n) => (
            <div key={n.name} className="stack" style={{ gap: 10 }}>
              <div className="row spread">
                <strong>{n.name}</strong>
                <Badge tone={n.ready ? "ok" : "bad"}>{n.ready ? "Ready" : "Not ready"}</Badge>
              </div>
              <div className="muted small">
                {n.os} · {n.arch} · Kubernetes {n.kubelet}
                {n.gpus > 0 && ` · ${n.gpus} GPU`}
              </div>
              <div>
                <div className="small muted">Memory (on a DGX Spark this is shared with the GPU)</div>
                <Meter value={n.memory_used_bytes} max={n.memory_bytes} label={`${bytes(n.memory_used_bytes)} of ${bytes(n.memory_bytes)}`} />
              </div>
              <div>
                <div className="small muted">CPU</div>
                <Meter value={n.cpu_used_cores} max={n.cpu_cores} label={n.cpu_used_cores != null ? `${n.cpu_used_cores} of ${n.cpu_cores} cores` : undefined} />
              </div>
            </div>
          ))}
          {data?.kubernetes.error && <Alert>{data.kubernetes.error}</Alert>}
        </Card>
      </div>

      {data && data.workloads.length > 0 && (
        <Card title="Components" className="flush" >
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Component</th>
                  <th>Ready</th>
                  <th>Version</th>
                  <th>Memory</th>
                  <th>Restarts</th>
                </tr>
              </thead>
              <tbody>
                {data.workloads.map((w) => {
                  const pods = data.pods.filter((p) => p.component === w.component);
                  const mem = pods.reduce((a, p) => a + (p.memory_bytes ?? 0), 0);
                  const restarts = pods.reduce((a, p) => a + p.restarts, 0);
                  const reason = pods.find((p) => p.reason)?.reason;
                  return (
                    <tr key={w.name}>
                      <td>
                        {w.component}
                        {reason && <div className="small" style={{ color: "hsl(var(--destructive))" }}>{reason}</div>}
                      </td>
                      <td>
                        <Badge tone={w.ready >= w.desired ? (w.desired === 0 ? "muted" : "ok") : "warn"}>
                          {w.ready}/{w.desired}
                        </Badge>
                      </td>
                      <td className="mono">{w.version}</td>
                      <td className="num">{mem ? bytes(mem) : ""}</td>
                      <td className="num">{restarts || ""}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </>
  );
}
