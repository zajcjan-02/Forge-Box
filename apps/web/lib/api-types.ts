export type SystemInfo = {
  name: string;
  stage: string;
  version: string;
};

export type NodeSourceRecord = {
  source_type: "local_control_plane" | "registered_agent" | "unknown";
  managed_by_agent: boolean;
  agent_id: string | null;
  agent_name: string | null;
  agent_version: string | null;
  agent_status: "online" | "stale" | "offline" | "unknown";
  agent_last_seen_at: string | null;
};

export type NodeHostInfoRecord = {
  id: string;
  node_id: string;
  host_display_name: string | null;
  environment_hostname: string | null;
  container_hostname: string | null;
  os_name: string | null;
  os_version: string | null;
  kernel_version: string | null;
  architecture: string | null;
  machine: string | null;
  cpu_model: string | null;
  cpu_physical_cores: number | null;
  cpu_logical_cores: number | null;
  memory_total_bytes: number | null;
  environment_type: string | null;
  is_containerized: boolean | null;
  runtime: string | null;
  docker_available: boolean | null;
  docker_version: string | null;
  compose_available: boolean | null;
  compose_version: string | null;
  can_manage_forgebox_deployments: boolean | null;
  metadata: Record<string, unknown>;
  collected_at: string;
};

export type NodeHostInfoEnvelope = {
  host_info: NodeHostInfoRecord | null;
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
  source: NodeSourceRecord;
  host_info_collected: boolean;
  metrics_collected: boolean;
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

export type SecretScopeValue = "global";

export type SecretRecord = {
  id: string;
  name: string;
  scope: SecretScopeValue;
  description: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  last_used_at: string | null;
  deleted_at: string | null;
};

export type SecretCreateInput = {
  name: string;
  description?: string | null;
  value: string;
  scope: SecretScopeValue;
};

export type AuditActorTypeValue = "user" | "agent" | "system" | "anonymous" | "unknown";

export type AuditResourceTypeValue =
  | "node"
  | "agent"
  | "job"
  | "deployment"
  | "gateway_route"
  | "app_template"
  | "backup_policy"
  | "backup_run"
  | "restore_run"
  | "secret"
  | "user"
  | "session"
  | "auth"
  | "system";

export type AuditOutcomeValue =
  | "success"
  | "failure"
  | "denied"
  | "validation_error"
  | "not_found"
  | "conflict"
  | "cancelled"
  | "unknown";

export type AuditSeverityValue = "debug" | "info" | "warning" | "error" | "critical";

export type AuditEventRecord = {
  id: string;
  event_type: string;
  actor_type: string;
  actor_id: string | null;
  actor_display: string | null;
  resource_type: string;
  resource_id: string | null;
  outcome: string;
  severity: string;
  correlation_id: string | null;
  request_id: string | null;
  message: string;
  metadata: Record<string, unknown>;
  ip_address: string | null;
  user_agent: string | null;
  created_at: string;
};

export type AuditEventFilters = {
  eventType?: string;
  actorType?: string;
  actorId?: string;
  resourceType?: string;
  resourceId?: string;
  outcome?: string;
  severity?: string;
  correlationId?: string;
  limit?: number;
};

export type JobListItem = {
  id: string;
  agent_id: string;
  agent_name: string | null;
  node_id: string;
  node_name: string | null;
  deployment_id: string | null;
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
  deployment_id: string | null;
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

export type BackupScopeValue =
  | "deployment_metadata"
  | "deployment_compose_directory"
  | "deployment_named_volumes";

export type BackupTargetTypeValue = "local_agent_filesystem";

export type BackupStatusValue =
  | "pending"
  | "queued"
  | "running"
  | "succeeded"
  | "failed"
  | "cancelled"
  | "verifying"
  | "verified"
  | "verification_failed"
  | "expired"
  | "deleted"
  | "unknown";

export type BackupPolicyRecord = {
  id: string;
  deployment_id: string;
  agent_id: string;
  node_id: string;
  name: string;
  target_type: BackupTargetTypeValue;
  target_config: Record<string, unknown>;
  scopes: BackupScopeValue[];
  enabled: boolean;
  created_at: string;
  updated_at: string;
};

export type BackupRunRecord = {
  id: string;
  policy_id: string;
  deployment_id: string;
  agent_id: string;
  node_id: string;
  job_id: string | null;
  status: BackupStatusValue;
  artifact_name: string;
  artifact_path: string | null;
  size_bytes: number | null;
  checksum_sha256: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  error_message: string | null;
  metadata: Record<string, unknown>;
};

export type BackupEventRecord = {
  id: string;
  backup_run_id: string;
  level: string;
  event_type: string;
  message: string;
  metadata: Record<string, unknown>;
  created_at: string;
};

export type BackupPolicyFilters = {
  deploymentId?: string;
  agentId?: string;
  enabled?: boolean;
  limit?: number;
};

export type BackupRunFilters = {
  policyId?: string;
  deploymentId?: string;
  status?: BackupStatusValue;
  limit?: number;
};

export type BackupPolicyCreateInput = {
  deployment_id: string;
  name: string;
  target_type: BackupTargetTypeValue;
  scopes: BackupScopeValue[];
};

export type BackupPolicyUpdateInput = {
  enabled: boolean;
};

export type BackupRunJobResponse = {
  backup_run: BackupRunRecord;
  job: JobRecord;
};

export type RestoreModeValue = "restore_as_new_deployment";

export type RestoreStatusValue =
  | "pending"
  | "queued"
  | "running"
  | "succeeded"
  | "failed"
  | "cancelled"
  | "validating"
  | "validated"
  | "validation_failed"
  | "starting_restored_deployment"
  | "unknown";

export type RestoreRunRecord = {
  id: string;
  backup_run_id: string;
  source_deployment_id: string;
  target_deployment_id: string | null;
  target_agent_id: string;
  target_node_id: string;
  job_id: string | null;
  mode: RestoreModeValue;
  new_deployment_name: string;
  status: RestoreStatusValue;
  artifact_name: string;
  artifact_path: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  error_message: string | null;
  metadata: Record<string, unknown>;
};

export type RestoreEventRecord = {
  id: string;
  restore_run_id: string;
  level: string;
  event_type: string;
  message: string;
  metadata: Record<string, unknown>;
  created_at: string;
};

export type RestoreRunFilters = {
  backupRunId?: string;
  targetAgentId?: string;
  status?: RestoreStatusValue;
  limit?: number;
};

export type RestoreRunJobResponse = {
  restore_run: RestoreRunRecord;
  job: JobRecord;
};

export type DeploymentRecord = {
  id: string;
  node_id: string;
  agent_id: string;
  name: string;
  runtime: string;
  status: string;
  runtime_deployment_id: string | null;
  working_directory: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  last_seen_at: string | null;
  removed_at: string | null;
};

export type DeploymentEventRecord = {
  id: string;
  deployment_id: string;
  level: string;
  event_type: string;
  message: string;
  metadata: Record<string, unknown>;
  created_at: string;
};

export type DeploymentFilters = {
  agentId?: string;
  nodeId?: string;
  status?: string;
  limit?: number;
};

export type RuntimeCapabilitiesRecord = {
  docker_available: boolean;
  docker_version: string | null;
  compose_available: boolean;
  compose_version: string | null;
  runtime: string;
  can_manage_forgebox_deployments: boolean;
};

export type LatestRuntimeCapabilitiesRecord = {
  job_id: string;
  completed_at: string;
  capabilities: RuntimeCapabilitiesRecord;
};

export type RuntimeJobQueuedResponse = {
  job: JobRecord;
};

export type RuntimeDeploymentJobResponse = {
  deployment: DeploymentRecord;
  job: JobRecord;
};

export type AppTemplatePortRecord = {
  name: string;
  container_port: number;
  host_port: number;
  protocol: string;
};

export type AppTemplateRequirementsRecord = {
  docker: boolean;
  compose: boolean;
  minimum_memory_mb: number;
};

export type AppTemplateParameterType =
  | "string"
  | "number"
  | "boolean"
  | "enum"
  | "hostname_label"
  | "slug"
  | "port_from_safe_range"
  | "secret";

export type AppTemplateParameterRecord = {
  name: string;
  type: AppTemplateParameterType;
  required: boolean;
  description?: string;
  default?: string | number | boolean | null;
  max_length?: number;
  enum_values?: string[];
  generated?: boolean;
  secret_source?: string;
};

export type AppTemplateSecretDefinitionRecord = {
  name: string;
  required: boolean;
  source: "existing_secret_ref";
  description?: string;
};

export type AppTemplateListItem = {
  id: string;
  name: string;
  version: string;
  description: string;
  runtime: string;
  category: string;
  is_builtin: boolean;
  is_deployable: boolean;
};

export type AppTemplateRecord = AppTemplateListItem & {
  requires: AppTemplateRequirementsRecord;
  default_ports: AppTemplatePortRecord[];
  parameters: AppTemplateParameterRecord[];
  secrets: AppTemplateSecretDefinitionRecord[];
};

export type AppTemplateSecretReferenceInput = {
  secret_id: string;
};

export type AppTemplateDeployInput = {
  agent_id: string;
  deployment_name: string;
  parameters?: Record<string, unknown>;
  secrets?: Record<string, AppTemplateSecretReferenceInput>;
};

export type AppTemplateDeployResponse = {
  deployment: DeploymentRecord;
  job: JobRecord;
};

export type GatewayRouteStatus =
  | "pending"
  | "active"
  | "disabled"
  | "failed"
  | "removed"
  | "unknown";

export type GatewayRouteRecord = {
  id: string;
  deployment_id: string;
  node_id: string;
  agent_id: string;
  route_slug: string;
  public_path: string;
  local_url: string;
  upstream_url: string;
  status: GatewayRouteStatus;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  last_applied_at: string | null;
  disabled_at: string | null;
  removed_at: string | null;
};

export type GatewayRouteFilters = {
  deploymentId?: string;
  status?: GatewayRouteStatus;
};

export type GatewayConfigApplyRecord = {
  applied: boolean;
  route_count: number;
  route_ids: string[];
  applied_at: string;
};

export type GatewayHealthRecord = {
  reachable: boolean;
  status: string;
  detail: string | null;
};

export type HealthStatusValue =
  | "healthy"
  | "degraded"
  | "unhealthy"
  | "stale"
  | "check_failed"
  | "unknown";

export type HealthTargetTypeValue =
  | "node"
  | "agent"
  | "deployment"
  | "backup_run"
  | "restore_run"
  | "gateway_route";

export type HealthSourceValue = "agent" | "system" | "deployment" | "unknown";

export type HealthSnapshotRecord = {
  id: string;
  target_type: HealthTargetTypeValue;
  target_id: string;
  status: HealthStatusValue | string;
  summary: string | null;
  observed_at: string;
  created_at: string;
  source: HealthSourceValue | string;
  metadata: Record<string, unknown>;
};

export type AlertRuleSeverityValue = "info" | "warning" | "error" | "critical";

export type AlertRuleTypeValue =
  | "agent_stale"
  | "deployment_not_running"
  | "job_failed"
  | "backup_failed"
  | "restore_failed"
  | "node_cpu_high"
  | "node_memory_high"
  | "node_disk_high";

export type AlertRuleRecord = {
  id: string;
  name: string;
  rule_type: AlertRuleTypeValue | string;
  severity: AlertRuleSeverityValue | string;
  target_type: HealthTargetTypeValue | string;
  target_id: string | null;
  enabled: boolean;
  threshold: Record<string, unknown>;
  cooldown_seconds: number;
  created_by_user_id: string | null;
  created_at: string;
  updated_at: string;
  metadata: Record<string, unknown>;
};

export type IncidentStatusValue =
  | "open"
  | "acknowledged"
  | "resolved"
  | "closed"
  | "muted";

export type IncidentRecord = {
  id: string;
  rule_id: string | null;
  target_type: HealthTargetTypeValue | string;
  target_id: string;
  severity: AlertRuleSeverityValue | string;
  status: IncidentStatusValue | string;
  title: string;
  summary: string | null;
  first_seen_at: string;
  last_seen_at: string;
  acknowledged_at: string | null;
  resolved_at: string | null;
  closed_at: string | null;
  created_at: string;
  updated_at: string;
  metadata: Record<string, unknown>;
};

export type IncidentEventRecord = {
  id: string;
  incident_id: string;
  event_type: string;
  level: AuditSeverityValue | string;
  message: string;
  actor_type: AuditActorTypeValue | string;
  actor_id: string | null;
  created_at: string;
  metadata: Record<string, unknown>;
};

export type HealthSnapshotFilters = {
  targetType?: string;
  targetId?: string;
  status?: string;
  source?: string;
  limit?: number;
};

export type AlertRuleFilters = {
  targetType?: string;
  targetId?: string;
  enabled?: boolean;
  severity?: string;
  ruleType?: string;
  limit?: number;
};

export type IncidentFilters = {
  ruleId?: string;
  targetType?: string;
  targetId?: string;
  status?: string;
  severity?: string;
  limit?: number;
};

export type IncidentActionInput = {
  message?: string;
  metadata?: Record<string, unknown>;
};

export type AlertRuleCreateInput = {
  name: string;
  rule_type: string;
  severity: string;
  target_type: string;
  target_id?: string | null;
  enabled?: boolean;
  threshold?: Record<string, unknown>;
  cooldown_seconds?: number;
  metadata?: Record<string, unknown>;
};

export type AlertRuleUpdateInput = {
  name?: string;
  severity?: string;
  enabled?: boolean;
  threshold?: Record<string, unknown>;
  cooldown_seconds?: number;
  metadata?: Record<string, unknown>;
};
