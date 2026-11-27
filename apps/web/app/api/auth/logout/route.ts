import { NextResponse } from "next/server";

import { requestJson } from "../../../../lib/api-client";
import type { AuthLogoutResponse } from "../../../../lib/auth-types";

export async function POST() {
  const result = await requestJson<AuthLogoutResponse>("/api/v1/auth/logout", {
    method: "POST",
    redirectOnUnauthorized: false,
  });

  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Logout request failed." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
