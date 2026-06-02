import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";

import { buildLoginPath } from "./lib/auth-navigation";
import { AUTH_TOKEN_COOKIE_NAME } from "./lib/auth-session";

export function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  if (pathname === "/login") {
    return NextResponse.next();
  }

  const accessToken = request.cookies.get(AUTH_TOKEN_COOKIE_NAME)?.value?.trim();
  if (accessToken) {
    return NextResponse.next();
  }

  const loginUrl = request.nextUrl.clone();
  loginUrl.pathname = "/login";
  loginUrl.search = buildLoginPath("auth-required", `${pathname}${search}`).replace("/login", "");

  return NextResponse.redirect(loginUrl);
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico).*)"],
};
