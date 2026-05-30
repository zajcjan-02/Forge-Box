import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getBackupPolicy: vi.fn(),
  getBackupRuns: vi.fn(),
  getDeployment: vi.fn(),
}));

vi.mock("../lib/api", () => ({
  getBackupPolicy: apiMocks.getBackupPolicy,
  getBackupRuns: apiMocks.getBackupRuns,
  getDeployment: apiMocks.getDeployment,
  getNodes: vi.fn(async () => []),
  getNode: vi.fn(async () => null),
  getAgents: vi.fn(async () => []),
  getAgent: vi.fn(async () => null),
  getJobs: vi.fn(async () => []),
  getJob: vi.fn(async () => null),
  getJobLogs: vi.fn(async () => []),
  fetchSystemInfo: vi.fn(async () => null),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    refresh: vi.fn(),
  }),
}));

import BackupPolicyDetailPage from "../app/backup-policies/[id]/page";

describe("BackupPolicyDetailPage", () => {
  beforeEach(() => {
    apiMocks.getBackupPolicy.mockReset();
    apiMocks.getBackupRuns.mockReset();
    apiMocks.getDeployment.mockReset();
  });

  it("renders policy fields, manual backup controls, and runs", async () => {
    apiMocks.getBackupPolicy.mockResolvedValue({
      id: "policy-1",
      deployment_id: "deployment-1",
      agent_id: "agent-1",
      node_id: "node-1",
      name: "whoami-nightly",
      target_type: "local_agent_filesystem",
      target_config: { backup_root: "default" },
      scopes: ["deployment_metadata", "deployment_compose_directory"],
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
    apiMocks.getBackupRuns.mockResolvedValue([
      {
        id: "run-1",
        policy_id: "policy-1",
        deployment_id: "deployment-1",
        agent_id: "agent-1",
        node_id: "node-1",
        job_id: "job-1",
        status: "verified",
        artifact_name: "whoami-demo-run-1.tar.gz",
        artifact_path: "/var/lib/forgebox-agent/backups/whoami-demo/run-1/whoami-demo-run-1.tar.gz",
        size_bytes: 4096,
        checksum_sha256: "a".repeat(64),
        started_at: "2026-05-29T09:01:00Z",
        completed_at: "2026-05-29T09:02:00Z",
        created_at: "2026-05-29T09:00:30Z",
        updated_at: "2026-05-29T09:02:00Z",
        error_message: null,
        metadata: {},
      },
    ]);

    const page = await BackupPolicyDetailPage({
      params: Promise.resolve({ id: "policy-1" }),
    });

    render(page);

    expect(screen.getByRole("heading", { name: "whoami-nightly" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Controls" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run manual backup" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Disable policy" })).toBeInTheDocument();
    expect(screen.getByText("deployment_metadata")).toBeInTheDocument();
    expect(screen.getByText("deployment_compose_directory")).toBeInTheDocument();
    expect(screen.getByText("Configured backup root: default")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "whoami-demo" })).toHaveAttribute("href", "/deployments/deployment-1");
    expect(screen.getByText("whoami-demo-run-1.tar.gz")).toBeInTheDocument();
    expect(screen.getAllByText("verified").length).toBeGreaterThan(0);
  });

  it("renders an empty state when no runs are available", async () => {
    apiMocks.getBackupPolicy.mockResolvedValue({
      id: "policy-1",
      deployment_id: "deployment-1",
      agent_id: "agent-1",
      node_id: "node-1",
      name: "whoami-nightly",
      target_type: "local_agent_filesystem",
      target_config: { backup_root: "default" },
      scopes: ["deployment_metadata"],
      enabled: false,
      created_at: "2026-05-29T09:00:00Z",
      updated_at: "2026-05-29T09:10:00Z",
    });
    apiMocks.getDeployment.mockResolvedValue(null);
    apiMocks.getBackupRuns.mockResolvedValue([]);

    const page = await BackupPolicyDetailPage({
      params: Promise.resolve({ id: "policy-1" }),
    });

    render(page);

    expect(screen.getByText("No backup runs yet.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Enable policy" })).toBeInTheDocument();
  });
});
