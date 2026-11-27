import type { SystemInfo } from "../lib/api";
import { Badge } from "./ui/Badge";
import { Card } from "./ui/Card";

type BackendStatusProps = {
  systemInfo: SystemInfo | null;
};

export function BackendStatus({ systemInfo }: BackendStatusProps) {
  if (!systemInfo) {
    return (
      <Card title="Backend Status" description="Current control-plane connectivity from the web UI.">
        <div className="flex items-center gap-3">
          <Badge variant="danger">Unavailable</Badge>
          <p className="text-sm text-slate-300">Backend: unavailable</p>
        </div>
      </Card>
    );
  }

  return (
    <Card title="Backend Status" description="Current control-plane connectivity from the web UI.">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <Badge variant="success">Connected</Badge>
          <p className="text-sm text-slate-200">Backend: connected</p>
        </div>
        <div className="grid gap-2 text-sm text-slate-300 sm:text-right">
          <p>{systemInfo.name}</p>
          <p>{systemInfo.stage}</p>
          <p>{systemInfo.version}</p>
        </div>
      </div>
    </Card>
  );
}
