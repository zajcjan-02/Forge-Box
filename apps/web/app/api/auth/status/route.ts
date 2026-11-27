import { NextResponse } from "next/server";

import { requestJson } from "../../../../lib/api-client";
import type { AuthStatusResponse } from "../../../../lib/auth-types";

export async function GET() {
  const result = await requestJson<AuthStatusResponse>("/api/v1/auth/status", {
    authMode: "none",
    redirectOnUnauthorized: false,
  });

  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Unable to load auth status." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
