import { buildQueryString, fetchCollection, fetchResource, postJson, sendResource } from "./api-client";
import type {
  AgentRecord,
  JobFilters,
  JobListItem,
  JobLogRecord,
  JobRecord,
  NodeMetricSnapshot,
  NodeRecord,
  SystemInfo,
} from "./api-types";

export type {
  AgentRecord,
  JobFilters,
  JobListItem,
  JobLogRecord,
  JobRecord,
  NodeMetricSnapshot,
  NodeRecord,
  SystemInfo,
} from "./api-types";

export async function fetchSystemInfo(): Promise<SystemInfo | null> {
  return fetchResource<SystemInfo>("/api/v1/system/info");
}

export async function getNodes(): Promise<NodeRecord[]> {
  return fetchCollection<NodeRecord>("/api/v1/nodes");
}

export async function getNode(id: string): Promise<NodeRecord | null> {
  return fetchResource<NodeRecord>(`/api/v1/nodes/${id}`);
}

export async function getLatestNodeMetrics(id: string): Promise<NodeMetricSnapshot | null> {
  return fetchResource<NodeMetricSnapshot>(`/api/v1/nodes/${id}/metrics/latest`);
}

export async function getRecentNodeMetrics(
  id: string,
  limit = 20,
): Promise<NodeMetricSnapshot[]> {
  return fetchCollection<NodeMetricSnapshot>(`/api/v1/nodes/${id}/metrics?limit=${limit}`);
}

export async function getAgents(): Promise<AgentRecord[]> {
  return fetchCollection<AgentRecord>("/api/v1/agents");
}

export async function getAgent(id: string): Promise<AgentRecord | null> {
  return fetchResource<AgentRecord>(`/api/v1/agents/${id}`);
}

export async function getJobs(filters?: JobFilters): Promise<JobListItem[]> {
  const suffix = buildQueryString({
    agent_id: filters?.agentId,
    node_id: filters?.nodeId,
    status: filters?.status,
    limit: filters?.limit,
  });
  return fetchCollection<JobListItem>(`/api/v1/jobs${suffix}`);
}

export async function getJob(id: string): Promise<JobRecord | null> {
  return fetchResource<JobRecord>(`/api/v1/jobs/${id}`);
}

export async function getJobLogs(id: string): Promise<JobLogRecord[]> {
  return fetchCollection<JobLogRecord>(`/api/v1/jobs/${id}/logs`);
}

export async function createJob(
  agentId: string,
  type: string,
  payload: Record<string, unknown> = {},
): Promise<JobRecord | null> {
  return postJson<JobRecord, { agent_id: string; type: string; payload: Record<string, unknown> }>(
    "/api/v1/jobs",
    {
      agent_id: agentId,
      type,
      payload,
    },
  );
}

export async function cancelJob(id: string): Promise<JobRecord | null> {
  return sendResource<JobRecord>(`/api/v1/jobs/${id}/cancel`, "POST");
}
