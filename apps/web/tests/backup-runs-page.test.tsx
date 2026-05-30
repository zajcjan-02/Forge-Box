import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getBackupRuns: vi.fn(),
  getBackupPolicies: vi.fn(),
  getDeployments: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  getBackupRuns: apiMocks.getBackupRuns,
  getBackupPolicies: apiMocks.getBackupPolicies,
  getDeployments: apiMocks.getDeployments,
  getNodes: vi.fn(async () => []),
  getNode: vi.fn(async () => null),
  getAgents: vi.fn(async () => []),
  getAgent: vi.fn(async () => null),
  getJobs: vi.fn(async () => []),
  getJob: vi.fn(async () => null),
  getJobLogs: vi.fn(async () => []),
  fetchSystemInfo: vi.fn(async () => null),
}));

import BackupRunsPage from "../app/backup-runs/page";

describe("BackupRunsPage", () => {
  beforeEach(() => {
    apiMocks.getBackupRuns.mockReset();
    apiMocks.getBackupPolicies.mockReset();
    apiMocks.getDeployments.mockReset();
  });

  it("renders backup run history and linked policy/deployment names", async () => {
    apiMocks.getBackupRuns.mockResolvedValue([
      {
        id: "run-1",
        policy_id: "policy-1",
        deployment_id: "deployment-1",
        agent_id: "agent-1",
        node_id: "node-1",
        job_id: "job-1",
        status: "verification_failed",
        artifact_name: "whoami-demo-run-1.tar.gz",
        artifact_path: "/var/lib/forgebox-agent/backups/whoami-demo/run-1/whoami-demo-run-1.tar.gz",
        size_bytes: 3072,
        checksum_sha256: "a".repeat(64),
        started_at: "2026-05-29T09:01:00Z",
        completed_at: "2026-05-29T09:02:00Z",
        created_at: "2026-05-29T09:00:30Z",
        updated_at: "2026-05-29T09:02:00Z",
        error_message: "checksum mismatch",
        metadata: {},
      },
    ]);
    apiMocks.getBackupPolicies.mockResolvedValue([
      {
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
        working_directory: "/runtime/whoami-demo",
        metadata: {},
        created_at: "2026-05-29T08:00:00Z",
        updated_at: "2026-05-29T08:00:00Z",
        last_seen_at: "2026-05-29T08:00:00Z",
        removed_at: null,
      },
    ]);

    const page = await BackupRunsPage();

    render(page);

    expect(screen.getByRole("heading", { name: "Backup Runs" })).toBeInTheDocument();
    expect(screen.getByText("whoami-demo-run-1.tar.gz")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "whoami-nightly" })).toHaveAttribute("href", "/backup-policies/policy-1");
    expect(screen.getByRole("link", { name: "whoami-demo" })).toHaveAttribute("href", "/deployments/deployment-1");
    expect(screen.getByText("3.0 KB")).toBeInTheDocument();
    expect(screen.getAllByText("verification_failed").length).toBeGreaterThan(0);
  });

  it("renders an empty state when no backup runs exist", async () => {
    apiMocks.getBackupRuns.mockResolvedValue([]);
    apiMocks.getBackupPolicies.mockResolvedValue([]);
    apiMocks.getDeployments.mockResolvedValue([]);

    const page = await BackupRunsPage();

    render(page);

    expect(screen.getByText("No backup runs yet.")).toBeInTheDocument();
  });
});
