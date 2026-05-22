import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

vi.mock("../lib/api", () => ({
  fetchSystemInfo: async () => null,
}));

import HomePage from "../app/page";


describe("HomePage", () => {
  it("renders the Stage 0 shell content", async () => {
    const page = await HomePage();

    render(page);

    expect(
      screen.getByRole("heading", {
        name: "ForgeBox",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("Stage 0 Infrastructure Shell")).toBeInTheDocument();
    expect(
      screen.getByText("This is the initial infrastructure shell for ForgeBox."),
    ).toBeInTheDocument();
  });
});
