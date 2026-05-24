import Link from "next/link";

import { PageHeader } from "../../components/layout/PageHeader";
import { Badge } from "../../components/ui/Badge";
import { Card } from "../../components/ui/Card";
import { EmptyState } from "../../components/ui/EmptyState";
import { getAppTemplates } from "../../lib/api";

export default async function AppTemplatesPage() {
  const templates = await getAppTemplates();

  return (
    <div className="space-y-6">
      <PageHeader
        title="App Templates"
        description="Curated built-in templates that ForgeBox can deploy through the existing job, agent, runtime, and deployment flow without accepting arbitrary Compose YAML."
      />
      {templates.length === 0 ? (
        <EmptyState
          title="No app templates available."
          description="Built-in template metadata will appear here when the backend registry is populated."
        />
      ) : (
        <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {templates.map((template) => (
            <Card key={template.id} className="h-full">
              <div className="flex h-full flex-col justify-between gap-4">
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-xl font-semibold text-white">{template.name}</h2>
                    <Badge variant={template.is_deployable ? "success" : "neutral"}>
                      {template.is_deployable ? "Deployable" : "Read only"}
                    </Badge>
                  </div>
                  <p className="text-sm leading-6 text-slate-400">{template.description}</p>
                  <dl className="grid gap-2 text-sm text-slate-300">
                    <div className="flex items-center justify-between gap-4">
                      <dt className="text-slate-500">Runtime</dt>
                      <dd className="font-mono text-xs">{template.runtime}</dd>
                    </div>
                    <div className="flex items-center justify-between gap-4">
                      <dt className="text-slate-500">Category</dt>
                      <dd>{template.category}</dd>
                    </div>
                    <div className="flex items-center justify-between gap-4">
                      <dt className="text-slate-500">Version</dt>
                      <dd>{template.version}</dd>
                    </div>
                  </dl>
                </div>
                <Link href={`/app-templates/${template.id}`} className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
                  View template
                </Link>
              </div>
            </Card>
          ))}
        </section>
      )}
    </div>
  );
}
