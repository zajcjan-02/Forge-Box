"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { ReactNode } from "react";

import { getCurrentUser, logout } from "../../lib/auth-client";
import { getAccessToken, getStoredCurrentUser } from "../../lib/auth-session";
import type { AuthUser } from "../../lib/auth-types";
import { FORGEBOX_DASHBOARD_DESCRIPTION, FORGEBOX_STAGE_LABEL } from "../../lib/forgebox-meta";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";

const NAV_ITEMS = [
  { href: "/", label: "Dashboard" },
  { href: "/health", label: "Health" },
  { href: "/incidents", label: "Incidents" },
  { href: "/alert-rules", label: "Alert Rules" },
  { href: "/app-templates", label: "App Templates" },
  { href: "/secrets", label: "Secrets" },
  { href: "/nodes", label: "Nodes" },
  { href: "/agents", label: "Agents" },
  { href: "/jobs", label: "Jobs" },
  { href: "/deployments", label: "Deployments" },
  { href: "/activity", label: "Activity" },
  { href: "/backup-policies", label: "Backups" },
  { href: "/restore-runs", label: "Restores" },
  { href: "/gateway/routes", label: "Gateway" },
];

type AppShellProps = {
  children: ReactNode;
};

export function AppShell({ children }: AppShellProps) {
  const pathname = usePathname();
  const router = useRouter();
  const isLoginPage = pathname === "/login";
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(() => getStoredCurrentUser());
  const [checkingSession, setCheckingSession] = useState(() => !isLoginPage && Boolean(getAccessToken()));
  const [logoutPending, setLogoutPending] = useState(false);

  useEffect(() => {
    if (isLoginPage) {
      setCheckingSession(false);
      return;
    }

    const accessToken = getAccessToken();
    if (!accessToken) {
      setCurrentUser(null);
      setCheckingSession(false);
      return;
    }

    setCurrentUser(getStoredCurrentUser());
    setCheckingSession(true);

    let active = true;

    void getCurrentUser().then((user) => {
      if (!active) {
        return;
      }

      setCurrentUser(user);
      setCheckingSession(false);
    });

    return () => {
      active = false;
    };
  }, [isLoginPage, pathname]);

  async function handleLogout() {
    setLogoutPending(true);
    await logout();
    setCurrentUser(null);
    router.replace("/login");
    router.refresh();
    setLogoutPending(false);
  }

  if (isLoginPage) {
    return <>{children}</>;
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <div className="mx-auto flex min-h-screen max-w-7xl flex-col lg:flex-row">
        <aside className="border-b border-slate-800 bg-slate-950/95 px-4 py-5 backdrop-blur lg:sticky lg:top-0 lg:min-h-screen lg:w-72 lg:border-b-0 lg:border-r lg:px-6">
          <div className="flex items-center justify-between gap-4 lg:flex-col lg:items-start">
            <div className="space-y-2">
              <Link href="/" className="inline-flex items-center gap-2 text-lg font-semibold tracking-tight text-white">
                <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl border border-sky-400/30 bg-sky-400/10 text-sm text-sky-300">
                  FB
                </span>
                ForgeBox
              </Link>
              <p className="max-w-xs text-sm text-slate-400">
                {FORGEBOX_DASHBOARD_DESCRIPTION}
              </p>
            </div>
            <div className="flex gap-2 lg:flex-col lg:items-start">
              <Badge variant="accent">{FORGEBOX_STAGE_LABEL}</Badge>
              <Badge variant="success">Auth Required</Badge>
            </div>
          </div>
          <nav aria-label="Primary" className="mt-6 flex flex-wrap gap-2 lg:mt-10 lg:flex-col">
            {NAV_ITEMS.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className="rounded-xl border border-slate-800 bg-slate-900/70 px-4 py-2 text-sm font-medium text-slate-200 transition hover:border-slate-700 hover:bg-slate-900 hover:text-white focus:outline-none focus:ring-2 focus:ring-sky-400/70"
              >
                {item.label}
              </Link>
            ))}
          </nav>
        </aside>
        <div className="flex-1">
          <header className="border-b border-slate-800 bg-slate-950/70 px-4 py-4 backdrop-blur sm:px-6 lg:px-8">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <p className="text-xs font-medium uppercase tracking-[0.2em] text-slate-500">
                  Infrastructure View
                </p>
                <p className="text-sm text-slate-400">
                  Local control plane for templates, secrets, deployments, backups, gateway routes, nodes, agents, and jobs.
                </p>
              </div>
              <div className="flex flex-col items-start gap-2 sm:items-end">
                <div className="flex flex-wrap gap-2">
                  <Badge variant="success">API-linked</Badge>
                  <Badge variant="neutral">Tailwind UI</Badge>
                  {currentUser ? <Badge variant="accent">{currentUser.role}</Badge> : null}
                  {!currentUser && checkingSession ? <Badge variant="warning">Checking Session</Badge> : null}
                </div>
                <div className="flex flex-col items-start gap-2 text-sm text-slate-300 sm:items-end">
                  {currentUser ? (
                    <>
                      <p className="font-medium text-white">{currentUser.name}</p>
                      <p>{currentUser.email}</p>
                    </>
                  ) : (
                    <p className="text-slate-400">Session required</p>
                  )}
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => void handleLogout()}
                    disabled={logoutPending}
                  >
                    {logoutPending ? "Signing out..." : "Log out"}
                  </Button>
                </div>
              </div>
            </div>
          </header>
          <main className="px-4 py-6 sm:px-6 lg:px-8 lg:py-8">{children}</main>
        </div>
      </div>
    </div>
  );
}
