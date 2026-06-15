import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getBackupRun: vi.fn(),
  getBackupRunEvents: vi.fn(),
  getBackupPolicy: vi.fn(),
  getDeployment: vi.fn(),
  getJob: vi.fn(),
  getAgents: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  getBackupRun: apiMocks.getBackupRun,
  getBackupRunEvents: apiMocks.getBackupRunEvents,
  getBackupPolicy: apiMocks.getBackupPolicy,
  getDeployment: apiMocks.getDeployment,
  getJob: apiMocks.getJob,
  getAgents: apiMocks.getAgents,
  getIncidents: vi.fn(async () => ({
    data: [
      {
        id: "incident-1",
        rule_id: "rule-1",
        target_type: "backup_run",
        target_id: "run-1",
        severity: "error",
        status: "open",
        title: "Backup failed: whoami-demo-run-1.tar.gz",
        summary: "Latest backup run ended in failure.",
        first_seen_at: "2026-05-29T09:02:00Z",
        last_seen_at: "2026-05-29T09:03:00Z",
        acknowledged_at: null,
        resolved_at: null,
        closed_at: null,
        created_at: "2026-05-29T09:02:00Z",
        updated_at: "2026-05-29T09:03:00Z",
        metadata: {},
      },
    ],
    error: null,
    status: 200,
  })),
  getNodes: vi.fn(async () => []),
  getNode: vi.fn(async () => null),
  getAgent: vi.fn(async () => null),
  getJobs: vi.fn(async () => []),
  getJobLogs: vi.fn(async () => []),
  fetchSystemInfo: vi.fn(async () => null),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    refresh: vi.fn(),
  }),
}));

import BackupRunDetailPage from "../app/backup-runs/[id]/page";

describe("BackupRunDetailPage", () => {
  beforeEach(() => {
    apiMocks.getBackupRun.mockReset();
    apiMocks.getBackupRunEvents.mockReset();
    apiMocks.getBackupPolicy.mockReset();
    apiMocks.getDeployment.mockReset();
    apiMocks.getJob.mockReset();
    apiMocks.getAgents.mockReset();
  });

  it("renders artifact metadata, events, linked jobs, and safe metadata only", async () => {
    apiMocks.getBackupRun.mockResolvedValue({
      id: "run-1",
      policy_id: "policy-1",
      deployment_id: "deployment-1",
      agent_id: "agent-1",
      node_id: "node-1",
      job_id: "job-1",
      status: "succeeded",
      artifact_name: "whoami-demo-run-1.tar.gz",
      artifact_path: "/var/lib/forgebox-agent/backups/whoami-demo/run-1/whoami-demo-run-1.tar.gz",
      size_bytes: 4096,
      checksum_sha256: "a".repeat(64),
      started_at: "2026-05-29T09:01:00Z",
      completed_at: "2026-05-29T09:02:00Z",
      created_at: "2026-05-29T09:00:30Z",
      updated_at: "2026-05-29T09:02:00Z",
      error_message: "verify fb_agent_secret later",
      metadata: {
        last_verification_job_id: "job-2",
        verification_summary: {
          agent_token: "fb_agent_secret",
        },
      },
    });
    apiMocks.getBackupRunEvents.mockResolvedValue([
      {
        id: "event-1",
        backup_run_id: "run-1",
        level: "info",
        event_type: "runtime_reported",
        message: "Artifact verified for fb_agent_secret",
        metadata: {
          join_token: "fb_join_secret",
        },
        created_at: "2026-05-29T09:03:00Z",
      },
    ]);
    apiMocks.getBackupPolicy.mockResolvedValue({
      id: "policy-1",
      deployment_id: "deployment-1",
      agent_id: "agent-1",
      node_id: "node-1",
      name: "whoami-nightly",
      target_type: "local_agent_filesystem",
      target_config: { backup_root: "default" },
      scopes: ["deployment_metadata"],
      enabled: true,
      created_at: "2026-05-29T09:00:00Z",
      updated_at: "2026-05-29T09:10:00Z",
    });
    apiMocks.getDeployment.mockResolvedValue({
      id: "deployment-1",
      node_id: "node-1",
      agent_id: "agent-1",
      name: "whoami-demo",
      runtime: "docker_compose",
      status: "running",
      runtime_deployment_id: "whoami-demo",
      working_directory: "/runtime/whoami-demo",
      metadata: {},
      created_at: "2026-05-29T08:00:00Z",
      updated_at: "2026-05-29T08:00:00Z",
      last_seen_at: "2026-05-29T08:00:00Z",
      removed_at: null,
    });
    apiMocks.getAgents.mockResolvedValue([
      {
        id: "agent-1",
        node_id: "node-1",
        node_name: "simulated-node",
        name: "simulated-agent",
        version: "0.1.0",
        status: "online",
        last_seen_at: "2026-05-29T09:02:00Z",
        registered_at: "2026-05-29T08:00:00Z",
        created_at: "2026-05-29T08:00:00Z",
        updated_at: "2026-05-29T09:02:00Z",
      },
    ]);
    apiMocks.getJob
      .mockResolvedValueOnce({
        id: "job-1",
        agent_id: "agent-1",
        agent_name: "simulated-agent",
        node_id: "node-1",
        node_name: "simulated-node",
        deployment_id: "deployment-1",
        type: "backup.deployment.create",
        status: "succeeded",
        payload: {},
        result: {},
        error_message: null,
        created_at: "2026-05-29T09:00:30Z",
        updated_at: "2026-05-29T09:02:00Z",
        dispatched_at: null,
        started_at: null,
        completed_at: "2026-05-29T09:02:00Z",
        cancelled_at: null,
      })
      .mockResolvedValueOnce({
        id: "job-2",
        agent_id: "agent-1",
        agent_name: "simulated-agent",
        node_id: "node-1",
        node_name: "simulated-node",
        deployment_id: "deployment-1",
        type: "backup.deployment.verify",
        status: "queued",
        payload: {},
        result: {},
        error_message: null,
        created_at: "2026-05-29T09:03:00Z",
        updated_at: "2026-05-29T09:03:00Z",
        dispatched_at: null,
        started_at: null,
        completed_at: null,
        cancelled_at: null,
      });

    const page = await BackupRunDetailPage({
      params: Promise.resolve({ id: "run-1" }),
    });

    render(page);

    expect(screen.getByRole("heading", { name: "Backup Run run-1" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open activity" })).toHaveAttribute(
      "href",
      "/activity?resource_type=backup_run&resource_id=run-1",
    );
    expect(screen.getByText("Stored on agent filesystem")).toBeInTheDocument();
    expect(screen.getByText("whoami-demo-run-1.tar.gz")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Verify backup artifact" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "whoami-nightly" })).toHaveAttribute("href", "/backup-policies/policy-1");
    expect(screen.getByRole("link", { name: "whoami-demo" })).toHaveAttribute("href", "/deployments/deployment-1");
    expect(screen.getByText("This creates a new deployment. It will not overwrite the original deployment.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Restore as new deployment" })).toBeInTheDocument();
    expect(screen.getByLabelText("New deployment name")).toHaveValue("whoami-demo-restored");
    expect(screen.getByText("Artifact verified for [redacted-token]")).toBeInTheDocument();
    expect(screen.getByText("4.0 KB")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Related Incidents" })).toBeInTheDocument();
    expect(screen.getByText("Backup failed: whoami-demo-run-1.tar.gz")).toBeInTheDocument();
    expect(screen.getAllByText(/redacted-key/i).length).toBeGreaterThan(0);
    expect(screen.queryByText("fb_agent_secret")).not.toBeInTheDocument();
    expect(screen.queryByText("fb_join_secret")).not.toBeInTheDocument();
  });

  it("renders clear empty states when verification cannot run yet", async () => {
    apiMocks.getBackupRun.mockResolvedValue({
      id: "run-2",
      policy_id: "policy-1",
      deployment_id: "deployment-1",
      agent_id: "agent-1",
      node_id: "node-1",
      job_id: null,
      status: "queued",
      artifact_name: "whoami-demo-run-2.tar.gz",
      artifact_path: null,
      size_bytes: null,
      checksum_sha256: null,
      started_at: null,
      completed_at: null,
      created_at: "2026-05-29T09:05:00Z",
      updated_at: "2026-05-29T09:05:00Z",
      error_message: null,
      metadata: {},
    });
    apiMocks.getBackupRunEvents.mockResolvedValue([]);
    apiMocks.getBackupPolicy.mockResolvedValue(null);
    apiMocks.getDeployment.mockResolvedValue(null);
    apiMocks.getJob.mockResolvedValue(null);
    apiMocks.getAgents.mockResolvedValue([]);

    const page = await BackupRunDetailPage({
      params: Promise.resolve({ id: "run-2" }),
    });

    render(page);

    expect(screen.getByText("Verification unavailable.")).toBeInTheDocument();
    expect(screen.getByText("Restore unavailable.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Restore as new deployment" })).not.toBeInTheDocument();
    expect(screen.getByText("No linked create job recorded.")).toBeInTheDocument();
    expect(screen.getByText("No verification job recorded yet.")).toBeInTheDocument();
    expect(screen.getByText("No backup events recorded.")).toBeInTheDocument();
  });

  it("does not render the restore action for failed backup runs", async () => {
    apiMocks.getBackupRun.mockResolvedValue({
      id: "run-3",
      policy_id: "policy-1",
      deployment_id: "deployment-1",
      agent_id: "agent-1",
      node_id: "node-1",
      job_id: null,
      status: "failed",
      artifact_name: "whoami-demo-run-3.tar.gz",
      artifact_path: "/var/lib/forgebox-agent/backups/whoami-demo/run-3/whoami-demo-run-3.tar.gz",
      size_bytes: 4096,
      checksum_sha256: "a".repeat(64),
      started_at: "2026-05-29T09:05:00Z",
      completed_at: "2026-05-29T09:06:00Z",
      created_at: "2026-05-29T09:05:00Z",
      updated_at: "2026-05-29T09:06:00Z",
      error_message: "backup failed",
      metadata: {},
    });
    apiMocks.getBackupRunEvents.mockResolvedValue([]);
    apiMocks.getBackupPolicy.mockResolvedValue(null);
    apiMocks.getDeployment.mockResolvedValue(null);
    apiMocks.getJob.mockResolvedValue(null);
    apiMocks.getAgents.mockResolvedValue([
      {
        id: "agent-1",
        node_id: "node-1",
        node_name: "simulated-node",
        name: "simulated-agent",
        version: "0.1.0",
        status: "online",
        last_seen_at: "2026-05-29T09:06:00Z",
        registered_at: "2026-05-29T08:00:00Z",
        created_at: "2026-05-29T08:00:00Z",
        updated_at: "2026-05-29T09:06:00Z",
      },
    ]);

    const page = await BackupRunDetailPage({
      params: Promise.resolve({ id: "run-3" }),
    });

    render(page);

    expect(screen.getByText("Restore unavailable.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Restore as new deployment" })).not.toBeInTheDocument();
  });
});
