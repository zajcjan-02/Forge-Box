import Link from "next/link";

import { PageHeader } from "../../components/layout/PageHeader";
import { StatusBadge } from "../../components/status/StatusBadge";
import { Card } from "../../components/ui/Card";
import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorState } from "../../components/ui/ErrorState";
import { getAlertRules, type AlertRuleFilters } from "../../lib/api";
import {
  CURATED_ALERT_RULE_TYPES,
  buildHealthTargetHref,
  formatAlertRuleType,
  formatHealthTargetType,
} from "../../lib/health";

type AlertRulesPageProps = {
  searchParams?: Promise<Record<string, string | string[] | undefined>>;
};

function readSearchParam(
  searchParams: Record<string, string | string[] | undefined> | undefined,
  key: string,
): string | undefined {
  const value = searchParams?.[key];
  if (Array.isArray(value)) {
    return value[0];
  }
  return value;
}

function buildFilters(
  searchParams: Record<string, string | string[] | undefined> | undefined,
): AlertRuleFilters {
  const enabledParam = readSearchParam(searchParams, "enabled");
  return {
    ruleType: readSearchParam(searchParams, "rule_type"),
    severity: readSearchParam(searchParams, "severity"),
    enabled: enabledParam === undefined || enabledParam === "" ? undefined : enabledParam === "true",
    limit: 50,
  };
}

export default async function AlertRulesPage({ searchParams }: AlertRulesPageProps) {
  const resolvedSearchParams = searchParams ? await searchParams : undefined;
  const filters = buildFilters(resolvedSearchParams);
  const result = await getAlertRules(filters);
  const rules = result.data ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Alert Rules"
        description="Predefined alert rules backed by health snapshots, incidents, and safe target scopes."
        actions={
          <>
            <Link href="/alert-rules/new" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
              Create alert rule
            </Link>
            <Link href="/health" className="inline-flex text-sm font-medium text-emerald-300 hover:text-emerald-200">
              Back to health
            </Link>
          </>
        }
      />
      <Card title="Filters" description="Filter by predefined rule type, severity, and enabled state.">
        <form method="GET" className="space-y-4">
          <div className="grid gap-4 md:grid-cols-3">
            <label className="space-y-2 text-sm text-slate-300">
              <span className="block text-xs uppercase tracking-wide text-slate-500">Rule type</span>
              <select
                name="rule_type"
                defaultValue={filters.ruleType ?? ""}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
              >
                <option value="">Any rule type</option>
                {CURATED_ALERT_RULE_TYPES.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-2 text-sm text-slate-300">
              <span className="block text-xs uppercase tracking-wide text-slate-500">Severity</span>
              <select
                name="severity"
                defaultValue={filters.severity ?? ""}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
              >
                <option value="">Any severity</option>
                <option value="warning">warning</option>
                <option value="error">error</option>
                <option value="critical">critical</option>
              </select>
            </label>
            <label className="space-y-2 text-sm text-slate-300">
              <span className="block text-xs uppercase tracking-wide text-slate-500">Enabled</span>
              <select
                name="enabled"
                defaultValue={filters.enabled === undefined ? "" : String(filters.enabled)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
              >
                <option value="">Any state</option>
                <option value="true">enabled</option>
                <option value="false">disabled</option>
              </select>
            </label>
          </div>
          <div className="flex flex-wrap gap-3">
            <button
              type="submit"
              className="inline-flex items-center justify-center rounded-xl border border-sky-400/40 bg-sky-400/15 px-4 py-2 text-sm font-medium text-sky-100 transition hover:border-sky-300/60 hover:bg-sky-400/20 focus:outline-none focus:ring-2 focus:ring-sky-400/70"
            >
              Apply filters
            </button>
            <Link
              href="/alert-rules"
              className="inline-flex items-center justify-center rounded-xl border border-slate-700 bg-slate-900 px-4 py-2 text-sm font-medium text-slate-100 transition hover:border-slate-600 hover:bg-slate-800"
            >
              Reset
            </Link>
          </div>
        </form>
      </Card>
      {result.error ? (
        <ErrorState title="Alert rules could not be loaded." message={result.error} />
      ) : rules.length === 0 ? (
        <EmptyState title="No alert rules found." description="Create the first safe alert rule to begin incident evaluation." />
      ) : (
        <Card title="Alert Rules" description="Safe rule definitions that feed Stage 16 health evaluation and incidents.">
          <DataTable aria-label="Alert rules">
            <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Name</th>
                <th className="px-4 py-3 font-medium">Rule type</th>
                <th className="px-4 py-3 font-medium">Severity</th>
                <th className="px-4 py-3 font-medium">Target</th>
                <th className="px-4 py-3 font-medium">Enabled</th>
                <th className="px-4 py-3 font-medium">Cooldown</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {rules.map((rule) => {
                const targetHref = rule.target_id ? buildHealthTargetHref(rule.target_type, rule.target_id) : null;
                return (
                  <tr key={rule.id} className="hover:bg-slate-900/70">
                    <td className="px-4 py-4">
                      <Link href={`/alert-rules/${rule.id}`} className="font-medium text-white hover:text-sky-300">
                        {rule.name}
                      </Link>
                    </td>
                    <td className="px-4 py-4 text-slate-300">{formatAlertRuleType(rule.rule_type)}</td>
                    <td className="px-4 py-4">
                      <StatusBadge status={rule.severity} />
                    </td>
                    <td className="px-4 py-4">
                      {rule.target_id ? (
                        targetHref ? (
                          <Link href={targetHref} className="text-sky-300 hover:text-sky-200">
                            {formatHealthTargetType(rule.target_type)}
                          </Link>
                        ) : (
                          <span className="text-slate-300">{formatHealthTargetType(rule.target_type)}</span>
                        )
                      ) : (
                        <span className="text-slate-400">All {formatHealthTargetType(rule.target_type).toLowerCase()} targets</span>
                      )}
                    </td>
                    <td className="px-4 py-4">
                      <StatusBadge status={rule.enabled ? "active" : "disabled"} />
                    </td>
                    <td className="px-4 py-4 text-slate-400">{`${rule.cooldown_seconds}s`}</td>
                  </tr>
                );
              })}
            </tbody>
          </DataTable>
        </Card>
      )}
    </div>
  );
}
