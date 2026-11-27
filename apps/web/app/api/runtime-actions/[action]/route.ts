import { NextResponse } from "next/server";

import {
  deploySmokeApp,
  inspectRuntime,
  listSmokeDeployments,
  removeSmokeApp,
  stopSmokeApp,
} from "../../../../lib/api";

type RouteContext = {
  params: Promise<{
    action: string;
  }>;
};

type RuntimeActionRequest = {
  agentId?: string;
};

export async function POST(request: Request, { params }: RouteContext) {
  const { action } = await params;
  const payload = (await request.json().catch(() => null)) as RuntimeActionRequest | null;
  const agentId = payload?.agentId?.trim();

  if (!agentId) {
    return NextResponse.json({ error: "agentId is required." }, { status: 400 });
  }

  let result;
  switch (action) {
    case "inspect":
      result = await inspectRuntime(agentId);
      break;
    case "deploy":
      result = await deploySmokeApp(agentId);
      break;
    case "list":
      result = await listSmokeDeployments(agentId);
      break;
    case "stop":
      result = await stopSmokeApp(agentId);
      break;
    case "remove":
      result = await removeSmokeApp(agentId);
      break;
    default:
      return NextResponse.json({ error: "Runtime action not found." }, { status: 404 });
  }

  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Runtime action request failed." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
