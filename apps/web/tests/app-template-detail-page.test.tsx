import { render, screen } from "@testing-library/react";
import { beforeEach, describe, it, vi } from "vitest";

vi.mock("../lib/api", () => ({
  getAppTemplate: vi.fn(async () => ({
    id: "whoami-parameterized",
    name: "Whoami Parameterized",
    version: "1.0.0",
    description: "Whoami with validated parameters and injected secret-backed environment values.",
    runtime: "docker_compose",
    category: "testing",
    is_builtin: true,
    is_deployable: true,
    requires: {
      docker: true,
      compose: true,
      minimum_memory_mb: 64,
    },
    default_ports: [
      {
        name: "http",
        container_port: 80,
        host_port: 18091,
        protocol: "tcp",
      },
    ],
    parameters: [
      {
        name: "site_name",
        type: "string",
        required: true,
        default: "ForgeBox Demo",
        max_length: 80,
        description: "Safe display name injected into the runtime environment.",
      },
    ],
    secrets: [
      {
        name: "admin_password",
        required: true,
        source: "existing_secret_ref",
        description: "Stored secret reference resolved only at deploy time.",
      },
    ],
  })),
  getAppTemplates: vi.fn(async () => []),
  getAgents: vi.fn(async () => [
    {
      id: "agent-1",
      node_id: "node-1",
      node_name: "simulated-node",
      name: "simulated-agent",
      version: "0.1.0",
      status: "online",
      last_seen_at: "2026-05-23T10:05:00Z",
      registered_at: "2026-05-23T10:00:00Z",
      created_at: "2026-05-23T10:00:00Z",
      updated_at: "2026-05-23T10:05:00Z",
    },
  ]),
  getSecrets: vi.fn(async () => [
    {
      id: "secret-1",
      name: "whoami-admin-password",
      scope: "global",
      description: "Admin password",
      metadata: {},
      created_at: "2026-06-04T09:00:00Z",
      updated_at: "2026-06-04T09:00:00Z",
      last_used_at: null,
      deleted_at: null,
    },
  ]),
  getAgent: vi.fn(async () => null),
  getNodes: vi.fn(async () => []),
  getNode: vi.fn(async () => null),
  getLatestNodeMetrics: vi.fn(async () => null),
  getRecentNodeMetrics: vi.fn(async () => []),
  getDeployments: vi.fn(async () => []),
  getDeployment: vi.fn(async () => null),
  getDeploymentEvents: vi.fn(async () => []),
  getDeploymentJobs: vi.fn(async () => []),
  getJobs: vi.fn(async () => []),
  getJob: vi.fn(async () => null),
  getJobLogs: vi.fn(async () => []),
  getLatestRuntimeCapabilities: vi.fn(async () => null),
  fetchSystemInfo: vi.fn(async () => null),
}));

import AppTemplateDetailPage from "../app/app-templates/[template_id]/page";
import { getAgents } from "../lib/api";

describe("AppTemplateDetailPage", () => {
  beforeEach(() => {
    vi.mocked(getAgents).mockResolvedValue([
      {
        id: "agent-1",
        node_id: "node-1",
        node_name: "simulated-node",
        name: "simulated-agent",
        version: "0.1.0",
        status: "online",
        last_seen_at: "2026-05-23T10:05:00Z",
        registered_at: "2026-05-23T10:00:00Z",
        created_at: "2026-05-23T10:00:00Z",
        updated_at: "2026-05-23T10:05:00Z",
      },
    ]);
  });

  it("renders template metadata and deploy form", async () => {
    const page = await AppTemplateDetailPage({
      params: Promise.resolve({ template_id: "whoami" }),
    });

    render(page);

    expect(screen.getByRole("heading", { name: "Whoami Parameterized" })).toBeInTheDocument();
    expect(screen.getByText("Whoami with validated parameters and injected secret-backed environment values.")).toBeInTheDocument();
    expect(screen.getByText("docker_compose")).toBeInTheDocument();
    expect(screen.getByText("testing")).toBeInTheDocument();
    expect(screen.getByText("64 MB")).toBeInTheDocument();
    expect(screen.getByText("18091")).toBeInTheDocument();
    expect(screen.getByLabelText("Agent")).toBeInTheDocument();
    expect(screen.getByLabelText("Deployment name")).toBeInTheDocument();
    expect(screen.getByLabelText("Site Name")).toBeInTheDocument();
    expect(screen.getByLabelText("Admin Password")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Create new secret" })).toHaveAttribute("href", "/secrets/new");
    expect(screen.getByRole("button", { name: "Deploy template" })).toBeInTheDocument();
  });

  it("renders the no-agents fallback when no agents exist", async () => {
    vi.mocked(getAgents).mockResolvedValueOnce([]);
    const page = await AppTemplateDetailPage({
      params: Promise.resolve({ template_id: "whoami" }),
    });

    render(page);

    expect(screen.getByText("No agents available for deployment.")).toBeInTheDocument();
  });
});
