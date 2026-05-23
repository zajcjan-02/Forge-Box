import { formatJsonForDisplay } from "../../lib/safe-display";

type JsonBlockProps = {
  value: unknown;
};

export function JsonBlock({ value }: JsonBlockProps) {
  return (
    <pre className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-950/80 p-4 text-xs leading-6 text-slate-300">
      <code>{formatJsonForDisplay(value)}</code>
    </pre>
  );
}
