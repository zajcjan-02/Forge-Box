import Link from "next/link";

import { PageHeader } from "../../components/layout/PageHeader";
import { StatusBadge } from "../../components/status/StatusBadge";
import { Card } from "../../components/ui/Card";
import { DataTable } from "../../components/ui/DataTable";
import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorState } from "../../components/ui/ErrorState";
import { getIncidents, type IncidentFilters } from "../../lib/api";
import {
  INCIDENT_SEVERITY_OPTIONS,
  INCIDENT_STATUS_OPTIONS,
  INCIDENT_TARGET_TYPE_OPTIONS,
  buildHealthTargetHref,
  formatHealthTargetType,
} from "../../lib/health";

type IncidentsPageProps = {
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
): IncidentFilters {
  return {
    status: readSearchParam(searchParams, "status"),
    severity: readSearchParam(searchParams, "severity"),
    targetType: readSearchParam(searchParams, "target_type"),
    limit: 50,
  };
}

function hasActiveFilters(filters: IncidentFilters): boolean {
  return Boolean(filters.status || filters.severity || filters.targetType);
}

export default async function IncidentsPage({ searchParams }: IncidentsPageProps) {
  const resolvedSearchParams = searchParams ? await searchParams : undefined;
  const filters = buildFilters(resolvedSearchParams);
  const result = await getIncidents(filters);
  const incidents = result.data ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Incidents"
        description="Operational incidents with status, severity, rule linkage, and target context."
        actions={
          <>
            <Link href="/health" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
              Back to health
            </Link>
            {hasActiveFilters(filters) ? (
              <Link href="/incidents" className="inline-flex text-sm font-medium text-emerald-300 hover:text-emerald-200">
                Clear filters
              </Link>
            ) : null}
          </>
        }
      />
      <Card title="Filters" description="Simple query-param filters for incident status, severity, and target type.">
        <form method="GET" className="space-y-4">
          <div className="grid gap-4 md:grid-cols-3">
            <label className="space-y-2 text-sm text-slate-300">
              <span className="block text-xs uppercase tracking-wide text-slate-500">Status</span>
              <select
                name="status"
                defaultValue={filters.status ?? ""}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
              >
                <option value="">Any status</option>
                {INCIDENT_STATUS_OPTIONS.map((value) => (
                  <option key={value} value={value}>
                    {value}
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
                {INCIDENT_SEVERITY_OPTIONS.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-2 text-sm text-slate-300">
              <span className="block text-xs uppercase tracking-wide text-slate-500">Target type</span>
              <select
                name="target_type"
                defaultValue={filters.targetType ?? ""}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none transition focus:border-sky-400/70"
              >
                <option value="">Any target</option>
                {INCIDENT_TARGET_TYPE_OPTIONS.map((value) => (
                  <option key={value} value={value}>
                    {formatHealthTargetType(value)}
                  </option>
                ))}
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
              href="/incidents"
              className="inline-flex items-center justify-center rounded-xl border border-slate-700 bg-slate-900 px-4 py-2 text-sm font-medium text-slate-100 transition hover:border-slate-600 hover:bg-slate-800"
            >
              Reset
            </Link>
          </div>
        </form>
      </Card>
      {result.error ? (
        <ErrorState title="Incidents could not be loaded." message={result.error} />
      ) : incidents.length === 0 ? (
        <EmptyState title="No incidents found." description="Adjust the filters or wait for health evaluation to open incidents." />
      ) : (
        <Card title="Incident Timeline" description="Newest incidents with target, rule, and lifecycle timestamps.">
          <DataTable aria-label="Incidents">
            <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Title</th>
                <th className="px-4 py-3 font-medium">Severity</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Target</th>
                <th className="px-4 py-3 font-medium">First seen</th>
                <th className="px-4 py-3 font-medium">Last seen</th>
                <th className="px-4 py-3 font-medium">Rule</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {incidents.map((incident) => {
                const targetHref = buildHealthTargetHref(incident.target_type, incident.target_id);
                return (
                  <tr key={incident.id} className="align-top hover:bg-slate-900/70">
                    <td className="px-4 py-4">
                      <div className="space-y-1">
                        <Link href={`/incidents/${incident.id}`} className="font-medium text-white hover:text-sky-300">
                          {incident.title}
                        </Link>
                        <p className="text-xs text-slate-500">{incident.id}</p>
                      </div>
                    </td>
                    <td className="px-4 py-4">
                      <StatusBadge status={incident.severity} />
                    </td>
                    <td className="px-4 py-4">
                      <StatusBadge status={incident.status} />
                    </td>
                    <td className="px-4 py-4">
                      {targetHref ? (
                        <Link href={targetHref} className="text-sky-300 hover:text-sky-200">
                          {formatHealthTargetType(incident.target_type)}
                        </Link>
                      ) : (
                        <span className="text-slate-300">{formatHealthTargetType(incident.target_type)}</span>
                      )}
                    </td>
                    <td className="px-4 py-4 text-slate-400">{incident.first_seen_at}</td>
                    <td className="px-4 py-4 text-slate-400">{incident.last_seen_at}</td>
                    <td className="px-4 py-4">
                      {incident.rule_id ? (
                        <Link href={`/alert-rules/${incident.rule_id}`} className="font-mono text-xs text-sky-300 hover:text-sky-200">
                          {incident.rule_id}
                        </Link>
                      ) : (
                        <span className="text-xs text-slate-500">not linked</span>
                      )}
                    </td>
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
