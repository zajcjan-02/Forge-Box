import { describe, expect, it } from "vitest";
import { NextRequest } from "next/server";

import { AUTH_TOKEN_COOKIE_NAME } from "../lib/auth-session";
import { middleware } from "../middleware";

describe("middleware", () => {
  it("redirects unauthenticated app routes to login", () => {
    const response = middleware(new NextRequest("http://localhost:3000/deployments"));

    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe("http://localhost:3000/login?reason=auth-required&next=%2Fdeployments");
  });

  it("allows authenticated app routes through", () => {
    const request = new NextRequest("http://localhost:3000/deployments", {
      headers: {
        cookie: `${AUTH_TOKEN_COOKIE_NAME}=secret-token`,
      },
    });

    const response = middleware(request);

    expect(response.headers.get("location")).toBeNull();
    expect(response.headers.get("x-middleware-next")).toBe("1");
  });

  it("allows the login route without a token", () => {
    const response = middleware(new NextRequest("http://localhost:3000/login"));

    expect(response.headers.get("location")).toBeNull();
    expect(response.headers.get("x-middleware-next")).toBe("1");
  });
});
