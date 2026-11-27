import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const apiMocks = vi.hoisted(() => ({
  getBackupPolicies: vi.fn(),
  getDeployments: vi.fn(),
}));

vi.mock("../lib/api", () => ({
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

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    refresh: vi.fn(),
  }),
}));

import BackupPoliciesPage from "../app/backup-policies/page";

describe("BackupPoliciesPage", () => {
  beforeEach(() => {
    apiMocks.getBackupPolicies.mockReset();
    apiMocks.getDeployments.mockReset();
  });

  it("renders the backup policy list and create form", async () => {
    apiMocks.getBackupPolicies.mockResolvedValue([
      {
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
        updated_at: "2026-05-29T09:00:00Z",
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

    const page = await BackupPoliciesPage();

    render(page);

    expect(screen.getByRole("heading", { name: "Backup Policies" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Create Backup Policy" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Policies" })).toBeInTheDocument();
    expect(screen.getByText("whoami-nightly")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "whoami-demo" })).toHaveAttribute("href", "/deployments/deployment-1");
    expect(screen.getByText("local_agent_filesystem")).toBeInTheDocument();
    expect(screen.getByText("enabled")).toBeInTheDocument();
    expect(
      screen.getByText("Target type is fixed to local agent filesystem. Arbitrary target paths are not accepted in Stage 11D."),
    ).toBeInTheDocument();
  });

  it("renders empty states when no deployments or policies exist", async () => {
    apiMocks.getBackupPolicies.mockResolvedValue([]);
    apiMocks.getDeployments.mockResolvedValue([]);

    const page = await BackupPoliciesPage();

    render(page);

    expect(screen.getByText("No deployments available.")).toBeInTheDocument();
    expect(screen.getByText("No backup policies yet.")).toBeInTheDocument();
  });
});
