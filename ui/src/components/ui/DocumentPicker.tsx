import { Check, ChevronDown, Files, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useDocuments } from "../../lib/hooks";
import { cn } from "../../lib/utils";
import { FileIcon } from "./Misc";

/** Multi-select document scope. Empty selection = all documents. */
export function DocumentPicker({ value, onChange, className }: { value: string[]; onChange: (ids: string[]) => void; className?: string }) {
  const { data: docs = [] } = useDocuments();
  const [open, setOpen] = useState(false);
  const [filter, setFilter] = useState("");
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onClick = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, []);

  const shown = useMemo(() => docs.filter((d) => d.filename.toLowerCase().includes(filter.toLowerCase())), [docs, filter]);
  const toggle = (id: string) => onChange(value.includes(id) ? value.filter((v) => v !== id) : [...value, id]);
  const label =
    value.length === 0
      ? "All documents"
      : value.length === 1
        ? (docs.find((d) => d.document_id === value[0])?.filename ?? "1 document")
        : `${value.length} documents`;

  return (
    <div ref={ref} className={cn("relative", className)}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex h-9 w-full items-center gap-2 rounded-xl bg-white px-3 text-sm text-slate-700 shadow-sm ring-1 ring-slate-200 transition hover:ring-indigo-300 dark:bg-slate-900 dark:text-slate-200 dark:ring-slate-700"
      >
        <Files className="h-4 w-4 text-indigo-500" />
        <span className="max-w-[14rem] truncate">{label}</span>
        <ChevronDown className={cn("ml-auto h-4 w-4 text-slate-400 transition", open && "rotate-180")} />
      </button>
      {open && (
        <div className="absolute bottom-full z-30 mb-2 w-80 overflow-hidden rounded-2xl bg-white shadow-2xl ring-1 ring-slate-200 animate-slide-up dark:bg-slate-900 dark:ring-slate-700 sm:bottom-auto sm:top-full sm:mt-2 sm:mb-0">
          <div className="flex items-center gap-2 border-b border-slate-100 px-3 py-2 dark:border-slate-800">
            <Search className="h-4 w-4 text-slate-400" />
            <input autoFocus value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter documents…" className="w-full bg-transparent py-1 text-sm outline-none placeholder:text-slate-400" />
          </div>
          <div className="max-h-72 overflow-y-auto p-1.5">
            <button type="button" onClick={() => onChange([])} className={cn("flex w-full items-center gap-3 rounded-xl px-2.5 py-2 text-left text-sm hover:bg-slate-50 dark:hover:bg-slate-800", value.length === 0 && "text-indigo-600 dark:text-indigo-300")}>
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand text-white"><Files className="h-4 w-4" /></div>
              <span className="font-medium">All documents</span>
              {value.length === 0 && <Check className="ml-auto h-4 w-4" />}
            </button>
            {shown.map((d) => (
              <button key={d.document_id} type="button" onClick={() => toggle(d.document_id)} className="flex w-full items-center gap-3 rounded-xl px-2.5 py-2 text-left text-sm hover:bg-slate-50 dark:hover:bg-slate-800">
                <FileIcon filename={d.filename} className="h-8 w-8 [&_svg]:h-4 [&_svg]:w-4" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium text-slate-800 dark:text-slate-100">{d.filename}</span>
                  <span className="text-xs text-slate-400">{d.pages} pages · {d.chunks} chunks</span>
                </span>
                <span className={cn("flex h-5 w-5 items-center justify-center rounded-md ring-1", value.includes(d.document_id) ? "bg-indigo-600 text-white ring-indigo-600" : "ring-slate-300 dark:ring-slate-600")}>
                  {value.includes(d.document_id) && <Check className="h-3.5 w-3.5" />}
                </span>
              </button>
            ))}
            {shown.length === 0 && <p className="px-3 py-6 text-center text-sm text-slate-400">No documents</p>}
          </div>
        </div>
      )}
    </div>
  );
}
