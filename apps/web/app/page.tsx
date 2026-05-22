import Link from "next/link";

import { BackendStatus } from "../components/backend-status";
import { fetchSystemInfo } from "../lib/api";

export default async function HomePage() {
  const systemInfo = await fetchSystemInfo();

  return (
    <main>
      <section>
        <h1>ForgeBox</h1>
        <p>Stage 3 Agent Metrics Heartbeat</p>
        <p>ForgeBox can now accept a minimal remote agent and receive CPU, memory, disk, and uptime metrics from it.</p>
        <p>
          <Link href="/nodes">View nodes</Link>
        </p>
        <p>
          <Link href="/agents">View agents</Link>
        </p>
        <BackendStatus systemInfo={systemInfo} />
      </section>
    </main>
  );
}
