import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

vi.mock("../lib/api", () => ({
  fetchSystemInfo: async () => null,
}));

import HomePage from "../app/page";


describe("HomePage", () => {
  it("renders the Stage 4 shell content", async () => {
    const page = await HomePage();

    render(page);

    expect(
      screen.getByRole("heading", {
        name: "ForgeBox",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("Stage 4 Job System Foundation")).toBeInTheDocument();
    expect(
      screen.getByText("ForgeBox can now accept a minimal remote agent, receive metrics from it, and dispatch a safe allowlisted diagnostic job lifecycle."),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View nodes" })).toHaveAttribute("href", "/nodes");
    expect(screen.getByRole("link", { name: "View agents" })).toHaveAttribute("href", "/agents");
    expect(screen.getByRole("link", { name: "View jobs" })).toHaveAttribute("href", "/jobs");
    expect(screen.getByRole("link", { name: "View deployments" })).toHaveAttribute(
      "href",
      "/deployments",
    );
  });
});
