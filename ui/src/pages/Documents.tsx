import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  CloudUpload,
  FileStack,
  Hash,
  LoaderCircle,
  MessageSquareText,
  MoreHorizontal,
  RefreshCw,
  ScanText,
  Search,
  Sparkles,
  Trash2,
  TriangleAlert,
  X,
} from "lucide-react";
import { useCallback, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card, CardHeader } from "../components/ui/Card";
import { Alert, EmptyState, Skeleton, ThinkingDots } from "../components/ui/Feedback";
import { Input, Switch } from "../components/ui/Form";
import { Markdown } from "../components/ui/Markdown";
import { CopyButton, FileIcon } from "../components/ui/Misc";
import { Drawer, Modal } from "../components/ui/Overlay";
import { api, errorMessage, uploadDocuments } from "../lib/api";
import { useDocuments } from "../lib/hooks";
import type { DocumentInfo, SummaryResponse } from "../lib/types";
import { cn, formatBytes, formatDate, ms, timeAgo } from "../lib/utils";

const ACCEPT = [".pdf", ".md", ".txt"];

function Dropzone() {
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [drag, setDrag] = useState(false);
  const [force, setForce] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);

  const add = useCallback((list: FileList | null) => {
    if (!list) return;
    const accepted = [...list].filter((f) => ACCEPT.some((ext) => f.name.toLowerCase().endsWith(ext)));
    if (accepted.length < list.length) toast.warning("Only PDF, Markdown and text files are supported.");
    setFiles((prev) => [...prev, ...accepted.filter((f) => !prev.some((p) => p.name === f.name && p.size === f.size))]);
  }, []);

  const upload = useMutation({
    mutationFn: () => uploadDocuments(files, force, setProgress),
    onSuccess: (docs) => {
      const warned = docs.filter((d) => d.warnings.length);
      toast.success(`${docs.length} document${docs.length > 1 ? "s" : ""} processed`, {
        description: `${docs.reduce((n, d) => n + d.chunks, 0)} chunks indexed`,
      });
      warned.forEach((d) => toast.warning(d.filename, { description: d.warnings.join(" ") }));
      setFiles([]);
      qc.invalidateQueries({ queryKey: ["documents"] });
    },
    onError: (e) => toast.error("Upload failed", { description: errorMessage(e) }),
    onSettled: () => setProgress(null),
  });

  const uploading = upload.isPending;
  return (
    <Card className="overflow-hidden">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          add(e.dataTransfer.files);
        }}
        onClick={() => !uploading && input.current?.click()}
        className={cn(
          "relative m-4 flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition",
          drag
            ? "scale-[1.01] border-indigo-500 bg-indigo-50/80 dark:bg-indigo-500/10"
            : "border-slate-200 hover:border-indigo-300 hover:bg-slate-50 dark:border-slate-700 dark:hover:border-indigo-500/50 dark:hover:bg-slate-800/40",
        )}
      >
        <input ref={input} type="file" multiple accept={ACCEPT.join(",")} className="hidden" onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
        <div className={cn("mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-brand text-white shadow-lg shadow-indigo-500/30 transition", drag && "scale-110")}>
          <CloudUpload className="h-7 w-7" />
        </div>
        <p className="font-semibold text-slate-900 dark:text-white">{drag ? "Drop to add files" : "Drag & drop files here"}</p>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          or <span className="font-medium text-indigo-600 dark:text-indigo-400">browse</span> · PDF, Markdown, TXT · structure-aware parsing of headings & tables
        </p>
      </div>

      {files.length > 0 && (
        <div className="border-t border-slate-100 px-4 pb-4 pt-3 animate-slide-up dark:border-slate-800">
          <ul className="space-y-2">
            {files.map((f) => (
              <li key={f.name + f.size} className="flex items-center gap-3 rounded-xl bg-slate-50 px-3 py-2 dark:bg-slate-800/50">
                <FileIcon filename={f.name} className="h-8 w-8 [&_svg]:h-4 [&_svg]:w-4" />
                <span className="min-w-0 flex-1 truncate text-sm font-medium">{f.name}</span>
                <span className="text-xs text-slate-400">{formatBytes(f.size)}</span>
                {!uploading && (
                  <button onClick={() => setFiles(files.filter((x) => x !== f))} className="rounded-md p-1 text-slate-400 hover:bg-slate-200 hover:text-slate-700 dark:hover:bg-slate-700" aria-label="Remove">
                    <X className="h-4 w-4" />
                  </button>
                )}
              </li>
            ))}
          </ul>
          {uploading && (
            <div className="mt-3">
              <div className="mb-1 flex justify-between text-xs text-slate-500">
                <span>{progress !== null && progress < 1 ? "Uploading…" : "Parsing, chunking & embedding…"}</span>
                <span>{progress !== null ? Math.round(progress * 100) : 0}%</span>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                <div className={cn("h-full rounded-full bg-brand transition-all", progress === 1 && "animate-pulse")} style={{ width: `${(progress ?? 0) * 100}%` }} />
              </div>
            </div>
          )}
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <Switch checked={force} onChange={setForce} label="Re-ingest duplicates" description="Process again even if an identical file exists" />
            <div className="flex gap-2">
              <Button variant="ghost" onClick={() => setFiles([])} disabled={uploading}>Clear</Button>
              <Button onClick={() => upload.mutate()} loading={uploading} icon={<CloudUpload className="h-4 w-4" />}>
                Upload {files.length} file{files.length > 1 ? "s" : ""}
              </Button>
            </div>
          </div>
        </div>
      )}
    </Card>
  );
}

function DocumentDrawer({ doc, onClose }: { doc: DocumentInfo | null; onClose: () => void }) {
  const navigate = useNavigate();
  const [summaries, setSummaries] = useState<Record<string, SummaryResponse>>({});
  const summarize = useMutation({
    mutationFn: (id: string) => api.summarize(id),
    onSuccess: (s) => setSummaries((prev) => ({ ...prev, [s.document_id]: s })),
    onError: (e) => toast.error("Summary failed", { description: errorMessage(e) }),
  });
  if (!doc) return null;
  const summary = summaries[doc.document_id];
  return (
    <Drawer open onClose={onClose} title={doc.filename} subtitle={<span className="font-mono text-xs">{doc.document_id}</span>}>
      <div className="space-y-6">
        <div className="grid grid-cols-3 gap-3">
          {[
            ["Pages", doc.pages],
            ["Chunks", doc.chunks],
            ["Uploaded", formatDate(doc.created_at)],
          ].map(([k, v]) => (
            <div key={k} className="rounded-xl bg-slate-50 p-3 dark:bg-slate-800/50">
              <p className="text-xs text-slate-500">{k}</p>
              <p className="mt-0.5 font-semibold text-slate-900 dark:text-white">{v}</p>
            </div>
          ))}
        </div>
        {doc.warnings.map((w) => <Alert key={w} tone="warning">{w}</Alert>)}
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" icon={<MessageSquareText className="h-3.5 w-3.5" />} onClick={() => navigate(`/ask?doc=${doc.document_id}`)}>Ask about it</Button>
          <Button size="sm" variant="secondary" icon={<ScanText className="h-3.5 w-3.5" />} onClick={() => navigate(`/extract?doc=${doc.document_id}`)}>Extract data</Button>
          <Button size="sm" variant="secondary" icon={<Search className="h-3.5 w-3.5" />} onClick={() => navigate(`/search?doc=${doc.document_id}`)}>Search inside</Button>
        </div>
        <Card className="overflow-hidden">
          <CardHeader
            title="AI summary"
            icon={<Sparkles className="h-4 w-4" />}
            actions={
              <Button size="sm" variant={summary ? "ghost" : "primary"} loading={summarize.isPending} onClick={() => summarize.mutate(doc.document_id)} icon={<Sparkles className="h-3.5 w-3.5" />}>
                {summary ? "Regenerate" : "Summarize"}
              </Button>
            }
          />
          <div className="p-5">
            {summarize.isPending ? (
              <ThinkingDots label="Reading the document…" />
            ) : summary ? (
              <div className="animate-fade-in">
                <Markdown>{summary.summary}</Markdown>
                <p className="mt-4 text-xs text-slate-400">{summary.model} · {ms(summary.latency_ms)}</p>
              </div>
            ) : (
              <p className="text-sm text-slate-500">Generate a concise summary with key facts, dates and action items.</p>
            )}
          </div>
        </Card>
        <div>
          <p className="mb-1 flex items-center gap-1.5 text-xs font-medium text-slate-500"><Hash className="h-3.5 w-3.5" /> SHA-256</p>
          <div className="flex items-center gap-2 rounded-xl bg-slate-50 px-3 py-2 dark:bg-slate-800/50">
            <code className="min-w-0 flex-1 truncate font-mono text-xs text-slate-600 dark:text-slate-300">{doc.sha256}</code>
            <CopyButton text={doc.sha256} />
          </div>
        </div>
      </div>
    </Drawer>
  );
}

function RowMenu({ doc, onDelete, onReindex, onOpen }: { doc: DocumentInfo; onDelete: () => void; onReindex: () => void; onOpen: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="relative" onMouseLeave={() => setOpen(false)}>
      <Button variant="ghost" size="icon" onClick={(e) => { e.stopPropagation(); setOpen((o) => !o); }} aria-label={`Actions for ${doc.filename}`}>
        <MoreHorizontal className="h-4 w-4" />
      </Button>
      {open && (
        <div className="absolute right-0 z-20 w-44 overflow-hidden rounded-xl bg-white p-1 shadow-xl ring-1 ring-slate-200 animate-fade-in dark:bg-slate-900 dark:ring-slate-700" onClick={(e) => e.stopPropagation()}>
          {[
            { label: "Details & summary", icon: Sparkles, action: onOpen },
            { label: "Re-index", icon: RefreshCw, action: onReindex },
            { label: "Delete", icon: Trash2, action: onDelete, danger: true },
          ].map(({ label, icon: Icon, action, danger }) => (
            <button key={label} onClick={() => { setOpen(false); action(); }} className={cn("flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm", danger ? "text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-500/10" : "text-slate-700 hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-800")}>
              <Icon className="h-4 w-4" /> {label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function DocumentsPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { data: docs = [], isLoading, error } = useDocuments();
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState<DocumentInfo | null>(null);
  const [toDelete, setToDelete] = useState<DocumentInfo | null>(null);
  const [reindexing, setReindexing] = useState<string | null>(null);

  const shown = useMemo(
    () => [...docs].filter((d) => d.filename.toLowerCase().includes(filter.toLowerCase())).sort((a, b) => b.created_at.localeCompare(a.created_at)),
    [docs, filter],
  );
  const refresh = () => qc.invalidateQueries({ queryKey: ["documents"] });

  const remove = useMutation({
    mutationFn: (id: string) => api.deleteDocument(id),
    onSuccess: () => {
      toast.success("Document deleted");
      setToDelete(null);
      refresh();
    },
    onError: (e) => toast.error("Delete failed", { description: errorMessage(e) }),
  });
  const reindex = useMutation({
    mutationFn: (id: string) => {
      setReindexing(id);
      return api.reindexDocument(id);
    },
    onSuccess: (d) => {
      toast.success(`Re-indexed ${d.filename}`, { description: `${d.chunks} chunks` });
      refresh();
    },
    onError: (e) => toast.error("Re-index failed", { description: errorMessage(e) }),
    onSettled: () => setReindexing(null),
  });
  const reindexAll = useMutation({
    mutationFn: api.reindexAll,
    onSuccess: (d) => {
      toast.success(`Re-indexed ${d.length} documents`);
      refresh();
    },
    onError: (e) => toast.error("Re-index failed", { description: errorMessage(e) }),
  });

  return (
    <div className="space-y-6 animate-fade-in">
      <Dropzone />
      <Card>
        <CardHeader
          title="Library"
          description={`${docs.length} document${docs.length === 1 ? "" : "s"} · ${docs.reduce((n, d) => n + d.chunks, 0)} chunks indexed`}
          icon={<FileStack className="h-4 w-4" />}
          actions={
            <>
              <div className="relative hidden sm:block">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <Input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter by name…" className="h-9 w-56 py-0 pl-9" />
              </div>
              <Button variant="secondary" size="sm" loading={reindexAll.isPending} disabled={!docs.length} icon={<RefreshCw className="h-3.5 w-3.5" />} onClick={() => reindexAll.mutate()}>
                Re-index all
              </Button>
            </>
          }
        />
        {error ? (
          <div className="p-5"><Alert tone="error" title="Could not load documents">{errorMessage(error)}</Alert></div>
        ) : isLoading ? (
          <div className="space-y-3 p-5">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-14" />)}</div>
        ) : shown.length === 0 ? (
          <EmptyState icon={<FileStack className="h-6 w-6" />} title={filter ? "No matching documents" : "Your library is empty"} description={filter ? "Try a different name." : "Drop files above to build your knowledge base."} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  <th className="px-5 py-3">Document</th>
                  <th className="hidden px-3 py-3 md:table-cell">Pages</th>
                  <th className="hidden px-3 py-3 md:table-cell">Chunks</th>
                  <th className="hidden px-3 py-3 lg:table-cell">Added</th>
                  <th className="px-3 py-3">Status</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {shown.map((d) => (
                  <tr key={d.document_id} onClick={() => setSelected(d)} className="cursor-pointer transition hover:bg-indigo-50/40 dark:hover:bg-indigo-500/5">
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-3">
                        <FileIcon filename={d.filename} />
                        <div className="min-w-0">
                          <p className="truncate font-medium text-slate-900 dark:text-white">{d.filename}</p>
                          <p className="font-mono text-[0.7rem] text-slate-400">{d.document_id}</p>
                        </div>
                      </div>
                    </td>
                    <td className="hidden px-3 py-3 text-slate-600 md:table-cell dark:text-slate-300">{d.pages}</td>
                    <td className="hidden px-3 py-3 text-slate-600 md:table-cell dark:text-slate-300">{d.chunks}</td>
                    <td className="hidden px-3 py-3 text-slate-500 lg:table-cell">{timeAgo(d.created_at)}</td>
                    <td className="px-3 py-3">
                      {reindexing === d.document_id ? (
                        <Badge tone="indigo" icon={<LoaderCircle className="h-3 w-3 animate-spin" />}>Indexing</Badge>
                      ) : d.warnings.length ? (
                        <Badge tone="amber" icon={<TriangleAlert className="h-3 w-3" />}>Warning</Badge>
                      ) : (
                        <Badge tone="green">Indexed</Badge>
                      )}
                    </td>
                    <td className="px-5 py-3">
                      <div className="flex items-center justify-end gap-1" onClick={(e) => e.stopPropagation()}>
                        <Button variant="ghost" size="sm" className="hidden sm:inline-flex" icon={<MessageSquareText className="h-3.5 w-3.5" />} onClick={() => navigate(`/ask?doc=${d.document_id}`)}>Ask</Button>
                        <Button variant="ghost" size="sm" className="hidden sm:inline-flex" icon={<ScanText className="h-3.5 w-3.5" />} onClick={() => navigate(`/extract?doc=${d.document_id}`)}>Extract</Button>
                        <RowMenu doc={d} onOpen={() => setSelected(d)} onReindex={() => reindex.mutate(d.document_id)} onDelete={() => setToDelete(d)} />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <DocumentDrawer doc={selected} onClose={() => setSelected(null)} />
      <Modal
        open={!!toDelete}
        onClose={() => setToDelete(null)}
        title="Delete document?"
        footer={
          <>
            <Button variant="ghost" onClick={() => setToDelete(null)}>Cancel</Button>
            <Button variant="danger" loading={remove.isPending} icon={<Trash2 className="h-4 w-4" />} onClick={() => toDelete && remove.mutate(toDelete.document_id)}>Delete</Button>
          </>
        }
      >
        <strong className="text-slate-900 dark:text-white">{toDelete?.filename}</strong> and its {toDelete?.chunks} indexed chunks will be permanently removed. This cannot be undone.
      </Modal>
    </div>
  );
}
