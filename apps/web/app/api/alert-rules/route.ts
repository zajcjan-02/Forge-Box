import { NextResponse } from "next/server";

import { createAlertRule } from "../../../lib/api";

type AlertRuleCreateRequest = {
  name?: string;
  ruleType?: string;
  severity?: string;
  targetType?: string;
  targetId?: string;
  cooldownSeconds?: number;
  threshold?: {
    staleAfterSeconds?: number;
  };
};

export async function POST(request: Request) {
  const payload = (await request.json().catch(() => null)) as AlertRuleCreateRequest | null;
  const name = payload?.name?.trim();
  const ruleType = payload?.ruleType?.trim();
  const severity = payload?.severity?.trim();
  const targetType = payload?.targetType?.trim();
  const targetId = payload?.targetId?.trim() || null;
  const cooldownSeconds = payload?.cooldownSeconds;
  const staleAfterSeconds = payload?.threshold?.staleAfterSeconds;

  if (!name) {
    return NextResponse.json({ error: "name is required." }, { status: 400 });
  }
  if (!ruleType) {
    return NextResponse.json({ error: "ruleType is required." }, { status: 400 });
  }
  if (!severity) {
    return NextResponse.json({ error: "severity is required." }, { status: 400 });
  }
  if (!targetType) {
    return NextResponse.json({ error: "targetType is required." }, { status: 400 });
  }
  if (!targetId) {
    return NextResponse.json({ error: "targetId is required." }, { status: 400 });
  }
  if (!Number.isInteger(cooldownSeconds) || (cooldownSeconds ?? -1) < 0) {
    return NextResponse.json({ error: "cooldownSeconds must be a non-negative integer." }, { status: 400 });
  }

  const threshold =
    ruleType === "agent_stale"
      ? { stale_after_seconds: staleAfterSeconds }
      : {};

  const result = await createAlertRule({
    name,
    rule_type: ruleType,
    severity,
    target_type: targetType,
    target_id: targetId,
    enabled: true,
    threshold,
    cooldown_seconds: cooldownSeconds,
    metadata: {},
  });

  if (result.data === null) {
    return NextResponse.json(
      { error: result.error ?? "Alert rule creation failed." },
      { status: result.status || 500 },
    );
  }

  return NextResponse.json(result.data, { status: result.status });
}
