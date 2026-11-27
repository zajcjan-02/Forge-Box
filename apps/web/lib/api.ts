import {
  type ApiRequestResult,
  buildQueryString,
  fetchCollection,
  fetchResource,
  postJson,
  requestJson,
  sendResource,
} from "./api-client";
import type {
  AgentRecord,
  AuditActorTypeValue,
  AuditEventFilters,
  AuditEventRecord,
  AuditOutcomeValue,
  AuditResourceTypeValue,
  AuditSeverityValue,
  AppTemplateDeployInput,
  AppTemplateDeployResponse,
  AppTemplateListItem,
  AppTemplateParameterRecord,
  AppTemplateRecord,
  AppTemplateSecretDefinitionRecord,
  AppTemplateSecretReferenceInput,
  BackupEventRecord,
  BackupPolicyCreateInput,
  BackupPolicyFilters,
  BackupPolicyRecord,
  BackupPolicyUpdateInput,
  BackupRunFilters,
  BackupRunJobResponse,
  BackupRunRecord,
  DeploymentEventRecord,
  DeploymentFilters,
  DeploymentRecord,
  GatewayConfigApplyRecord,
  GatewayHealthRecord,
  GatewayRouteFilters,
  GatewayRouteRecord,
  HealthSnapshotFilters,
  HealthSnapshotRecord,
  IncidentActionInput,
  IncidentEventRecord,
  IncidentFilters,
  IncidentRecord,
  JobFilters,
  JobListItem,
  JobLogRecord,
  JobRecord,
  LatestRuntimeCapabilitiesRecord,
  NodeHostInfoEnvelope,
  NodeHostInfoRecord,
  NodeMetricSnapshot,
  NodeRecord,
  RestoreEventRecord,
  RestoreRunFilters,
  RestoreRunJobResponse,
  RestoreRunRecord,
  RuntimeDeploymentJobResponse,
  RuntimeJobQueuedResponse,
  AlertRuleCreateInput,
  AlertRuleFilters,
  AlertRuleRecord,
  AlertRuleUpdateInput,
  SecretCreateInput,
  SecretRecord,
  SecretScopeValue,
  SystemInfo,
} from "./api-types";

export type {
  AgentRecord,
  AuditActorTypeValue,
  AuditEventFilters,
  AuditEventRecord,
  AuditOutcomeValue,
  AuditResourceTypeValue,
  AuditSeverityValue,
  AppTemplateDeployInput,
  AppTemplateDeployResponse,
  AppTemplateListItem,
  AppTemplateParameterRecord,
  AppTemplateRecord,
  AppTemplateSecretDefinitionRecord,
  AppTemplateSecretReferenceInput,
  BackupEventRecord,
  BackupPolicyCreateInput,
  BackupPolicyFilters,
  BackupPolicyRecord,
  BackupPolicyUpdateInput,
  BackupRunFilters,
  BackupRunJobResponse,
  BackupRunRecord,
  DeploymentEventRecord,
  DeploymentFilters,
  DeploymentRecord,
  GatewayConfigApplyRecord,
  GatewayHealthRecord,
  GatewayRouteFilters,
  GatewayRouteRecord,
  HealthSnapshotFilters,
  HealthSnapshotRecord,
  IncidentActionInput,
  IncidentEventRecord,
  IncidentFilters,
  IncidentRecord,
  JobFilters,
  JobListItem,
  JobLogRecord,
  JobRecord,
  LatestRuntimeCapabilitiesRecord,
  NodeHostInfoRecord,
  NodeMetricSnapshot,
  NodeRecord,
  RestoreEventRecord,
  RestoreRunFilters,
  RestoreRunJobResponse,
  RestoreRunRecord,
  RuntimeDeploymentJobResponse,
  RuntimeJobQueuedResponse,
  AlertRuleCreateInput,
  AlertRuleFilters,
  AlertRuleRecord,
  AlertRuleUpdateInput,
  SecretCreateInput,
  SecretRecord,
  SecretScopeValue,
  SystemInfo,
} from "./api-types";
export type { ApiRequestResult } from "./api-client";

export async function fetchSystemInfo(): Promise<SystemInfo | null> {
  return fetchResource<SystemInfo>("/api/v1/system/info");
}

export async function getNodes(): Promise<NodeRecord[]> {
  return fetchCollection<NodeRecord>("/api/v1/nodes");
}

export async function getNode(id: string): Promise<NodeRecord | null> {
  return fetchResource<NodeRecord>(`/api/v1/nodes/${id}`);
}

export async function getNodeHostInfo(id: string): Promise<NodeHostInfoRecord | null> {
  const response = await fetchResource<NodeHostInfoEnvelope>(`/api/v1/nodes/${id}/host-info`);
  return response?.host_info ?? null;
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

export async function refreshLocalHostInfo() {
  return requestJson<NodeHostInfoRecord>("/api/v1/nodes/local/refresh-host-info", {
    method: "POST",
  });
}

export async function refreshLocalMetrics() {
  return requestJson<NodeMetricSnapshot>("/api/v1/nodes/local/refresh", {
    method: "POST",
  });
}

export async function getAgents(): Promise<AgentRecord[]> {
  return fetchCollection<AgentRecord>("/api/v1/agents");
}

export async function getSecrets(limit = 50): Promise<SecretRecord[]> {
  const suffix = buildQueryString({ limit });
  return fetchCollection<SecretRecord>(`/api/v1/secrets${suffix}`);
}

export async function getSecret(id: string): Promise<SecretRecord | null> {
  return fetchResource<SecretRecord>(`/api/v1/secrets/${id}`);
}

export async function getAuditEvents(
  filters?: AuditEventFilters,
): Promise<ApiRequestResult<AuditEventRecord[]>> {
  const suffix = buildQueryString({
    event_type: filters?.eventType,
    actor_type: filters?.actorType,
    actor_id: filters?.actorId,
    resource_type: filters?.resourceType,
    resource_id: filters?.resourceId,
    outcome: filters?.outcome,
    severity: filters?.severity,
    correlation_id: filters?.correlationId,
    limit: filters?.limit,
  });

  return requestJson<AuditEventRecord[]>(`/api/v1/audit-events${suffix}`);
}

export async function getAuditEvent(id: string): Promise<ApiRequestResult<AuditEventRecord>> {
  return requestJson<AuditEventRecord>(`/api/v1/audit-events/${id}`);
}

export async function createSecret(
  payload: SecretCreateInput,
): Promise<ApiRequestResult<SecretRecord>> {
  return requestJson<SecretRecord>("/api/v1/secrets", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}

export async function deleteSecret(id: string): Promise<ApiRequestResult<SecretRecord>> {
  return requestJson<SecretRecord>(`/api/v1/secrets/${id}`, {
    method: "DELETE",
  });
}

export async function getAppTemplates(): Promise<AppTemplateListItem[]> {
  return fetchCollection<AppTemplateListItem>("/api/v1/app-templates");
}

export async function getAppTemplate(templateId: string): Promise<AppTemplateRecord | null> {
  return fetchResource<AppTemplateRecord>(`/api/v1/app-templates/${templateId}`);
}

export async function deployAppTemplateWithParameters(
  templateId: string,
  payload: AppTemplateDeployInput,
): Promise<ApiRequestResult<AppTemplateDeployResponse>> {
  return requestJson<AppTemplateDeployResponse>(`/api/v1/app-templates/${templateId}/deploy`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}

export async function deployAppTemplate(
  templateId: string,
  agentId: string,
  deploymentName: string,
): Promise<ApiRequestResult<AppTemplateDeployResponse>> {
  return deployAppTemplateWithParameters(templateId, {
    agent_id: agentId,
    deployment_name: deploymentName,
  });
}

export async function getAgent(id: string): Promise<AgentRecord | null> {
  return fetchResource<AgentRecord>(`/api/v1/agents/${id}`);
}

export async function getLatestRuntimeCapabilities(
  agentId: string,
): Promise<LatestRuntimeCapabilitiesRecord | null> {
  return fetchResource<LatestRuntimeCapabilitiesRecord>(
    `/api/v1/agents/${agentId}/runtime/latest-capabilities`,
  );
}

export async function getHealthSnapshots(
  filters?: HealthSnapshotFilters,
): Promise<ApiRequestResult<HealthSnapshotRecord[]>> {
  const suffix = buildQueryString({
    target_type: filters?.targetType,
    target_id: filters?.targetId,
    status: filters?.status,
    source: filters?.source,
    limit: filters?.limit,
  });
  return requestJson<HealthSnapshotRecord[]>(`/api/v1/health/snapshots${suffix}`);
}

export async function getLatestTargetHealth(
  targetType: string,
  targetId: string,
): Promise<ApiRequestResult<HealthSnapshotRecord>> {
  return requestJson<HealthSnapshotRecord>(`/api/v1/health/targets/${targetType}/${targetId}/latest`);
}

export async function getAlertRules(
  filters?: AlertRuleFilters,
): Promise<ApiRequestResult<AlertRuleRecord[]>> {
  const suffix = buildQueryString({
    target_type: filters?.targetType,
    target_id: filters?.targetId,
    enabled: typeof filters?.enabled === "boolean" ? String(filters.enabled) : undefined,
    severity: filters?.severity,
    rule_type: filters?.ruleType,
    limit: filters?.limit,
  });
  return requestJson<AlertRuleRecord[]>(`/api/v1/alert-rules${suffix}`);
}

export async function getAlertRule(id: string): Promise<ApiRequestResult<AlertRuleRecord>> {
  return requestJson<AlertRuleRecord>(`/api/v1/alert-rules/${id}`);
}

export async function createAlertRule(
  payload: AlertRuleCreateInput,
): Promise<ApiRequestResult<AlertRuleRecord>> {
  return requestJson<AlertRuleRecord>("/api/v1/alert-rules", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}

export async function updateAlertRule(
  id: string,
  payload: AlertRuleUpdateInput,
): Promise<ApiRequestResult<AlertRuleRecord>> {
  return requestJson<AlertRuleRecord>(`/api/v1/alert-rules/${id}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}

export async function deleteAlertRule(id: string): Promise<ApiRequestResult<null>> {
  return requestJson<null>(`/api/v1/alert-rules/${id}`, {
    method: "DELETE",
  });
}

export async function getIncidents(
  filters?: IncidentFilters,
): Promise<ApiRequestResult<IncidentRecord[]>> {
  const suffix = buildQueryString({
    rule_id: filters?.ruleId,
    target_type: filters?.targetType,
    target_id: filters?.targetId,
    status: filters?.status,
    severity: filters?.severity,
    limit: filters?.limit,
  });
  return requestJson<IncidentRecord[]>(`/api/v1/incidents${suffix}`);
}

export async function getIncident(id: string): Promise<ApiRequestResult<IncidentRecord>> {
  return requestJson<IncidentRecord>(`/api/v1/incidents/${id}`);
}

export async function getIncidentEvents(id: string): Promise<ApiRequestResult<IncidentEventRecord[]>> {
  return requestJson<IncidentEventRecord[]>(`/api/v1/incidents/${id}/events`);
}

export async function acknowledgeIncident(
  id: string,
  payload: IncidentActionInput = {},
): Promise<ApiRequestResult<IncidentRecord>> {
  return requestJson<IncidentRecord>(`/api/v1/incidents/${id}/acknowledge`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}

export async function resolveIncident(
  id: string,
  payload: IncidentActionInput = {},
): Promise<ApiRequestResult<IncidentRecord>> {
  return requestJson<IncidentRecord>(`/api/v1/incidents/${id}/resolve`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}

export async function closeIncident(
  id: string,
  payload: IncidentActionInput = {},
): Promise<ApiRequestResult<IncidentRecord>> {
  return requestJson<IncidentRecord>(`/api/v1/incidents/${id}/close`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}

export async function getDeployments(filters?: DeploymentFilters): Promise<DeploymentRecord[]> {
  const suffix = buildQueryString({
    agent_id: filters?.agentId,
    node_id: filters?.nodeId,
    status: filters?.status,
    limit: filters?.limit,
  });
  return fetchCollection<DeploymentRecord>(`/api/v1/deployments${suffix}`);
}

export async function getBackupPolicies(filters?: BackupPolicyFilters): Promise<BackupPolicyRecord[]> {
  const suffix = buildQueryString({
    deployment_id: filters?.deploymentId,
    agent_id: filters?.agentId,
    enabled: typeof filters?.enabled === "boolean" ? String(filters.enabled) : undefined,
    limit: filters?.limit,
  });
  return fetchCollection<BackupPolicyRecord>(`/api/v1/backup-policies${suffix}`);
}

export async function getBackupPolicy(id: string): Promise<BackupPolicyRecord | null> {
  return fetchResource<BackupPolicyRecord>(`/api/v1/backup-policies/${id}`);
}

export async function createBackupPolicy(
  payload: BackupPolicyCreateInput,
): Promise<ApiRequestResult<BackupPolicyRecord>> {
  return requestJson<BackupPolicyRecord>("/api/v1/backup-policies", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}

export async function updateBackupPolicy(
  id: string,
  payload: BackupPolicyUpdateInput,
): Promise<ApiRequestResult<BackupPolicyRecord>> {
  return requestJson<BackupPolicyRecord>(`/api/v1/backup-policies/${id}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}

export async function createBackupRun(policyId: string): Promise<ApiRequestResult<BackupRunJobResponse>> {
  return requestJson<BackupRunJobResponse>(`/api/v1/backup-policies/${policyId}/runs`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({}),
  });
}

export async function getBackupRuns(filters?: BackupRunFilters): Promise<BackupRunRecord[]> {
  const suffix = buildQueryString({
    policy_id: filters?.policyId,
    deployment_id: filters?.deploymentId,
    status: filters?.status,
    limit: filters?.limit,
  });
  return fetchCollection<BackupRunRecord>(`/api/v1/backup-runs${suffix}`);
}

export async function getBackupRun(id: string): Promise<BackupRunRecord | null> {
  return fetchResource<BackupRunRecord>(`/api/v1/backup-runs/${id}`);
}

export async function getBackupRunEvents(id: string): Promise<BackupEventRecord[]> {
  return fetchCollection<BackupEventRecord>(`/api/v1/backup-runs/${id}/events`);
}

export async function verifyBackupRun(id: string): Promise<ApiRequestResult<BackupRunJobResponse>> {
  return requestJson<BackupRunJobResponse>(`/api/v1/backup-runs/${id}/verify`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({}),
  });
}

export async function createRestoreAsNew(
  backupRunId: string,
  targetAgentId: string,
  newDeploymentName: string,
): Promise<ApiRequestResult<RestoreRunJobResponse>> {
  return requestJson<RestoreRunJobResponse>(`/api/v1/backup-runs/${backupRunId}/restore-as-new`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      target_agent_id: targetAgentId,
      new_deployment_name: newDeploymentName,
    }),
  });
}

export async function getRestoreRuns(filters?: RestoreRunFilters): Promise<RestoreRunRecord[]> {
  const suffix = buildQueryString({
    backup_run_id: filters?.backupRunId,
    target_agent_id: filters?.targetAgentId,
    status: filters?.status,
    limit: filters?.limit,
  });
  return fetchCollection<RestoreRunRecord>(`/api/v1/restore-runs${suffix}`);
}

export async function getRestoreRun(id: string): Promise<RestoreRunRecord | null> {
  return fetchResource<RestoreRunRecord>(`/api/v1/restore-runs/${id}`);
}

export async function getRestoreRunEvents(id: string): Promise<RestoreEventRecord[]> {
  return fetchCollection<RestoreEventRecord>(`/api/v1/restore-runs/${id}/events`);
}

export async function getDeployment(id: string): Promise<DeploymentRecord | null> {
  return fetchResource<DeploymentRecord>(`/api/v1/deployments/${id}`);
}

export async function getDeploymentEvents(id: string): Promise<DeploymentEventRecord[]> {
  return fetchCollection<DeploymentEventRecord>(`/api/v1/deployments/${id}/events`);
}

export async function getDeploymentJobs(id: string): Promise<JobListItem[]> {
  return fetchCollection<JobListItem>(`/api/v1/deployments/${id}/jobs`);
}

export async function getGatewayRoutes(filters?: GatewayRouteFilters): Promise<GatewayRouteRecord[]> {
  const routes = await fetchCollection<GatewayRouteRecord>("/api/v1/gateway/routes");
  return routes.filter((route) => {
    if (filters?.deploymentId && route.deployment_id !== filters.deploymentId) {
      return false;
    }
    if (filters?.status && route.status !== filters.status) {
      return false;
    }
    return true;
  });
}

export async function getGatewayRoute(id: string): Promise<GatewayRouteRecord | null> {
  return fetchResource<GatewayRouteRecord>(`/api/v1/gateway/routes/${id}`);
}

export async function createDeploymentGatewayRoute(deploymentId: string, routeSlug: string) {
  return requestJson<GatewayRouteRecord>(`/api/v1/deployments/${deploymentId}/gateway-route`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      route_slug: routeSlug,
    }),
  });
}

export async function applyGatewayRoute(routeId: string) {
  return requestJson<GatewayRouteRecord>(`/api/v1/gateway/routes/${routeId}/apply`, {
    method: "POST",
  });
}

export async function disableGatewayRoute(routeId: string) {
  return requestJson<GatewayRouteRecord>(`/api/v1/gateway/routes/${routeId}/disable`, {
    method: "POST",
  });
}

export async function removeGatewayRoute(routeId: string) {
  return requestJson<GatewayRouteRecord>(`/api/v1/gateway/routes/${routeId}/remove`, {
    method: "POST",
  });
}

export async function applyGatewayConfig() {
  return requestJson<GatewayConfigApplyRecord>("/api/v1/gateway/config/apply", {
    method: "POST",
  });
}

export async function getGatewayHealth() {
  return requestJson<GatewayHealthRecord>("/api/v1/gateway/health");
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

export async function inspectRuntime(agentId: string) {
  return requestJson<RuntimeJobQueuedResponse>(`/api/v1/runtime/agents/${agentId}/inspect`, {
    method: "POST",
  });
}

export async function deploySmokeApp(agentId: string) {
  return requestJson<RuntimeDeploymentJobResponse>(
    `/api/v1/runtime/agents/${agentId}/smoke-app/deploy`,
    {
      method: "POST",
    },
  );
}

export async function listSmokeDeployments(agentId: string) {
  return requestJson<RuntimeJobQueuedResponse>(`/api/v1/runtime/agents/${agentId}/smoke-app/list`, {
    method: "POST",
  });
}

export async function stopSmokeApp(agentId: string) {
  return requestJson<RuntimeDeploymentJobResponse>(
    `/api/v1/runtime/agents/${agentId}/smoke-app/stop`,
    {
      method: "POST",
    },
  );
}

export async function removeSmokeApp(agentId: string) {
  return requestJson<RuntimeDeploymentJobResponse>(
    `/api/v1/runtime/agents/${agentId}/smoke-app/remove`,
    {
      method: "POST",
    },
  );
}

export async function refreshDeployment(id: string) {
  return requestJson<RuntimeDeploymentJobResponse>(`/api/v1/deployments/${id}/refresh`, {
    method: "POST",
  });
}

export async function startDeployment(id: string) {
  return requestJson<RuntimeDeploymentJobResponse>(`/api/v1/deployments/${id}/start`, {
    method: "POST",
  });
}

export async function stopDeployment(id: string) {
  return requestJson<RuntimeDeploymentJobResponse>(`/api/v1/deployments/${id}/stop`, {
    method: "POST",
  });
}

export async function restartDeployment(id: string) {
  return requestJson<RuntimeDeploymentJobResponse>(`/api/v1/deployments/${id}/restart`, {
    method: "POST",
  });
}

export async function removeDeployment(id: string) {
  return requestJson<RuntimeDeploymentJobResponse>(`/api/v1/deployments/${id}/remove`, {
    method: "POST",
  });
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
