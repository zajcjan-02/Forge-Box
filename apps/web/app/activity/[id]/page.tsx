import Link from "next/link";

import { PageHeader } from "../../../components/layout/PageHeader";
import { StatusBadge } from "../../../components/status/StatusBadge";
import { Card } from "../../../components/ui/Card";
import { ErrorState } from "../../../components/ui/ErrorState";
import { JsonBlock } from "../../../components/ui/JsonBlock";
import { getAuditEvent } from "../../../lib/api";
import { buildActivityHref, formatAuditActor, formatAuditResource } from "../../../lib/audit";
import { sanitizeTextForDisplay } from "../../../lib/safe-display";

type ActivityDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};

function renderOptionalValue(value: string | null): string {
  return value ? sanitizeTextForDisplay(value) : "not recorded";
}

export default async function ActivityDetailPage({ params }: ActivityDetailPageProps) {
  const { id } = await params;
  const response = await getAuditEvent(id);
  const event = response.data;

  if (!event) {
    return (
      <div className="space-y-4">
        <ErrorState
          title={response.status === 404 ? "Activity event not found." : "Activity event unavailable."}
          message={response.error ?? "The requested audit event could not be loaded."}
        />
        <Link href="/activity" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
          Back to activity
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={event.event_type}
        description="Detailed audit record with actor, resource, correlation, request, and redacted metadata context."
        actions={
          <div className="flex flex-wrap items-center gap-4">
            <Link href="/activity" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
              Back to activity
            </Link>
            {event.resource_id ? (
              <Link
                href={buildActivityHref({
                  resourceType: event.resource_type,
                  resourceId: event.resource_id,
                })}
                className="inline-flex text-sm font-medium text-emerald-300 hover:text-emerald-200"
              >
                Related resource activity
              </Link>
            ) : null}
          </div>
        }
      />
      <div className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
        <Card title="Overview" description="Core event metadata, timing, message, and correlation identifiers.">
          <dl className="grid gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <dt className="text-xs uppercase tracking-wide text-slate-500">Event ID</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{event.id}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Event Type</dt>
              <dd className="mt-1 font-mono text-xs text-sky-300">{event.event_type}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Created</dt>
              <dd className="mt-1 text-sm text-slate-300">{event.created_at}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Outcome</dt>
              <dd className="mt-2">
                <StatusBadge status={event.outcome} />
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Severity</dt>
              <dd className="mt-2">
                <StatusBadge status={event.severity} />
              </dd>
            </div>
            <div className="sm:col-span-2">
              <dt className="text-xs uppercase tracking-wide text-slate-500">Message</dt>
              <dd className="mt-1 text-sm leading-6 text-slate-200">{sanitizeTextForDisplay(event.message)}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Correlation ID</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{renderOptionalValue(event.correlation_id)}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Request ID</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{renderOptionalValue(event.request_id)}</dd>
            </div>
          </dl>
        </Card>
        <Card title="Actor and Resource" description="Exact audit actor and resource references as stored by the backend.">
          <dl className="grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Actor</dt>
              <dd className="mt-1 text-sm text-slate-200">{sanitizeTextForDisplay(formatAuditActor(event))}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Resource</dt>
              <dd className="mt-1 text-sm text-slate-200">{sanitizeTextForDisplay(formatAuditResource(event))}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Actor Type</dt>
              <dd className="mt-1 text-sm text-slate-300">{event.actor_type}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Actor ID</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{renderOptionalValue(event.actor_id)}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Actor Display</dt>
              <dd className="mt-1 text-sm text-slate-300">{renderOptionalValue(event.actor_display)}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Resource Type</dt>
              <dd className="mt-1 text-sm text-slate-300">{event.resource_type}</dd>
            </div>
            <div className="sm:col-span-2">
              <dt className="text-xs uppercase tracking-wide text-slate-500">Resource ID</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{renderOptionalValue(event.resource_id)}</dd>
            </div>
          </dl>
        </Card>
      </div>
      <div className="grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
        <Card title="Metadata" description="Redacted JSON metadata preserved for operator troubleshooting without exposing secrets.">
          <JsonBlock value={event.metadata} />
        </Card>
        <Card title="Request Context" description="Optional request and client hints captured at ingest time.">
          <dl className="grid gap-4">
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">IP Address</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{renderOptionalValue(event.ip_address)}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">User Agent</dt>
              <dd className="mt-1 text-sm leading-6 text-slate-300">{renderOptionalValue(event.user_agent)}</dd>
            </div>
          </dl>
        </Card>
      </div>
    </div>
  );
}
