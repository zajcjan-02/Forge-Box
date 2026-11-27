import { NextResponse } from "next/server";

import { createRestoreAsNew } from "../../../../../lib/api";

type RouteContext = {
  params: Promise<{
    id: string;
  }>;
};

type RestoreRequest = {
  agentId?: string;
  newDeploymentName?: string;
};

export async function POST(request: Request, { params }: RouteContext) {
  const { id } = await params;
  const payload = (await request.json().catch(() => null)) as RestoreRequest | null;
  const agentId = payload?.agentId?.trim();
  const newDeploymentName = payload?.newDeploymentName?.trim();

  if (!agentId) {
    return NextResponse.json({ error: "agentId is required." }, { status: 400 });
  }
  if (!newDeploymentName) {
    return NextResponse.json({ error: "newDeploymentName is required." }, { status: 400 });
  }

  const result = await createRestoreAsNew(id, agentId, newDeploymentName);
  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Restore request failed." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
