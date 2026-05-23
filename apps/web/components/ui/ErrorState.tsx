import type { ReactNode } from "react";

type ErrorStateProps = {
  title: string;
  message?: ReactNode;
};

export function ErrorState({ title, message }: ErrorStateProps) {
  return (
    <div className="rounded-2xl border border-rose-500/20 bg-rose-500/10 px-6 py-5">
      <h2 className="text-lg font-semibold text-rose-100">{title}</h2>
      {message ? <p className="mt-2 text-sm leading-6 text-rose-200/80">{message}</p> : null}
    </div>
  );
}
