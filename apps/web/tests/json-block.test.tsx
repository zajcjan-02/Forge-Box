import { render, screen } from "@testing-library/react";

import { JsonBlock } from "../components/ui/JsonBlock";

describe("JsonBlock", () => {
  it("renders JSON safely and redacts sensitive keys and tokens", () => {
    render(
      <JsonBlock
        value={{
          requested_by: "web",
          tokenizer: "bpe",
          token_hash: "deadbeef",
          encrypted_value: "ciphertext",
          agent_token: "fb_agent_secret",
        }}
      />,
    );

    expect(screen.getByText(/requested_by/i)).toBeInTheDocument();
    expect(screen.getByText(/tokenizer/i)).toBeInTheDocument();
    expect(screen.getByText(/redacted-key/i)).toBeInTheDocument();
    expect(screen.queryByText("token_hash")).not.toBeInTheDocument();
    expect(screen.queryByText("encrypted_value")).not.toBeInTheDocument();
    expect(screen.queryByText("deadbeef")).not.toBeInTheDocument();
    expect(screen.queryByText("ciphertext")).not.toBeInTheDocument();
    expect(screen.queryByText("fb_agent_secret")).not.toBeInTheDocument();
  });
});
