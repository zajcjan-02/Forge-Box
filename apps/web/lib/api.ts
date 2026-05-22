export type SystemInfo = {
  name: string;
  stage: string;
  version: string;
};

const DEFAULT_API_BASE_URL = "http://localhost:8000";

export async function fetchSystemInfo(): Promise<SystemInfo | null> {
  const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? DEFAULT_API_BASE_URL;

  try {
    const response = await fetch(`${apiBaseUrl}/api/v1/system/info`, {
      cache: "no-store",
    });

    if (!response.ok) {
      return null;
    }

    return (await response.json()) as SystemInfo;
  } catch {
    return null;
  }
}

