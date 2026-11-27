import { render, screen } from "@testing-library/react";

import { StatusBadge } from "../components/status/StatusBadge";

describe("StatusBadge", () => {
  it("renders a known status label", () => {
    render(<StatusBadge status="running" />);

    expect(screen.getByText("running")).toBeInTheDocument();
  });

  it.each(["pending", "active", "disabled", "failed", "removed", "healthy", "degraded", "open", "resolved"])(
    "renders gateway route status %s",
    (status) => {
      render(<StatusBadge status={status} />);

      expect(screen.getByText(status)).toBeInTheDocument();
    },
  );

  it("renders unknown statuses safely", () => {
    render(<StatusBadge status="mystery-state" />);

    expect(screen.getByText("mystery-state")).toBeInTheDocument();
  });
});
