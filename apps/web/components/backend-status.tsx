import type { SystemInfo } from "../lib/api";

type BackendStatusProps = {
  systemInfo: SystemInfo | null;
};

export function BackendStatus({ systemInfo }: BackendStatusProps) {
  if (!systemInfo) {
    return <p>Backend: unavailable</p>;
  }

  return (
    <div>
      <p>Backend: connected</p>
      <p>{systemInfo.name}</p>
      <p>{systemInfo.stage}</p>
      <p>{systemInfo.version}</p>
    </div>
  );
}

