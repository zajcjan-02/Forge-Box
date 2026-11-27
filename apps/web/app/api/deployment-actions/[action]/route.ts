import { NextResponse } from "next/server";

import {
  refreshDeployment,
  removeDeployment,
  restartDeployment,
  startDeployment,
  stopDeployment,
} from "../../../../lib/api";

type RouteContext = {
  params: Promise<{
    action: string;
  }>;
};

type DeploymentActionRequest = {
  deploymentId?: string;
};

export async function POST(request: Request, { params }: RouteContext) {
  const { action } = await params;
  const payload = (await request.json().catch(() => null)) as DeploymentActionRequest | null;
  const deploymentId = payload?.deploymentId?.trim();

  if (!deploymentId) {
    return NextResponse.json({ error: "deploymentId is required." }, { status: 400 });
  }

  let result;
  switch (action) {
    case "refresh":
      result = await refreshDeployment(deploymentId);
      break;
    case "start":
      result = await startDeployment(deploymentId);
      break;
    case "stop":
      result = await stopDeployment(deploymentId);
      break;
    case "restart":
      result = await restartDeployment(deploymentId);
      break;
    case "remove":
      result = await removeDeployment(deploymentId);
      break;
    default:
      return NextResponse.json({ error: "Deployment action not found." }, { status: 404 });
  }

  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Deployment action request failed." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
