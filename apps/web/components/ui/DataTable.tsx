import type { ReactNode } from "react";

type DataTableProps = {
  children: ReactNode;
  "aria-label"?: string;
};

export function DataTable(props: DataTableProps) {
  return (
    <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-900/60">
      <table
        aria-label={props["aria-label"]}
        className="min-w-full divide-y divide-slate-800 text-left text-sm text-slate-300"
      >
        {props.children}
      </table>
    </div>
  );
}
