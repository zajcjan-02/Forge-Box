import { render, screen } from "@testing-library/react";

import { EmptyState } from "../components/ui/EmptyState";
import { ErrorState } from "../components/ui/ErrorState";

describe("EmptyState", () => {
  it("renders title and description", () => {
    render(<EmptyState title="No deployments yet." description="Deploy the smoke app to begin." />);

    expect(screen.getByText("No deployments yet.")).toBeInTheDocument();
    expect(screen.getByText("Deploy the smoke app to begin.")).toBeInTheDocument();
  });
});

describe("ErrorState", () => {
  it("renders a readable error", () => {
    render(<ErrorState title="Could not load nodes." message="Try again after the API is available." />);

    expect(screen.getByText("Could not load nodes.")).toBeInTheDocument();
    expect(screen.getByText("Try again after the API is available.")).toBeInTheDocument();
  });
});
