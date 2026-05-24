import Link from "next/link";

import { BackendStatus } from "../components/backend-status";
import { PageHeader } from "../components/layout/PageHeader";
import { Card } from "../components/ui/Card";
import { fetchSystemInfo } from "../lib/api";

export default async function HomePage() {
  const systemInfo = await fetchSystemInfo();

  return (
    <div className="space-y-6">
      <PageHeader
        title="ForgeBox"
        description="Stage 7 adds a curated built-in app template catalog while preserving the existing operator dashboard for nodes, agents, jobs, and deployments."
      />
      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-5">
        {[
          {
            href: "/app-templates",
            title: "App Templates",
            description: "Browse curated built-in templates that agents can render locally through the allowlisted runtime.",
          },
          {
            href: "/nodes",
            title: "Nodes",
            description: "Inspect local control-plane and worker node presence, runtime, and metrics.",
          },
          {
            href: "/agents",
            title: "Agents",
            description: "Review registered agents, versions, heartbeats, and runtime actions.",
          },
          {
            href: "/jobs",
            title: "Jobs",
            description: "Track allowlisted job execution, timestamps, outcomes, and linked records.",
          },
          {
            href: "/deployments",
            title: "Deployments",
            description: "Follow smoke and template deployment lifecycles, runtime metadata, jobs, and events.",
          },
        ].map((item) => (
          <Card key={item.href} className="h-full">
            <div className="space-y-4">
              <div className="space-y-2">
                <h2 className="text-xl font-semibold text-white">{item.title}</h2>
                <p className="text-sm leading-6 text-slate-400">{item.description}</p>
              </div>
              <Link
                href={item.href}
                className="inline-flex text-sm font-medium text-sky-300 transition hover:text-sky-200"
              >
                {`View ${item.title.toLowerCase()}`}
              </Link>
            </div>
          </Card>
        ))}
      </section>
      <BackendStatus systemInfo={systemInfo} />
    </div>
  );
}
