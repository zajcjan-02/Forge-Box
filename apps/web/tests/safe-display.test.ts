import {
  formatJsonForDisplay,
  sanitizeTextForDisplay,
  sanitizeValueForDisplay,
} from "../lib/safe-display";

describe("safe-display", () => {
  it("redacts token-like strings in plain text", () => {
    expect(sanitizeTextForDisplay("token=fb_agent_example")).toBe("token=[redacted-token]");
  });

  it("redacts sensitive keys recursively while preserving safe values", () => {
    const sanitized = sanitizeValueForDisplay({
      agent_token: "fb_agent_secret",
      private_key: "fb_join_private_secret",
      nested: {
        api_key: "fb_agent_api_secret",
        password: "fb_join_password_secret",
        plain: "ok",
      },
    });

    const serialized = JSON.stringify(sanitized);

    expect(serialized).toContain("[redacted-key");
    expect(serialized).toContain("[redacted-token]");
    expect(serialized).toContain("ok");
    expect(serialized).not.toContain("agent_token");
    expect(serialized).not.toContain("private_key");
    expect(serialized).not.toContain("api_key");
    expect(serialized).not.toContain("password");
    expect(serialized).not.toContain("fb_agent_secret");
    expect(serialized).not.toContain("fb_join_private_secret");
  });

  it("formats sanitized JSON for display", () => {
    const formatted = formatJsonForDisplay({
      token_hash: "deadbeef",
      nested: { credential: "fb_agent_credential_secret" },
    });

    expect(formatted).toContain("[redacted-key");
    expect(formatted).not.toContain("token_hash");
    expect(formatted).not.toContain("credential");
    expect(formatted).not.toContain("fb_agent_credential_secret");
  });
});
