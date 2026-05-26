const TOKEN_PATTERN = /fb_(?:agent|join)_[A-Za-z0-9_-]+/g;
const SENSITIVE_KEY_PATTERN = /(token|hash|password|secret|credential|api[_-]?key|private[_-]?key)/i;

export function sanitizeTextForDisplay(value: string): string {
  return value.replace(TOKEN_PATTERN, "[redacted-token]");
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
      Object.entries(value as Record<string, unknown>).map(([key, item], index) => [
        SENSITIVE_KEY_PATTERN.test(key) ? `[redacted-key-${index + 1}]` : key,
        sanitizeValueForDisplay(item),
      ]),
    );
  }

  return value;
}

export function formatJsonForDisplay(value: unknown): string {
  return JSON.stringify(sanitizeValueForDisplay(value), null, 2);
}
