import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

vi.mock("../lib/api", () => ({
  fetchSystemInfo: async () => null,
}));

import HomePage from "../app/page";


describe("HomePage", () => {
  it("renders the Stage 2 shell content", async () => {
    const page = await HomePage();

    render(page);

    expect(
      screen.getByRole("heading", {
        name: "ForgeBox",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("Stage 2 Agent Registration Foundation")).toBeInTheDocument();
    expect(
      screen.getByText("ForgeBox can now accept a minimal remote agent registration and heartbeat."),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View nodes" })).toHaveAttribute("href", "/nodes");
    expect(screen.getByRole("link", { name: "View agents" })).toHaveAttribute("href", "/agents");
  });
});
