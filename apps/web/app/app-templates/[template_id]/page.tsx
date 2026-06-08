import Link from "next/link";

import { DeployTemplateForm } from "../../../components/deploy-template-form";
import { PageHeader } from "../../../components/layout/PageHeader";
import { Badge } from "../../../components/ui/Badge";
import { Card } from "../../../components/ui/Card";
import { DataTable } from "../../../components/ui/DataTable";
import { ErrorState } from "../../../components/ui/ErrorState";
import { getAgents, getAppTemplate, getSecrets } from "../../../lib/api";

type AppTemplateDetailPageProps = {
  params: Promise<{
    template_id: string;
  }>;
};

export default async function AppTemplateDetailPage({ params }: AppTemplateDetailPageProps) {
  const { template_id } = await params;
  const template = await getAppTemplate(template_id);

  if (!template) {
    return (
      <div className="space-y-4">
        <ErrorState title="App template not found." message="The requested built-in template could not be loaded." />
        <Link href="/app-templates" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
          Back to app templates
        </Link>
      </div>
    );
  }

  const [agents, availableSecrets] = await Promise.all([
    getAgents(),
    template.secrets.length > 0 ? getSecrets(100) : Promise.resolve([]),
  ]);

  return (
    <div className="space-y-6">
      <PageHeader
        title={template.name}
        description={template.description}
        actions={
          <Link href="/app-templates" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
            Back to app templates
          </Link>
        }
      />
      <div className="grid gap-6 xl:grid-cols-[1fr_0.95fr]">
        <Card title="Overview" description="Public template metadata returned by the API registry.">
          <dl className="grid gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Template ID</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{template.id}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Version</dt>
              <dd className="mt-1 text-sm text-slate-200">{template.version}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Runtime</dt>
              <dd className="mt-1 font-mono text-xs text-slate-300">{template.runtime}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Category</dt>
              <dd className="mt-1 text-sm text-slate-200">{template.category}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Built in</dt>
              <dd className="mt-2">
                <Badge variant={template.is_builtin ? "success" : "neutral"}>
                  {template.is_builtin ? "Built in" : "External"}
                </Badge>
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-slate-500">Deployable</dt>
              <dd className="mt-2">
                <Badge variant={template.is_deployable ? "success" : "neutral"}>
                  {template.is_deployable ? "Deployable" : "Disabled"}
                </Badge>
              </dd>
            </div>
          </dl>
        </Card>
        <Card
          title="Deploy"
          description="Pick an existing agent, enter safe template parameters, and bind stored secrets when required. Raw secret values and arbitrary Compose overrides are not accepted."
        >
          <DeployTemplateForm
            templateId={template.id}
            agents={agents}
            parameters={template.parameters}
            secrets={template.secrets}
            availableSecrets={availableSecrets}
          />
        </Card>
      </div>
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Requirements" description="Static runtime requirements declared by the built-in template.">
          <dl className="grid gap-3 text-sm text-slate-300">
            <div className="flex items-center justify-between gap-4">
              <dt className="text-slate-500">Docker</dt>
              <dd>{String(template.requires.docker)}</dd>
            </div>
            <div className="flex items-center justify-between gap-4">
              <dt className="text-slate-500">Compose</dt>
              <dd>{String(template.requires.compose)}</dd>
            </div>
            <div className="flex items-center justify-between gap-4">
              <dt className="text-slate-500">Minimum memory</dt>
              <dd>{`${template.requires.minimum_memory_mb} MB`}</dd>
            </div>
          </dl>
        </Card>
        <Card title="Default Ports" description="Allowlisted default port mappings published by the template.">
          <DataTable aria-label="Template ports">
            <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Name</th>
                <th className="px-4 py-3 font-medium">Container</th>
                <th className="px-4 py-3 font-medium">Host</th>
                <th className="px-4 py-3 font-medium">Protocol</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {template.default_ports.map((port) => (
                <tr key={`${port.name}-${port.host_port}`} className="hover:bg-slate-800/40">
                  <td className="px-4 py-3 text-slate-200">{port.name}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">{port.container_port}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">{port.host_port}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">{port.protocol}</td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </Card>
      </div>
    </div>
  );
}
