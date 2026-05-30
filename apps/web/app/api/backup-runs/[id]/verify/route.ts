import { NextResponse } from "next/server";

import { verifyBackupRun } from "../../../../../lib/api";

type RouteContext = {
  params: Promise<{
    id: string;
  }>;
};

export async function POST(_: Request, { params }: RouteContext) {
  const { id } = await params;
  const result = await verifyBackupRun(id);

  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Backup verification request failed." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
