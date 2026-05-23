import Link from "next/link";

import { getJob, getJobLogs } from "../../../lib/api";

type JobDetailPageProps = {
  params: Promise<{
    id: string;
  }>;
};


function formatJson(value: unknown): string {
  return JSON.stringify(value, null, 2);
}


export default async function JobDetailPage({ params }: JobDetailPageProps) {
  const { id } = await params;
  const job = await getJob(id);

  if (!job) {
    return (
      <main>
        <section>
          <h1>Job not found.</h1>
          <p>
            <Link href="/jobs">Back to jobs</Link>
          </p>
        </section>
      </main>
    );
  }

  const logs = await getJobLogs(id);

  return (
    <main>
      <section>
        <p>
          <Link href="/jobs">Back to jobs</Link>
        </p>
        <h1>{`Job ${job.id}`}</h1>
        <p>Type: {job.type}</p>
        <p>Status: {job.status}</p>
        <p>
          Agent: <Link href={`/agents/${job.agent_id}`}>{job.agent_name ?? job.agent_id}</Link>
        </p>
        <p>
          Node: <Link href={`/nodes/${job.node_id}`}>{job.node_name ?? job.node_id}</Link>
        </p>
        <p>Created at: {job.created_at}</p>
        <p>Started at: {job.started_at ?? "not started"}</p>
        <p>Completed at: {job.completed_at ?? "not completed"}</p>
        <p>Error: {job.error_message ?? "none"}</p>
        <h2>Payload</h2>
        <pre>{formatJson(job.payload)}</pre>
        <h2>Result</h2>
        <pre>{job.result ? formatJson(job.result) : "null"}</pre>
        <h2>Logs</h2>
        {logs.length === 0 ? (
          <p>No logs recorded.</p>
        ) : (
          logs.map((log) => (
            <article key={log.id}>
              <p>{log.created_at}</p>
              <p>{log.level}</p>
              <p>{log.message}</p>
            </article>
          ))
        )}
      </section>
    </main>
  );
}
