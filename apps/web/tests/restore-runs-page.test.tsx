import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getRestoreRuns: vi.fn(),
  getBackupRuns: vi.fn(),
  getDeployments: vi.fn(),
  getAgents: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  getRestoreRuns: apiMocks.getRestoreRuns,
  getBackupRuns: apiMocks.getBackupRuns,
  getDeployments: apiMocks.getDeployments,
  getAgents: apiMocks.getAgents,
  getAgent: vi.fn(async () => null),
  getBackupRun: vi.fn(async () => null),
  getDeployment: vi.fn(async () => null),
  getNodes: vi.fn(async () => []),
  getNode: vi.fn(async () => null),
  getJobs: vi.fn(async () => []),
  getJob: vi.fn(async () => null),
  getJobLogs: vi.fn(async () => []),
  fetchSystemInfo: vi.fn(async () => null),
}));

import RestoreRunsPage from "../app/restore-runs/page";

describe("RestoreRunsPage", () => {
  beforeEach(() => {
    apiMocks.getRestoreRuns.mockReset();
    apiMocks.getBackupRuns.mockReset();
    apiMocks.getDeployments.mockReset();
    apiMocks.getAgents.mockReset();
  });

  it("renders tracked restore runs with source backup and deployment links", async () => {
    apiMocks.getRestoreRuns.mockResolvedValue([
      {
        id: "restore-1",
        backup_run_id: "backup-run-1",
        source_deployment_id: "deployment-1",
        target_deployment_id: null,
        target_agent_id: "agent-1",
        target_node_id: "node-1",
        job_id: "job-1",
        mode: "restore_as_new_deployment",
        new_deployment_name: "whoami-restored",
        status: "queued",
        artifact_name: "whoami-demo-run-1.tar.gz",
        artifact_path: "/var/lib/forgebox-agent/backups/whoami-demo/run-1/whoami-demo-run-1.tar.gz",
        started_at: null,
        completed_at: null,
        created_at: "2026-05-31T09:00:00Z",
        updated_at: "2026-05-31T09:00:00Z",
        error_message: null,
        metadata: {},
      },
    ]);
    apiMocks.getBackupRuns.mockResolvedValue([
      {
        id: "backup-run-1",
        policy_id: "policy-1",
        deployment_id: "deployment-1",
        agent_id: "agent-1",
        node_id: "node-1",
        job_id: "job-0",
        status: "verified",
        artifact_name: "whoami-demo-run-1.tar.gz",
        artifact_path: "/var/lib/forgebox-agent/backups/whoami-demo/run-1/whoami-demo-run-1.tar.gz",
        size_bytes: 4096,
        checksum_sha256: "a".repeat(64),
        started_at: "2026-05-31T08:59:00Z",
        completed_at: "2026-05-31T09:00:00Z",
        created_at: "2026-05-31T08:58:00Z",
        updated_at: "2026-05-31T09:00:00Z",
        error_message: null,
        metadata: {},
      },
    ]);
    apiMocks.getDeployments.mockResolvedValue([
      {
        id: "deployment-1",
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
      },
    ]);
    apiMocks.getAgents.mockResolvedValue([
      {
        id: "agent-1",
        node_id: "node-1",
        node_name: "simulated-node",
        name: "simulated-agent",
        version: "0.1.0",
        status: "online",
        last_seen_at: "2026-05-31T09:00:00Z",
        registered_at: "2026-05-31T08:00:00Z",
        created_at: "2026-05-31T08:00:00Z",
        updated_at: "2026-05-31T09:00:00Z",
      },
    ]);

    const page = await RestoreRunsPage();

    render(page);

    expect(screen.getByRole("heading", { name: "Restore Runs" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "whoami-restored" })).toHaveAttribute(
      "href",
      "/restore-runs/restore-1",
    );
    expect(screen.getByRole("link", { name: "whoami-demo-run-1.tar.gz" })).toHaveAttribute(
      "href",
      "/backup-runs/backup-run-1",
    );
    expect(screen.getByRole("link", { name: "whoami-demo" })).toHaveAttribute(
      "href",
      "/deployments/deployment-1",
    );
    expect(screen.getByText("simulated-agent")).toBeInTheDocument();
    expect(screen.getAllByText("queued").length).toBeGreaterThan(0);
  });
});
