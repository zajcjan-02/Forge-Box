import { NextResponse } from "next/server";

import { updateBackupPolicy } from "../../../../lib/api";

type RouteContext = {
  params: Promise<{
    id: string;
  }>;
};

type BackupPolicyUpdateRequest = {
  enabled?: boolean;
};

export async function PATCH(request: Request, { params }: RouteContext) {
  const { id } = await params;
  const payload = (await request.json().catch(() => null)) as BackupPolicyUpdateRequest | null;

  if (typeof payload?.enabled !== "boolean") {
    return NextResponse.json({ error: "enabled is required." }, { status: 400 });
  }

  const result = await updateBackupPolicy(id, { enabled: payload.enabled });

  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Backup policy update failed." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
