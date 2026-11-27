export const DEFAULT_POST_LOGIN_PATH = "/";

export function sanitizeNextPath(nextPath: string | null | undefined): string {
  if (!nextPath || !nextPath.startsWith("/") || nextPath.startsWith("//") || nextPath.startsWith("/login")) {
    return DEFAULT_POST_LOGIN_PATH;
  }

  return nextPath;
}

export function buildLoginPath(
  reason = "auth-required",
  nextPath: string | null | undefined = DEFAULT_POST_LOGIN_PATH,
): string {
  const safeNextPath = sanitizeNextPath(nextPath);
  const searchParams = new URLSearchParams();

  if (reason) {
    searchParams.set("reason", reason);
  }
  if (safeNextPath !== DEFAULT_POST_LOGIN_PATH) {
    searchParams.set("next", safeNextPath);
  }

  const query = searchParams.toString();
  return query ? `/login?${query}` : "/login";
}
