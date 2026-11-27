import Link from "next/link";

import type { IncidentRecord } from "../../lib/api-types";
import { buildHealthTargetHref, formatHealthTargetType } from "../../lib/health";
import { StatusBadge } from "../status/StatusBadge";
import { Card } from "../ui/Card";
import { EmptyState } from "../ui/EmptyState";
import { ErrorState } from "../ui/ErrorState";

type IncidentSummaryCardProps = {
  title: string;
  description: string;
  incidents: IncidentRecord[];
  error: string | null;
  emptyTitle: string;
  emptyDescription: string;
};

export function IncidentSummaryCard({
  title,
  description,
  incidents,
  error,
  emptyTitle,
  emptyDescription,
}: IncidentSummaryCardProps) {
  return (
    <Card title={title} description={description}>
      {error ? (
        <ErrorState title="Incidents could not be loaded." message={error} />
      ) : incidents.length === 0 ? (
        <EmptyState title={emptyTitle} description={emptyDescription} />
      ) : (
        <div className="space-y-4">
          {incidents.map((incident) => {
            const targetHref = buildHealthTargetHref(incident.target_type, incident.target_id);
            return (
              <article key={incident.id} className="rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="space-y-2">
                    <Link href={`/incidents/${incident.id}`} className="font-medium text-white hover:text-sky-300">
                      {incident.title}
                    </Link>
                    <p className="text-sm text-slate-400">{incident.summary ?? "No summary recorded."}</p>
                    <p className="text-xs text-slate-500">
                      {targetHref ? (
                        <>
                          Target:{" "}
                          <Link href={targetHref} className="text-sky-300 hover:text-sky-200">
                            {formatHealthTargetType(incident.target_type)}
                          </Link>
                        </>
                      ) : (
                        `Target: ${formatHealthTargetType(incident.target_type)}`
                      )}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <StatusBadge status={incident.severity} />
                    <StatusBadge status={incident.status} />
                  </div>
                </div>
                <p className="mt-3 text-xs text-slate-500">{`Last seen: ${incident.last_seen_at}`}</p>
              </article>
            );
          })}
        </div>
      )}
    </Card>
  );
}
