export type SystemInfo = {
  name: string;
  stage: string;
  version: string;
};

export type NodeRecord = {
  id: string;
  name: string;
  hostname: string | null;
  role: string;
  status: string;
  runtime: string | null;
  is_local: boolean;
  os_name: string | null;
  os_version: string | null;
  architecture: string | null;
  cpu_model: string | null;
  cpu_cores: number | null;
  memory_total_bytes: number | null;
  last_seen_at: string | null;
  created_at: string;
  updated_at: string;
};

export type NodeMetricSnapshot = {
  id: string;
  node_id: string;
  cpu_percent: number;
  memory_total_bytes: number;
  memory_used_bytes: number;
  memory_percent: number;
  disk_total_bytes: number;
  disk_used_bytes: number;
  disk_percent: number;
  uptime_seconds: number | null;
  collected_at: string;
};

export type AgentRecord = {
  id: string;
  node_id: string;
  node_name: string | null;
  name: string;
  version: string;
  status: string;
  last_seen_at: string | null;
  registered_at: string;
  created_at: string;
  updated_at: string;
};

const DEFAULT_API_BASE_URL = "http://localhost:8000";
const DEFAULT_INTERNAL_API_BASE_URL = "http://api:8000";

function getApiBaseUrl(): string {
  return (
    process.env.API_INTERNAL_URL ??
    process.env.NEXT_PUBLIC_API_BASE_URL ??
    DEFAULT_INTERNAL_API_BASE_URL ??
    DEFAULT_API_BASE_URL
  );
}

async function fetchFromApi<T>(path: string): Promise<T | null> {
  const apiBaseUrl = getApiBaseUrl();

  try {
    const response = await fetch(`${apiBaseUrl}${path}`, {
      cache: "no-store",
    });

    if (!response.ok) {
      return null;
    }

    return (await response.json()) as T;
  } catch {
    return null;
  }
}

export async function fetchSystemInfo(): Promise<SystemInfo | null> {
  return fetchFromApi<SystemInfo>("/api/v1/system/info");
}

export async function getNodes(): Promise<NodeRecord[]> {
  return (await fetchFromApi<NodeRecord[]>("/api/v1/nodes")) ?? [];
}

export async function getNode(id: string): Promise<NodeRecord | null> {
  return fetchFromApi<NodeRecord>(`/api/v1/nodes/${id}`);
}

export async function getLatestNodeMetrics(id: string): Promise<NodeMetricSnapshot | null> {
  return fetchFromApi<NodeMetricSnapshot>(`/api/v1/nodes/${id}/metrics/latest`);
}

export async function getRecentNodeMetrics(
  id: string,
  limit = 20,
): Promise<NodeMetricSnapshot[]> {
  return (await fetchFromApi<NodeMetricSnapshot[]>(`/api/v1/nodes/${id}/metrics?limit=${limit}`)) ?? [];
}

export async function getAgents(): Promise<AgentRecord[]> {
  return (await fetchFromApi<AgentRecord[]>("/api/v1/agents")) ?? [];
}

export async function getAgent(id: string): Promise<AgentRecord | null> {
  return fetchFromApi<AgentRecord>(`/api/v1/agents/${id}`);
}
