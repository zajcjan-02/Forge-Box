import { render, screen } from "@testing-library/react";
import { beforeEach, describe, it, vi } from "vitest";

vi.mock("../lib/api", () => ({
  getAppTemplate: vi.fn(async () => ({
    id: "whoami",
    name: "Whoami",
    version: "1.0.0",
    description: "Small HTTP service for testing deployments.",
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
        host_port: 18081,
        protocol: "tcp",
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

    expect(screen.getByRole("heading", { name: "Whoami" })).toBeInTheDocument();
    expect(screen.getByText("Small HTTP service for testing deployments.")).toBeInTheDocument();
    expect(screen.getByText("docker_compose")).toBeInTheDocument();
    expect(screen.getByText("testing")).toBeInTheDocument();
    expect(screen.getByText("64 MB")).toBeInTheDocument();
    expect(screen.getByText("18081")).toBeInTheDocument();
    expect(screen.getByLabelText("Agent")).toBeInTheDocument();
    expect(screen.getByLabelText("Deployment name")).toBeInTheDocument();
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
