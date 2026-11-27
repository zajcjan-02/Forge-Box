const TOKEN_PATTERN = /fb_(?:agent|join)_[A-Za-z0-9_-]+/g;
const TRACEBACK_PATTERN = /Traceback \(most recent call last\):/i;
const SENSITIVE_INLINE_VALUE_PATTERN =
  /\b(?:authorization|cookie|session|password|credential|api[_-]?key|private[_-]?key)\b\s*[:=]\s*\S+/i;
const SENSITIVE_ASSIGNMENT_PATTERN = /\b(?:secret|token)\b\s*=\s*\S+/i;
const BEARER_TOKEN_PATTERN = /\bbearer\s+[A-Za-z0-9._-]{8,}/gi;
const CAMEL_CASE_BOUNDARY_PATTERN = /([a-z0-9])([A-Z])/g;
const KEY_SPLIT_PATTERN = /[^a-z0-9]+/;
const REDACTED_SECRET_VALUE = "[REDACTED]";
const SENSITIVE_SINGLE_PART_KEYS = new Set([
  "token",
  "secret",
  "password",
  "credential",
  "session",
  "cookie",
  "authorization",
  "plaintext",
  "ciphertext",
]);
const SENSITIVE_MULTI_PART_KEYS = new Set([
  "api:key",
  "private:key",
  "agent:token",
  "join:token",
  "session:token",
  "token:hash",
  "encrypted:value",
]);

function keyParts(key: string): string[] {
  return key
    .trim()
    .replace(CAMEL_CASE_BOUNDARY_PATTERN, "$1_$2")
    .toLowerCase()
    .split(KEY_SPLIT_PATTERN)
    .filter(Boolean);
}

export function containsSensitiveKey(key: string): boolean {
  const parts = keyParts(key);

  if (parts.length === 0) {
    return false;
  }

  if (parts.some((part) => SENSITIVE_SINGLE_PART_KEYS.has(part))) {
    return true;
  }

  for (let index = 0; index < parts.length - 1; index += 1) {
    if (SENSITIVE_MULTI_PART_KEYS.has(`${parts[index]}:${parts[index + 1]}`)) {
      return true;
    }
  }

  return false;
}

export function sanitizeTextForDisplay(value: string): string {
  if (TRACEBACK_PATTERN.test(value)) {
    return REDACTED_SECRET_VALUE;
  }
  if (SENSITIVE_INLINE_VALUE_PATTERN.test(value)) {
    return REDACTED_SECRET_VALUE;
  }
  if (SENSITIVE_ASSIGNMENT_PATTERN.test(value)) {
    return REDACTED_SECRET_VALUE;
  }

  return value.replace(BEARER_TOKEN_PATTERN, REDACTED_SECRET_VALUE).replace(TOKEN_PATTERN, "[redacted-token]");
}

export function sanitizeValueForDisplay(value: unknown): unknown {
  if (typeof value === "string") {
    return sanitizeTextForDisplay(value);
  }

  if (Array.isArray(value)) {
    return value.map((item) => sanitizeValueForDisplay(item));
  }

  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value as Record<string, unknown>).map(([key, item], index) => {
        if (containsSensitiveKey(key)) {
          return [`[redacted-key-${index + 1}]`, REDACTED_SECRET_VALUE];
        }

        return [key, sanitizeValueForDisplay(item)];
      }),
    );
  }

  return value;
}

export function formatJsonForDisplay(value: unknown): string {
  return JSON.stringify(sanitizeValueForDisplay(value), null, 2);
}
