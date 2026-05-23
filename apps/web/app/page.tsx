import Link from "next/link";

import { BackendStatus } from "../components/backend-status";
import { fetchSystemInfo } from "../lib/api";

export default async function HomePage() {
  const systemInfo = await fetchSystemInfo();

  return (
    <main>
      <section>
        <h1>ForgeBox</h1>
        <p>Stage 4 Job System Foundation</p>
        <p>ForgeBox can now accept a minimal remote agent, receive metrics from it, and dispatch a safe allowlisted diagnostic job lifecycle.</p>
        <p>
          <Link href="/nodes">View nodes</Link>
        </p>
        <p>
          <Link href="/agents">View agents</Link>
        </p>
        <p>
          <Link href="/jobs">View jobs</Link>
        </p>
        <p>
          <Link href="/deployments">View deployments</Link>
        </p>
        <BackendStatus systemInfo={systemInfo} />
      </section>
    </main>
  );
}
