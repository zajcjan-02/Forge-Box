import { NextResponse } from "next/server";

import { createBackupPolicy } from "../../../lib/api";
import type { BackupScopeValue } from "../../../lib/api-types";

type BackupPolicyCreateRequest = {
  deploymentId?: string;
  name?: string;
  scopes?: unknown;
};

const ALLOWED_SCOPES = new Set([
  "deployment_metadata",
  "deployment_compose_directory",
  "deployment_named_volumes",
] as const satisfies BackupScopeValue[]);

export async function POST(request: Request) {
  const payload = (await request.json().catch(() => null)) as BackupPolicyCreateRequest | null;
  const deploymentId = payload?.deploymentId?.trim();
  const name = payload?.name?.trim();
  const scopes = Array.isArray(payload?.scopes)
    ? payload.scopes.filter(
        (scope): scope is BackupScopeValue =>
          typeof scope === "string" && ALLOWED_SCOPES.has(scope as BackupScopeValue),
      )
    : [];

  if (!deploymentId) {
    return NextResponse.json({ error: "deploymentId is required." }, { status: 400 });
  }
  if (!name) {
    return NextResponse.json({ error: "name is required." }, { status: 400 });
  }
  if (scopes.length === 0) {
    return NextResponse.json({ error: "At least one allowed scope is required." }, { status: 400 });
  }

  const result = await createBackupPolicy({
    deployment_id: deploymentId,
    name,
    target_type: "local_agent_filesystem",
    scopes,
  });

  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Backup policy request failed." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
