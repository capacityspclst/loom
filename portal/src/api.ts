// Calls to the Platform API. The browser is already signed in through Loom
// (oauth2-proxy), which adds the person's token to every request.

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await res.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!res.ok) {
    const detail = (data as { detail?: unknown } | null)?.detail;
    let message = typeof detail === "string" ? detail : "";
    if (!message && Array.isArray(detail)) message = detail.map((d) => d?.msg).filter(Boolean).join(". ");
    if (!message) message = res.status === 401 ? "Your sign-in has expired. Reload the page." : `Request failed (${res.status}).`;
    throw new ApiError(res.status, message);
  }
  return data as T;
}

export const api = {
  get: <T>(path: string) => call<T>("GET", path),
  post: <T>(path: string, body?: unknown) => call<T>("POST", path, body ?? {}),
  put: <T>(path: string, body: unknown) => call<T>("PUT", path, body),
  patch: <T>(path: string, body: unknown) => call<T>("PATCH", path, body),
  del: <T>(path: string) => call<T>("DELETE", path),
};

// ---- types (mirroring the Platform API)
export interface Me {
  username: string;
  name: string;
  roles: string[];
  is_admin: boolean;
  studio_url: string;
  gateway_url: string;
  version: string;
}

export interface ModelEntry {
  id: string;
  source: string;
  served_name: string;
  type: "chat" | "embedding";
  status: string;
  status_detail: string;
  settings: Record<string, unknown>;
  used_by: string[];
  present_on_server?: boolean;
  live?: {
    size_bytes?: number;
    loaded?: boolean;
    memory_bytes?: number;
    gpu_memory_bytes?: number;
    max_model_len?: number;
    kv_cache_used_pct?: number | null;
    requests_running?: number | null;
  };
}

export interface ModelServer {
  id: string;
  name: string;
  kind: "ollama" | "openai" | "vllm-managed";
  url: string;
  reachable: boolean;
  error: string;
  version: string;
  models: ModelEntry[];
  untracked: string[];
}

export interface AliasEntry {
  name: string;
  type: "chat" | "embedding";
  description: string;
  models: { id: string; name: string; server: string; status: string }[];
  fallbacks: string[];
  live_deployments: number;
}

export interface AgentKey {
  flow_id: string;
  agent: string;
  owner: string;
  workspace: string;
  status: string;
  key_alias: string;
  models: string[];
  tokens_used: number;
  token_budget: number;
  budget_duration: string;
  budget_resets_at: string | null;
  tpm_limit: number;
  rpm_limit: number;
  blocked: boolean;
  published_at: string;
}

export interface SpendRow {
  at: string;
  alias: string;
  model: string;
  key_alias: string | null;
  tokens: number;
  status: string;
  api_base: string;
}

export interface UserEntry {
  id: string;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  enabled: boolean;
  federated: boolean;
  roles: string[];
  workspaces: string[];
}

export interface HealthData {
  components: { name: string; kind: string; status: string; detail: string; latency_ms: number | null }[];
  workloads: { component: string; name: string; ready: number; desired: number; image: string; version: string }[];
  nodes: {
    name: string;
    ready: boolean;
    arch: string;
    os: string;
    kubelet: string;
    cpu_cores: number;
    cpu_used_cores: number | null;
    memory_bytes: number;
    memory_used_bytes: number | null;
    gpus: number;
  }[];
  pods: {
    name: string;
    component: string;
    phase: string;
    ready: boolean;
    restarts: number;
    reason: string;
    memory_bytes: number | null;
  }[];
  kubernetes: { available: boolean; error: string; namespace: string };
}

export interface AuditEntry {
  id: number;
  at: string;
  actor: string;
  action: string;
  target: string;
  outcome: string;
  detail: Record<string, unknown>;
}

// ---- connections (Connector Hub)
export interface ConnectorSetting {
  name: string;
  label: string;
  help: string;
  secret: boolean;
  required: boolean;
  default: string;
  placeholder: string;
  kind: "text" | "url" | "select" | "textarea" | "list";
  options: string[];
  when?: { setting: string; values: string[] };
}

export interface ConnectorAction {
  name: string;
  title: string;
  description: string;
  params: { type: "object"; properties?: Record<string, { type?: string; description?: string; enum?: string[] }>; required?: string[] };
  write: boolean;
}

export interface ConnectorType {
  type: string;
  name: string;
  vendor: string;
  description: string;
  icon: string;
  settings: ConnectorSetting[];
  actions: ConnectorAction[];
  dynamic: boolean;
  docs: string;
}

export interface ConnectionEntry {
  id: string;
  name: string;
  type: string;
  connector: string;
  icon: string;
  description: string;
  settings: Record<string, string>;
  secrets: Record<string, "" | "set" | "reference">;
  secret_refs: Record<string, string>;
  enabled: boolean;
  enabled_actions: string[];
  allow_write: boolean;
  workspaces: string[];
  draft_access: "none" | "read" | "full";
  rate_limit: number;
  actions: ConnectorAction[];
  status: "untested" | "ok" | "failed";
  status_detail: string;
  tested_at: string | null;
  created_by: string;
  updated_at: string;
  mcp_url: string;
  calls_24h?: number;
}

export interface ConnectorCallEntry {
  id: number;
  at: string;
  connection: string;
  action: string;
  write: boolean;
  via: "flow" | "mcp" | "console";
  caller: string;
  agent: string;
  workspace: string;
  outcome: "ok" | "failed" | "denied";
  status_code: number;
  duration_ms: number;
  error: string;
  trace_id: string;
}

export interface EntraStatus {
  configured: boolean;
  alias: string;
  enabled?: boolean;
  display_name?: string;
  tenant_id?: string;
  client_id?: string;
  group_mappings?: { entra_group_id: string; loom_group: string }[];
  redirect_uri: string;
}
