import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getRestoreRun: vi.fn(),
  getRestoreRunEvents: vi.fn(),
  getBackupRun: vi.fn(),
  getDeployment: vi.fn(),
  getJob: vi.fn(),
  getAgent: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  getRestoreRun: apiMocks.getRestoreRun,
  getRestoreRunEvents: apiMocks.getRestoreRunEvents,
  getBackupRun: apiMocks.getBackupRun,
  getDeployment: apiMocks.getDeployment,
  getJob: apiMocks.getJob,
  getAgent: apiMocks.getAgent,
  getIncidents: vi.fn(async () => ({
    data: [
      {
        id: "incident-1",
        rule_id: "rule-1",
        target_type: "restore_run",
        target_id: "restore-1",
        severity: "error",
        status: "open",
        title: "Restore failed: whoami-restored",
        summary: "Latest restore run ended in failure.",
        first_seen_at: "2026-05-31T09:01:00Z",
        last_seen_at: "2026-05-31T09:02:00Z",
        acknowledged_at: null,
        resolved_at: null,
        closed_at: null,
        created_at: "2026-05-31T09:01:00Z",
        updated_at: "2026-05-31T09:02:00Z",
        metadata: {},
      },
    ],
    error: null,
    status: 200,
  })),
  getRestoreRuns: vi.fn(async () => []),
  getAgents: vi.fn(async () => []),
  getNodes: vi.fn(async () => []),
  getNode: vi.fn(async () => null),
  getJobs: vi.fn(async () => []),
  getJobLogs: vi.fn(async () => []),
  fetchSystemInfo: vi.fn(async () => null),
}));

import RestoreRunDetailPage from "../app/restore-runs/[id]/page";

describe("RestoreRunDetailPage", () => {
  beforeEach(() => {
    apiMocks.getRestoreRun.mockReset();
    apiMocks.getRestoreRunEvents.mockReset();
    apiMocks.getBackupRun.mockReset();
    apiMocks.getDeployment.mockReset();
    apiMocks.getJob.mockReset();
    apiMocks.getAgent.mockReset();
  });

  it("renders restore details, events, links, and redacted metadata", async () => {
    apiMocks.getRestoreRun.mockResolvedValue({
      id: "restore-1",
      backup_run_id: "backup-run-1",
      source_deployment_id: "deployment-source",
      target_deployment_id: "deployment-target",
      target_agent_id: "agent-1",
      target_node_id: "node-1",
      job_id: "job-1",
      mode: "restore_as_new_deployment",
      new_deployment_name: "whoami-restored",
      status: "succeeded",
      artifact_name: "whoami-demo-run-1.tar.gz",
      artifact_path: "/var/lib/forgebox-agent/backups/whoami-demo/run-1/whoami-demo-run-1.tar.gz",
      started_at: "2026-05-31T09:01:00Z",
      completed_at: "2026-05-31T09:02:00Z",
      created_at: "2026-05-31T09:00:00Z",
      updated_at: "2026-05-31T09:02:00Z",
      error_message: null,
      metadata: {
        last_restore_result: {
          agent_token: "fb_agent_secret",
          token_hash: "deadbeef",
        },
      },
    });
    apiMocks.getRestoreRunEvents.mockResolvedValue([
      {
        id: "event-1",
        restore_run_id: "restore-1",
        level: "info",
        event_type: "runtime_reported",
        message: "fb_agent_secret restored deployment created.",
        metadata: {
          join_token: "fb_join_secret",
        },
        created_at: "2026-05-31T09:02:00Z",
      },
    ]);
    apiMocks.getBackupRun.mockResolvedValue({
      id: "backup-run-1",
      policy_id: "policy-1",
      deployment_id: "deployment-source",
      agent_id: "agent-1",
      node_id: "node-1",
      job_id: "job-backup-1",
      status: "verified",
      artifact_name: "whoami-demo-run-1.tar.gz",
      artifact_path: "/var/lib/forgebox-agent/backups/whoami-demo/run-1/whoami-demo-run-1.tar.gz",
      size_bytes: 4096,
      checksum_sha256: "a".repeat(64),
      started_at: "2026-05-31T08:58:00Z",
      completed_at: "2026-05-31T09:00:00Z",
      created_at: "2026-05-31T08:57:00Z",
      updated_at: "2026-05-31T09:00:00Z",
      error_message: null,
      metadata: {},
    });
    apiMocks.getDeployment.mockImplementation(async (id: string) => {
      if (id === "deployment-source") {
        return {
          id: "deployment-source",
          node_id: "node-1",
          agent_id: "agent-1",
          name: "whoami-demo",
          runtime: "docker_compose",
          status: "running",
          runtime_deployment_id: "whoami-demo",
          working_directory: "/var/lib/forgebox-agent/runtime/compose/whoami-demo",
          metadata: {},
          created_at: "2026-05-31T08:00:00Z",
          updated_at: "2026-05-31T08:30:00Z",
          last_seen_at: "2026-05-31T08:30:00Z",
          removed_at: null,
        };
      }

      return {
        id: "deployment-target",
        node_id: "node-1",
        agent_id: "agent-1",
        name: "whoami-restored",
        runtime: "docker_compose",
        status: "running",
        runtime_deployment_id: "whoami-restored",
        working_directory: "/var/lib/forgebox-agent/runtime/compose/whoami-restored",
        metadata: {
          restored_from_backup_run_id: "backup-run-1",
          restored_from_restore_run_id: "restore-1",
        },
        created_at: "2026-05-31T09:02:00Z",
        updated_at: "2026-05-31T09:02:00Z",
        last_seen_at: "2026-05-31T09:02:00Z",
        removed_at: null,
      };
    });
    apiMocks.getJob.mockResolvedValue({
      id: "job-1",
      agent_id: "agent-1",
      agent_name: "simulated-agent",
      node_id: "node-1",
      node_name: "simulated-node",
      deployment_id: "deployment-target",
      type: "restore.deployment.create_new",
      status: "succeeded",
      payload: {},
      result: {},
      error_message: null,
      created_at: "2026-05-31T09:00:00Z",
      updated_at: "2026-05-31T09:02:00Z",
      dispatched_at: null,
      started_at: "2026-05-31T09:01:00Z",
      completed_at: "2026-05-31T09:02:00Z",
      cancelled_at: null,
    });
    apiMocks.getAgent.mockResolvedValue({
      id: "agent-1",
      node_id: "node-1",
      node_name: "simulated-node",
      name: "simulated-agent",
      version: "0.1.0",
      status: "online",
      last_seen_at: "2026-05-31T09:02:00Z",
      registered_at: "2026-05-31T08:00:00Z",
      created_at: "2026-05-31T08:00:00Z",
      updated_at: "2026-05-31T09:02:00Z",
    });

    const page = await RestoreRunDetailPage({
      params: Promise.resolve({ id: "restore-1" }),
    });

    render(page);

    expect(screen.getByRole("heading", { name: "Restore Run restore-1" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open activity" })).toHaveAttribute(
      "href",
      "/activity?resource_type=restore_run&resource_id=restore-1",
    );
    expect(screen.getByText("restore as new deployment")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "whoami-demo-run-1.tar.gz" })).toHaveAttribute(
      "href",
      "/backup-runs/backup-run-1",
    );
    expect(screen.getByRole("link", { name: "whoami-demo" })).toHaveAttribute(
      "href",
      "/deployments/deployment-source",
    );
    expect(screen.getByRole("link", { name: "whoami-restored" })).toHaveAttribute(
      "href",
      "/deployments/deployment-target",
    );
    expect(screen.getByRole("link", { name: "Open restored deployment" })).toHaveAttribute(
      "href",
      "/deployments/deployment-target",
    );
    expect(screen.getByRole("link", { name: "restore.deployment.create_new" })).toHaveAttribute(
      "href",
      "/jobs/job-1",
    );
    expect(screen.getByText("[redacted-token] restored deployment created.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Related Incidents" })).toBeInTheDocument();
    expect(screen.getByText("Restore failed: whoami-restored")).toBeInTheDocument();
    expect(screen.getAllByText(/redacted-key/i).length).toBeGreaterThan(0);
    expect(screen.queryByText("fb_agent_secret")).not.toBeInTheDocument();
    expect(screen.queryByText("fb_join_secret")).not.toBeInTheDocument();
  });
});
