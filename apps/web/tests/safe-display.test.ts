import {
  containsSensitiveKey,
  formatJsonForDisplay,
  sanitizeTextForDisplay,
  sanitizeValueForDisplay,
} from "../lib/safe-display";

describe("safe-display", () => {
  it("redacts token-like strings in plain text", () => {
    expect(sanitizeTextForDisplay("token=fb_agent_example")).toBe("[REDACTED]");
  });

  it("redacts inline bearer, password, and traceback text", () => {
    expect(sanitizeTextForDisplay("Bearer abcdefghiJKL12345")).toBe("[REDACTED]");
    expect(sanitizeTextForDisplay("password=super-secret-value")).toBe("[REDACTED]");
    expect(sanitizeTextForDisplay("Traceback (most recent call last):\nboom")).toBe("[REDACTED]");
  });

  it("redacts sensitive keys recursively while preserving safe values", () => {
    const sanitized = sanitizeValueForDisplay({
      agent_token: "fb_agent_secret",
      private_key: "fb_join_private_secret",
      encrypted_value: "ciphertext",
      plaintext: "stored-secret-value",
      nested: {
        api_key: "fb_agent_api_secret",
        password: "fb_join_password_secret",
        sessionToken: "opaque-session-token",
        plain: "ok",
      },
    });

    const serialized = JSON.stringify(sanitized);

    expect(serialized).toContain("[redacted-key");
    expect(serialized).toContain("[REDACTED]");
    expect(serialized).toContain("ok");
    expect(serialized).not.toContain("agent_token");
    expect(serialized).not.toContain("private_key");
    expect(serialized).not.toContain("api_key");
    expect(serialized).not.toContain("password");
    expect(serialized).not.toContain("sessionToken");
    expect(serialized).not.toContain("encrypted_value");
    expect(serialized).not.toContain("plaintext");
    expect(serialized).not.toContain("fb_agent_secret");
    expect(serialized).not.toContain("fb_join_private_secret");
    expect(serialized).not.toContain("ciphertext");
    expect(serialized).not.toContain("stored-secret-value");
  });

  it("does not over-redact harmless key names", () => {
    expect(containsSensitiveKey("tokenizer")).toBe(false);
    expect(containsSensitiveKey("secretary")).toBe(false);
    expect(containsSensitiveKey("api_version")).toBe(false);
  });

  it("formats sanitized JSON for display", () => {
    const formatted = formatJsonForDisplay({
      token_hash: "deadbeef",
      nested: { credential: "fb_agent_credential_secret" },
    });

    expect(formatted).toContain("[redacted-key");
    expect(formatted).not.toContain("token_hash");
    expect(formatted).not.toContain("credential");
    expect(formatted).not.toContain("deadbeef");
    expect(formatted).not.toContain("fb_agent_credential_secret");
  });
});
