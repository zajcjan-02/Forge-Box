import { NextResponse } from "next/server";

import { deleteSecret } from "../../../../lib/api";

type RouteContext = {
  params: Promise<{
    id: string;
  }>;
};

export async function DELETE(_: Request, { params }: RouteContext) {
  const { id } = await params;
  const secretId = id.trim();

  if (!secretId) {
    return NextResponse.json({ error: "id is required." }, { status: 400 });
  }

  const result = await deleteSecret(secretId);
  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Secret deletion failed." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
