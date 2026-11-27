import { NextResponse } from "next/server";

import { requestJson } from "../../../../lib/api-client";
import type { AuthUser } from "../../../../lib/auth-types";

export async function GET() {
  const result = await requestJson<AuthUser>("/api/v1/auth/me", {
    redirectOnUnauthorized: false,
  });

  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Unable to load current user." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
