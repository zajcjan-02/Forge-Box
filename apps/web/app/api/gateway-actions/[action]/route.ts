import { NextResponse } from "next/server";

import {
  applyGatewayConfig,
  applyGatewayRoute,
  createDeploymentGatewayRoute,
  disableGatewayRoute,
  removeGatewayRoute,
} from "../../../../lib/api";

type RouteContext = {
  params: Promise<{
    action: string;
  }>;
};

type GatewayActionRequest = {
  deploymentId?: string;
  routeId?: string;
  routeSlug?: string;
};

export async function POST(request: Request, { params }: RouteContext) {
  const { action } = await params;
  const payload = (await request.json().catch(() => null)) as GatewayActionRequest | null;

  let result;
  switch (action) {
    case "create": {
      const deploymentId = payload?.deploymentId?.trim();
      const routeSlug = payload?.routeSlug?.trim();
      if (!deploymentId) {
        return NextResponse.json({ error: "deploymentId is required." }, { status: 400 });
      }
      if (!routeSlug) {
        return NextResponse.json({ error: "routeSlug is required." }, { status: 400 });
      }
      result = await createDeploymentGatewayRoute(deploymentId, routeSlug);
      break;
    }
    case "apply": {
      const routeId = payload?.routeId?.trim();
      if (!routeId) {
        return NextResponse.json({ error: "routeId is required." }, { status: 400 });
      }
      result = await applyGatewayRoute(routeId);
      break;
    }
    case "disable": {
      const routeId = payload?.routeId?.trim();
      if (!routeId) {
        return NextResponse.json({ error: "routeId is required." }, { status: 400 });
      }
      result = await disableGatewayRoute(routeId);
      break;
    }
    case "remove": {
      const routeId = payload?.routeId?.trim();
      if (!routeId) {
        return NextResponse.json({ error: "routeId is required." }, { status: 400 });
      }
      result = await removeGatewayRoute(routeId);
      break;
    }
    case "apply-config":
      result = await applyGatewayConfig();
      break;
    default:
      return NextResponse.json({ error: "Gateway action not found." }, { status: 404 });
  }

  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Gateway action request failed." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
