import { NextResponse } from "next/server";

import { deployAppTemplateWithParameters } from "../../../../../lib/api";

type RouteContext = {
  params: Promise<{
    templateId: string;
  }>;
};

type DeployRequest = {
  agentId?: string;
  deploymentName?: string;
  parameters?: Record<string, unknown>;
  secrets?: Record<string, { secretId?: string }>;
};

export async function POST(request: Request, { params }: RouteContext) {
  const { templateId } = await params;
  const payload = (await request.json().catch(() => null)) as DeployRequest | null;
  const agentId = payload?.agentId?.trim();
  const deploymentName = payload?.deploymentName?.trim();
  const parameters =
    payload?.parameters && typeof payload.parameters === "object" && !Array.isArray(payload.parameters)
      ? payload.parameters
      : {};
  const secrets =
    payload?.secrets && typeof payload.secrets === "object" && !Array.isArray(payload.secrets)
      ? Object.fromEntries(
          Object.entries(payload.secrets).map(([name, reference]) => [
            name,
            { secret_id: reference?.secretId?.trim() ?? "" },
          ]),
        )
      : {};

  if (!agentId) {
    return NextResponse.json({ error: "agentId is required." }, { status: 400 });
  }
  if (!deploymentName) {
    return NextResponse.json({ error: "deploymentName is required." }, { status: 400 });
  }

  const result = await deployAppTemplateWithParameters(templateId, {
    agent_id: agentId,
    deployment_name: deploymentName,
    parameters,
    secrets,
  });
  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Template deployment request failed." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
