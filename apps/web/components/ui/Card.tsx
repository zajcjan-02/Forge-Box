import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

type CardProps = {
  title?: string;
  description?: string;
  className?: string;
  children: ReactNode;
};

export function Card({ title, description, className, children }: CardProps) {
  return (
    <section
      className={cn(
        "rounded-2xl border border-slate-800 bg-slate-900/70 p-5 shadow-panel backdrop-blur",
        className,
      )}
    >
      {title || description ? (
        <div className="mb-4 space-y-1">
          {title ? <h2 className="text-lg font-semibold text-white">{title}</h2> : null}
          {description ? <p className="text-sm leading-6 text-slate-400">{description}</p> : null}
        </div>
      ) : null}
      {children}
    </section>
  );
}
