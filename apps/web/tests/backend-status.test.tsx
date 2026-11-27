import { render, screen } from "@testing-library/react";

import { BackendStatus } from "../components/backend-status";


describe("BackendStatus", () => {
  it("shows a fallback when backend info is unavailable", () => {
    render(<BackendStatus systemInfo={null} />);

    expect(screen.getByText("Backend: unavailable")).toBeInTheDocument();
  });

  it("shows backend metadata when backend info is available", () => {
    render(
        <BackendStatus
        systemInfo={{
          name: "ForgeBox API",
          stage: "stage16b",
          version: "0.1.0",
        }}
      />,
    );

    expect(screen.getByText("Backend: connected")).toBeInTheDocument();
    expect(screen.getByText("ForgeBox API")).toBeInTheDocument();
    expect(screen.getByText("stage16b")).toBeInTheDocument();
    expect(screen.getByText("0.1.0")).toBeInTheDocument();
  });
});
