import Link from "next/link";

import { getJobs } from "../../lib/api";

export default async function JobsPage() {
  const jobs = await getJobs();

  return (
    <main>
      <section>
        <h1>Jobs</h1>
        {jobs.length === 0 ? (
          <p>No jobs found.</p>
        ) : (
          jobs.map((job) => (
            <article key={job.id}>
              <h2>
                <Link href={`/jobs/${job.id}`}>{job.type}</Link>
              </h2>
              <p>Status: {job.status}</p>
              <p>Agent: {job.agent_name ?? job.agent_id}</p>
              <p>Node: {job.node_name ?? job.node_id}</p>
              {job.deployment_id ? (
                <p>
                  Deployment: <Link href={`/deployments/${job.deployment_id}`}>{job.deployment_id}</Link>
                </p>
              ) : null}
              <p>Created at: {job.created_at}</p>
              <p>Completed at: {job.completed_at ?? "not completed"}</p>
            </article>
          ))
        )}
      </section>
    </main>
  );
}
