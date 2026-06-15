import { StatusBadge } from "../status/StatusBadge";
import { Card } from "../ui/Card";
import { EmptyState } from "../ui/EmptyState";
import { ErrorState } from "../ui/ErrorState";
import { JsonBlock } from "../ui/JsonBlock";
import type { HealthSnapshotRecord } from "../../lib/api-types";

type LatestHealthCardProps = {
  title: string;
  description: string;
  snapshot: HealthSnapshotRecord | null;
  error: string | null;
  emptyTitle: string;
  emptyDescription: string;
};

export function LatestHealthCard({
  title,
  description,
  snapshot,
  error,
  emptyTitle,
  emptyDescription,
}: LatestHealthCardProps) {
  return (
    <Card title={title} description={description}>
      {error ? (
        <ErrorState title="Health state could not be loaded." message={error} />
      ) : !snapshot ? (
        <EmptyState title={emptyTitle} description={emptyDescription} />
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-sm text-slate-400">Status:</span>
            <StatusBadge status={snapshot.status} />
          </div>
          <dl className="grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Observed at</dt>
              <dd className="mt-1 text-sm text-slate-200">{snapshot.observed_at}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Source</dt>
              <dd className="mt-1 text-sm text-slate-200">{snapshot.source}</dd>
            </div>
            <div className="sm:col-span-2">
              <dt className="text-xs uppercase tracking-wide text-slate-500">Summary</dt>
              <dd className="mt-1 text-sm text-slate-200">{snapshot.summary ?? "No summary recorded."}</dd>
            </div>
          </dl>
          <div>
            <p className="mb-2 text-xs uppercase tracking-wide text-slate-500">Metadata</p>
            <JsonBlock value={snapshot.metadata} />
          </div>
        </div>
      )}
    </Card>
  );
}
