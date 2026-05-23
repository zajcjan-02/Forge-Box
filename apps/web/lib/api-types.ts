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

export type JobListItem = {
  id: string;
  agent_id: string;
  agent_name: string | null;
  node_id: string;
  node_name: string | null;
  type: string;
  status: string;
  created_at: string;
  completed_at: string | null;
};

export type JobRecord = {
  id: string;
  agent_id: string;
  agent_name: string | null;
  node_id: string;
  node_name: string | null;
  type: string;
  status: string;
  payload: Record<string, unknown>;
  result: Record<string, unknown> | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  dispatched_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
};

export type JobLogRecord = {
  id: string;
  job_id: string;
  level: string;
  message: string;
  created_at: string;
};

export type JobFilters = {
  agentId?: string;
  nodeId?: string;
  status?: string;
  limit?: number;
};
