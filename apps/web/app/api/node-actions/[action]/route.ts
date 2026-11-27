import { NextResponse } from "next/server";

import { refreshLocalHostInfo, refreshLocalMetrics } from "../../../../lib/api";

type RouteContext = {
  params: Promise<{
    action: string;
  }>;
};

export async function POST(_: Request, { params }: RouteContext) {
  const { action } = await params;

  let result;
  switch (action) {
    case "refresh-host-info":
      result = await refreshLocalHostInfo();
      break;
    case "refresh-metrics":
      result = await refreshLocalMetrics();
      break;
    default:
      return NextResponse.json({ error: "Node action not found." }, { status: 404 });
  }

  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Node action request failed." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
