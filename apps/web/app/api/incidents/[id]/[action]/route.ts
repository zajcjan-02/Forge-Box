import { NextResponse } from "next/server";

import { acknowledgeIncident, closeIncident, resolveIncident } from "../../../../../lib/api";

type RouteContext = {
  params: Promise<{
    id: string;
    action: string;
  }>;
};

export async function POST(request: Request, { params }: RouteContext) {
  const { id, action } = await params;
  const incidentId = id.trim();
  const payload = (await request.json().catch(() => null)) as Record<string, unknown> | null;

  if (!incidentId) {
    return NextResponse.json({ error: "id is required." }, { status: 400 });
  }

  let result;
  switch (action) {
    case "acknowledge":
      result = await acknowledgeIncident(incidentId, payload ?? {});
      break;
    case "resolve":
      result = await resolveIncident(incidentId, payload ?? {});
      break;
    case "close":
      result = await closeIncident(incidentId, payload ?? {});
      break;
    default:
      return NextResponse.json({ error: "Incident action not found." }, { status: 404 });
  }

  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Incident action failed." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
