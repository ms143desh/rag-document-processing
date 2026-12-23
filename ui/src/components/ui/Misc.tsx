import { Check, Copy, FileCode2, FileText, FileType2 } from "lucide-react";
import { useState } from "react";
import { cn, fileKind } from "../../lib/utils";

export function CopyButton({ text, className, label }: { text: string; className?: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      onClick={async () => {
        await navigator.clipboard.writeText(text);
        setCopied(true);
        setTimeout(() => setCopied(false), 1500);
      }}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-medium text-slate-500 transition hover:bg-slate-100 hover:text-slate-800 dark:hover:bg-slate-800 dark:hover:text-white",
        className,
      )}
      title="Copy"
    >
      {copied ? <Check className="h-3.5 w-3.5 text-emerald-500" /> : <Copy className="h-3.5 w-3.5" />}
      {label && (copied ? "Copied" : label)}
    </button>
  );
}

export function FileIcon({ filename, className }: { filename: string; className?: string }) {
  const kind = fileKind(filename);
  const styles = {
    pdf: "bg-rose-50 text-rose-600 dark:bg-rose-500/10 dark:text-rose-300",
    md: "bg-sky-50 text-sky-600 dark:bg-sky-500/10 dark:text-sky-300",
    txt: "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300",
  }[kind];
  const Icon = kind === "pdf" ? FileType2 : kind === "md" ? FileCode2 : FileText;
  return (
    <div className={cn("flex h-10 w-10 shrink-0 items-center justify-center rounded-xl", styles, className)}>
      <Icon className="h-5 w-5" />
    </div>
  );
}

export function ScoreBar({ label, value, max = 1, tone = "indigo" }: { label: string; value: number | null; max?: number; tone?: "indigo" | "emerald" | "amber" | "violet" }) {
  const pct = value === null ? 0 : Math.max(2, Math.min(100, (value / max) * 100));
  const color = { indigo: "bg-indigo-500", emerald: "bg-emerald-500", amber: "bg-amber-500", violet: "bg-violet-500" }[tone];
  return (
    <div className="min-w-0">
      <div className="mb-1 flex items-center justify-between text-[0.7rem] text-slate-500 dark:text-slate-400">
        <span>{label}</span>
        <span className="font-mono">{value === null ? "—" : value.toFixed(3)}</span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
        <div className={cn("h-full rounded-full transition-all duration-500", value === null ? "bg-transparent" : color)} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function Kbd({ children }: { children: React.ReactNode }) {
  return (
    <kbd className="rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono text-[0.65rem] text-slate-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-400">
      {children}
    </kbd>
  );
}
