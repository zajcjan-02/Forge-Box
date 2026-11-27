import { NextResponse } from "next/server";

import { createSecret } from "../../../lib/api";

type SecretCreateRequest = {
  name?: string;
  description?: string | null;
  value?: string;
  scope?: string;
};

export async function POST(request: Request) {
  const payload = (await request.json().catch(() => null)) as SecretCreateRequest | null;
  const name = payload?.name?.trim();
  const description = payload?.description?.trim() || null;
  const value = payload?.value;
  const scope = payload?.scope?.trim();

  if (!name) {
    return NextResponse.json({ error: "name is required." }, { status: 400 });
  }
  if (!value?.trim()) {
    return NextResponse.json({ error: "value is required." }, { status: 400 });
  }
  if (scope !== "global") {
    return NextResponse.json({ error: "scope must be global." }, { status: 400 });
  }

  const result = await createSecret({
    name,
    description,
    value,
    scope: "global",
  });

  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Secret creation failed." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
