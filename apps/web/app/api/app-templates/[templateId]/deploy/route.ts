import { NextResponse } from "next/server";

import { deployAppTemplate } from "../../../../../lib/api";

type RouteContext = {
  params: Promise<{
    templateId: string;
  }>;
};

type DeployRequest = {
  agentId?: string;
  deploymentName?: string;
};

export async function POST(request: Request, { params }: RouteContext) {
  const { templateId } = await params;
  const payload = (await request.json().catch(() => null)) as DeployRequest | null;
  const agentId = payload?.agentId?.trim();
  const deploymentName = payload?.deploymentName?.trim();

  if (!agentId) {
    return NextResponse.json({ error: "agentId is required." }, { status: 400 });
  }
  if (!deploymentName) {
    return NextResponse.json({ error: "deploymentName is required." }, { status: 400 });
  }

  const result = await deployAppTemplate(templateId, agentId, deploymentName);
  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Template deployment request failed." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
