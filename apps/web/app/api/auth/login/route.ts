import { NextResponse } from "next/server";

import { requestJson } from "../../../../lib/api-client";
import type { AuthLoginResponse } from "../../../../lib/auth-types";

type LoginRequest = {
  email?: string;
  password?: string;
};

export async function POST(request: Request) {
  const payload = (await request.json().catch(() => null)) as LoginRequest | null;
  const email = payload?.email?.trim();
  const password = payload?.password;

  if (!email || !password?.trim()) {
    return NextResponse.json(
      { error: "Email and password are required." },
      { status: 400 },
    );
  }

  const result = await requestJson<AuthLoginResponse>("/api/v1/auth/login", {
    method: "POST",
    authMode: "none",
    redirectOnUnauthorized: false,
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      email,
      password,
    }),
  });

  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Invalid credentials." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
