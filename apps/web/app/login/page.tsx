import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { LoginForm } from "../../components/login-form";
import { AUTH_TOKEN_COOKIE_NAME } from "../../lib/auth-session";

type LoginPageProps = {
  searchParams?: Promise<{
    next?: string | string[];
    reason?: string | string[];
  }>;
};

function getSingleSearchParam(value: string | string[] | undefined): string | null {
  if (Array.isArray(value)) {
    return value[0] ?? null;
  }

  return value ?? null;
}

export default async function LoginPage({ searchParams }: LoginPageProps) {
  const cookieStore = await cookies();
  if (cookieStore.get(AUTH_TOKEN_COOKIE_NAME)?.value?.trim()) {
    redirect("/");
  }

  const resolvedSearchParams = searchParams ? await searchParams : undefined;
  const nextPath = getSingleSearchParam(resolvedSearchParams?.next);
  const reason = getSingleSearchParam(resolvedSearchParams?.reason);

  return <LoginForm nextPath={nextPath} reason={reason} />;
}
