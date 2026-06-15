import Link from "next/link";

import { IncidentSummaryCard } from "../../../components/health/IncidentSummaryCard";
import { LatestHealthCard } from "../../../components/health/LatestHealthCard";
import { PageHeader } from "../../../components/layout/PageHeader";
import { StatusBadge } from "../../../components/status/StatusBadge";
import { Card } from "../../../components/ui/Card";
import { ErrorState } from "../../../components/ui/ErrorState";
import { JsonBlock } from "../../../components/ui/JsonBlock";
import { getAlertRule, getIncidents, getLatestTargetHealth } from "../../../lib/api";
import {
  buildHealthTargetHref,
  formatAlertRuleType,
  formatHealthTargetType,
} from "../../../lib/health";

type AlertRuleDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};

export default async function AlertRuleDetailPage({ params }: AlertRuleDetailPageProps) {
  const { id } = await params;
  const ruleResult = await getAlertRule(id);
  const rule = ruleResult.data;

  if (!rule) {
    return (
      <div className="space-y-4">
        <ErrorState title="Alert rule not found." message={ruleResult.error ?? "The requested alert rule could not be loaded."} />
        <Link href="/alert-rules" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
          Back to alert rules
        </Link>
      </div>
    );
  }

  const [incidentsResult, latestHealthResult] = await Promise.all([
    getIncidents({ ruleId: rule.id, limit: 10 }),
    rule.target_id ? getLatestTargetHealth(rule.target_type, rule.target_id) : Promise.resolve({ data: null, error: null, status: 200 }),
  ]);
  const targetHref = rule.target_id ? buildHealthTargetHref(rule.target_type, rule.target_id) : null;

  return (
    <div className="space-y-6">
      <PageHeader
        title={rule.name}
        description="Rule definition, target scope, threshold values, and related incidents."
        actions={
          <div className="flex flex-wrap items-center gap-4">
            <Link href="/alert-rules" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
              Back to alert rules
            </Link>
            <Link href="/alert-rules/new" className="inline-flex text-sm font-medium text-emerald-300 hover:text-emerald-200">
              Create another rule
            </Link>
          </div>
        }
      />
      <div className="grid gap-6 xl:grid-cols-[1.05fr_0.95fr]">
        <Card title="Overview" description="Current rule type, target scope, severity, and lifecycle metadata.">
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <StatusBadge status={rule.severity} />
              <StatusBadge status={rule.enabled ? "active" : "disabled"} />
            </div>
            <dl className="grid gap-4 sm:grid-cols-2">
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Rule type</dt>
                <dd className="mt-1 text-sm text-slate-200">{formatAlertRuleType(rule.rule_type)}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Target type</dt>
                <dd className="mt-1 text-sm text-slate-200">{formatHealthTargetType(rule.target_type)}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Target</dt>
                <dd className="mt-1 text-sm text-slate-200">
                  {rule.target_id ? (
                    targetHref ? (
                      <Link href={targetHref} className="text-sky-300 hover:text-sky-200">
                        {rule.target_id}
                      </Link>
                    ) : (
                      rule.target_id
                    )
                  ) : (
                    "All matching targets"
                  )}
                </dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Cooldown</dt>
                <dd className="mt-1 text-sm text-slate-200">{`${rule.cooldown_seconds}s`}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Created at</dt>
                <dd className="mt-1 text-sm text-slate-200">{rule.created_at}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Updated at</dt>
                <dd className="mt-1 text-sm text-slate-200">{rule.updated_at}</dd>
              </div>
            </dl>
          </div>
        </Card>
        <Card title="Threshold" description="Sanitized threshold payload stored for this rule.">
          <JsonBlock value={rule.threshold} />
        </Card>
      </div>
      {rule.target_id ? (
        <LatestHealthCard
          title="Latest Target Health"
          description="Most recent health snapshot for the alert rule target."
          snapshot={latestHealthResult.data}
          error={latestHealthResult.error}
          emptyTitle="No target health snapshot yet."
          emptyDescription="This rule target has not reported any health snapshots yet."
        />
      ) : null}
      <IncidentSummaryCard
        title="Related Incidents"
        description="Newest incidents opened from this alert rule."
        incidents={incidentsResult.data ?? []}
        error={incidentsResult.error}
        emptyTitle="No incidents for this rule."
        emptyDescription="Incidents will appear here after this rule evaluates to a failing condition."
      />
      <Card title="Metadata" description="Redacted metadata stored on the alert rule.">
        <JsonBlock value={rule.metadata} />
      </Card>
    </div>
  );
}
