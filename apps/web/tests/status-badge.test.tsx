import { render, screen } from "@testing-library/react";

import { StatusBadge } from "../components/status/StatusBadge";

describe("StatusBadge", () => {
  it("renders a known status label", () => {
    render(<StatusBadge status="running" />);

    expect(screen.getByText("running")).toBeInTheDocument();
  });

  it("renders unknown statuses safely", () => {
    render(<StatusBadge status="mystery-state" />);

    expect(screen.getByText("mystery-state")).toBeInTheDocument();
  });
});
