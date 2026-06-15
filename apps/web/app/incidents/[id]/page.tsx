import Link from "next/link";

import { LatestHealthCard } from "../../../components/health/LatestHealthCard";
import { IncidentActionButtons } from "../../../components/incidents/IncidentActionButtons";
import { PageHeader } from "../../../components/layout/PageHeader";
import { StatusBadge } from "../../../components/status/StatusBadge";
import { Card } from "../../../components/ui/Card";
import { EmptyState } from "../../../components/ui/EmptyState";
import { ErrorState } from "../../../components/ui/ErrorState";
import { JsonBlock } from "../../../components/ui/JsonBlock";
import { getIncident, getIncidentEvents, getLatestTargetHealth } from "../../../lib/api";
import {
  buildHealthTargetHref,
  formatHealthTargetType,
} from "../../../lib/health";

type IncidentDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};

export default async function IncidentDetailPage({ params }: IncidentDetailPageProps) {
  const { id } = await params;
  const incidentResult = await getIncident(id);
  const incident = incidentResult.data;

  if (!incident) {
    return (
      <div className="space-y-4">
        <ErrorState title="Incident not found." message={incidentResult.error ?? "The requested incident could not be loaded."} />
        <Link href="/incidents" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
          Back to incidents
        </Link>
      </div>
    );
  }

  const [eventsResult, latestHealthResult] = await Promise.all([
    getIncidentEvents(id),
    getLatestTargetHealth(incident.target_type, incident.target_id),
  ]);
  const targetHref = buildHealthTargetHref(incident.target_type, incident.target_id);
  const events = eventsResult.data ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title={incident.title}
        description="Incident lifecycle, target health context, redacted metadata, and event timeline."
        actions={
          <div className="flex flex-wrap items-center gap-4">
            <Link href="/incidents" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
              Back to incidents
            </Link>
            {incident.rule_id ? (
              <Link href={`/alert-rules/${incident.rule_id}`} className="inline-flex text-sm font-medium text-emerald-300 hover:text-emerald-200">
                Open alert rule
              </Link>
            ) : null}
          </div>
        }
      />
      <div className="grid gap-6 xl:grid-cols-[1.05fr_0.95fr]">
        <Card title="Overview" description="Current incident status, rule linkage, target, and lifecycle timestamps.">
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <StatusBadge status={incident.severity} />
              <StatusBadge status={incident.status} />
            </div>
            <dl className="grid gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <dt className="text-xs uppercase tracking-wide text-slate-500">Summary</dt>
                <dd className="mt-1 text-sm text-slate-200">{incident.summary ?? "No summary recorded."}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Target type</dt>
                <dd className="mt-1 text-sm text-slate-200">{formatHealthTargetType(incident.target_type)}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Target</dt>
                <dd className="mt-1 text-sm text-slate-200">
                  {targetHref ? (
                    <Link href={targetHref} className="text-sky-300 hover:text-sky-200">
                      {incident.target_id}
                    </Link>
                  ) : (
                    incident.target_id
                  )}
                </dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Rule</dt>
                <dd className="mt-1 text-sm text-slate-200">
                  {incident.rule_id ? (
                    <Link href={`/alert-rules/${incident.rule_id}`} className="text-sky-300 hover:text-sky-200">
                      {incident.rule_id}
                    </Link>
                  ) : (
                    "not linked"
                  )}
                </dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">First seen</dt>
                <dd className="mt-1 text-sm text-slate-200">{incident.first_seen_at}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Last seen</dt>
                <dd className="mt-1 text-sm text-slate-200">{incident.last_seen_at}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Acknowledged</dt>
                <dd className="mt-1 text-sm text-slate-200">{incident.acknowledged_at ?? "not acknowledged"}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Resolved</dt>
                <dd className="mt-1 text-sm text-slate-200">{incident.resolved_at ?? "not resolved"}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-500">Closed</dt>
                <dd className="mt-1 text-sm text-slate-200">{incident.closed_at ?? "not closed"}</dd>
              </div>
            </dl>
          </div>
        </Card>
        <Card title="Actions" description="Only lifecycle actions valid for the current incident status are shown.">
          <IncidentActionButtons incidentId={incident.id} status={incident.status} />
        </Card>
      </div>
      <LatestHealthCard
        title="Latest Target Health"
        description="Most recent health snapshot for the incident target."
        snapshot={latestHealthResult.data}
        error={latestHealthResult.error}
        emptyTitle="No target health snapshot yet."
        emptyDescription="This target has not reported any health snapshots yet."
      />
      <Card title="Metadata" description="Redacted incident metadata stored with the latest incident state.">
        <JsonBlock value={incident.metadata} />
      </Card>
      <Card title="Events" description="Incident event timeline with actor and metadata context.">
        {eventsResult.error ? (
          <ErrorState title="Incident events could not be loaded." message={eventsResult.error} />
        ) : events.length === 0 ? (
          <EmptyState title="No incident events recorded." description="Events will appear here as the incident lifecycle changes." />
        ) : (
          <div className="space-y-4">
            {events.map((event) => (
              <article key={event.id} className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
                <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge status={event.level} />
                      <p className="font-medium text-slate-100">{event.event_type}</p>
                    </div>
                    <p className="text-sm text-slate-300">{event.message}</p>
                    <p className="text-xs text-slate-500">
                      {event.actor_id ? `${event.actor_type} / ${event.actor_id}` : event.actor_type}
                    </p>
                  </div>
                  <p className="font-mono text-xs text-slate-500">{event.created_at}</p>
                </div>
                <div className="mt-3">
                  <JsonBlock value={event.metadata} />
                </div>
              </article>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
