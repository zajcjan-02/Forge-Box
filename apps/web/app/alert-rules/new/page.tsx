import Link from "next/link";

import { AlertRuleCreateForm } from "../../../components/alert-rules/AlertRuleCreateForm";
import { PageHeader } from "../../../components/layout/PageHeader";
import { Card } from "../../../components/ui/Card";
import { getAgents, getBackupRuns, getDeployments, getRestoreRuns } from "../../../lib/api";

export default async function NewAlertRulePage() {
  const [agents, deployments, backupRuns, restoreRuns] = await Promise.all([
    getAgents(),
    getDeployments({ limit: 100 }),
    getBackupRuns({ limit: 50 }),
    getRestoreRuns({ limit: 50 }),
  ]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Create Alert Rule"
        description="Curated rule creation for safe Stage 16 health monitoring. Unsafe probe and expression surfaces are intentionally excluded."
        actions={
          <Link href="/alert-rules" className="inline-flex text-sm font-medium text-sky-300 hover:text-sky-200">
            Back to alert rules
          </Link>
        }
      />
      <Card title="New Rule" description="Choose a predefined safe rule type, one allowed target, and the minimal threshold fields required for that rule.">
        <AlertRuleCreateForm
          agents={agents}
          deployments={deployments}
          backupRuns={backupRuns}
          restoreRuns={restoreRuns}
        />
      </Card>
    </div>
  );
}
