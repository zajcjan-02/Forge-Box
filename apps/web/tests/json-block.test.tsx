import { render, screen } from "@testing-library/react";

import { JsonBlock } from "../components/ui/JsonBlock";

describe("JsonBlock", () => {
  it("renders JSON safely and redacts sensitive keys and tokens", () => {
    render(
      <JsonBlock
        value={{
          requested_by: "web",
          token_hash: "deadbeef",
          agent_token: "fb_agent_secret",
        }}
      />,
    );

    expect(screen.getByText(/requested_by/i)).toBeInTheDocument();
    expect(screen.getByText(/redacted-key/i)).toBeInTheDocument();
    expect(screen.queryByText("token_hash")).not.toBeInTheDocument();
    expect(screen.queryByText("fb_agent_secret")).not.toBeInTheDocument();
  });
});
