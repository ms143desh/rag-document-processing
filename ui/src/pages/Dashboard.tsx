import {
  ArrowRight,
  Bot,
  Boxes,
  Cpu,
  Database,
  FileSearch,
  FileStack,
  Layers,
  MessageSquareText,
  ScanText,
  Sparkles,
  TriangleAlert,
  Upload,
} from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card, CardHeader } from "../components/ui/Card";
import { EmptyState, Skeleton } from "../components/ui/Feedback";
import { FileIcon } from "../components/ui/Misc";
import { useDocuments, useHealth } from "../lib/hooks";
import { timeAgo } from "../lib/utils";

function Stat({ icon, label, value, tone }: { icon: ReactNode; label: string; value: ReactNode; tone: string }) {
  return (
    <Card className="group relative overflow-hidden p-5 transition hover:-translate-y-0.5 hover:shadow-md">
      <div className={`absolute -right-6 -top-6 h-24 w-24 rounded-full opacity-10 blur-2xl transition group-hover:opacity-25 ${tone}`} />
      <div className={`mb-4 flex h-10 w-10 items-center justify-center rounded-xl text-white shadow-lg ${tone}`}>{icon}</div>
      <p className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">{value}</p>
      <p className="text-sm text-slate-500 dark:text-slate-400">{label}</p>
    </Card>
  );
}

const ACTIONS = [
  { to: "/ask", icon: MessageSquareText, title: "Ask a question", text: "Grounded answers with page-level citations" },
  { to: "/extract", icon: ScanText, title: "Extract data", text: "Invoices, contracts or your own fields as JSON" },
  { to: "/search", icon: FileSearch, title: "Explore retrieval", text: "See dense, keyword and rerank scores" },
  { to: "/agent", icon: Bot, title: "Run an agent", text: "Multi-step tasks across documents" },
];

const PIPELINE = [
  { icon: Upload, title: "Ingest", text: "PDF, Markdown & text" },
  { icon: Layers, title: "Structure", text: "Headings, tables, sections" },
  { icon: Database, title: "Index", text: "Vectors + BM25 keywords" },
  { icon: Sparkles, title: "Rerank", text: "Cross-encoder relevance" },
  { icon: MessageSquareText, title: "Answer", text: "Cited, grounded output" },
];

export default function DashboardPage() {
  const { data: docs, isLoading } = useDocuments();
  const { data: health } = useHealth();
  const totals = (docs ?? []).reduce(
    (t, d) => ({ pages: t.pages + d.pages, chunks: t.chunks + d.chunks, warnings: t.warnings + (d.warnings.length ? 1 : 0) }),
    { pages: 0, chunks: 0, warnings: 0 },
  );
  const recent = [...(docs ?? [])].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 5);

  return (
    <div className="space-y-8 animate-fade-in">
      <section className="relative overflow-hidden rounded-3xl bg-slate-950 p-8 text-white shadow-xl sm:p-10">
        <div className="absolute inset-0 bg-brand opacity-90" />
        <div className="absolute -right-20 -top-24 h-80 w-80 rounded-full bg-white/20 blur-3xl" />
        <div className="absolute -bottom-32 left-1/3 h-72 w-72 rounded-full bg-fuchsia-400/30 blur-3xl" />
        <div className="relative flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-2xl">
            <Badge tone="violet" className="!bg-white/15 !text-white !ring-white/25">
              <Sparkles className="h-3 w-3" /> AI document intelligence
            </Badge>
            <h2 className="mt-4 text-3xl font-bold tracking-tight sm:text-4xl">Turn your documents into answers.</h2>
            <p className="mt-3 text-base text-indigo-100">
              Upload PDFs and notes, ask questions in plain language, and extract structured data. Every answer is backed by citations to the exact page.
            </p>
          </div>
          <div className="flex flex-wrap gap-3">
            <Link to="/documents">
              <Button variant="secondary" size="lg" icon={<Upload className="h-4 w-4" />} className="!bg-white !text-indigo-700 !ring-0">
                Upload documents
              </Button>
            </Link>
            <Link to="/ask">
              <Button size="lg" className="!bg-white/15 !shadow-none ring-1 ring-white/30 hover:!bg-white/25" icon={<MessageSquareText className="h-4 w-4" />}>
                Start asking
              </Button>
            </Link>
          </div>
        </div>
      </section>

      <section className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat icon={<FileStack className="h-5 w-5" />} label="Documents" value={isLoading ? <Skeleton className="h-7 w-10" /> : docs?.length ?? 0} tone="bg-indigo-500" />
        <Stat icon={<Layers className="h-5 w-5" />} label="Pages processed" value={isLoading ? <Skeleton className="h-7 w-10" /> : totals.pages} tone="bg-violet-500" />
        <Stat icon={<Boxes className="h-5 w-5" />} label="Indexed chunks" value={isLoading ? <Skeleton className="h-7 w-10" /> : totals.chunks} tone="bg-fuchsia-500" />
        <Stat icon={<TriangleAlert className="h-5 w-5" />} label="Docs with warnings" value={isLoading ? <Skeleton className="h-7 w-10" /> : totals.warnings} tone="bg-amber-500" />
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader
            title="Recent documents"
            description="Latest uploads in your knowledge base"
            icon={<FileStack className="h-4 w-4" />}
            actions={
              <Link to="/documents" className="flex items-center gap-1 text-sm font-medium text-indigo-600 hover:text-indigo-500 dark:text-indigo-400">
                View all <ArrowRight className="h-4 w-4" />
              </Link>
            }
          />
          {isLoading ? (
            <div className="space-y-3 p-5">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-12" />)}</div>
          ) : recent.length === 0 ? (
            <EmptyState
              icon={<Upload className="h-6 w-6" />}
              title="No documents yet"
              description="Upload your first PDF, Markdown or text file to start asking questions."
              action={<Link to="/documents"><Button icon={<Upload className="h-4 w-4" />}>Upload documents</Button></Link>}
            />
          ) : (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {recent.map((d) => (
                <li key={d.document_id} className="flex items-center gap-4 px-5 py-3.5 transition hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                  <FileIcon filename={d.filename} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium text-slate-900 dark:text-white">{d.filename}</p>
                    <p className="text-xs text-slate-500">{d.pages} pages · {d.chunks} chunks · {timeAgo(d.created_at)}</p>
                  </div>
                  {d.warnings.length > 0 && <Badge tone="amber">{d.warnings.length} warning</Badge>}
                  <Link to={`/ask?doc=${d.document_id}`}>
                    <Button variant="ghost" size="sm" icon={<MessageSquareText className="h-3.5 w-3.5" />}>Ask</Button>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <CardHeader title="System" description="Active AI configuration" icon={<Cpu className="h-4 w-4" />} />
          <dl className="space-y-3 p-5 text-sm">
            {[
              ["Language model", health ? `${health.llm_provider} · ${health.llm_model}` : "—"],
              ["Embeddings", health?.embedding_provider ?? "—"],
              ["Vector database", health?.vector_store ?? "—"],
              ["Retrieval", health?.retrieval_mode ?? "—"],
              ["Reranker", health?.reranker ?? "—"],
            ].map(([k, v]) => (
              <div key={k} className="flex items-center justify-between gap-3">
                <dt className="text-slate-500 dark:text-slate-400">{k}</dt>
                <dd className="truncate rounded-lg bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-200">{v}</dd>
              </div>
            ))}
          </dl>
        </Card>
      </div>

      <section>
        <h3 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Quick actions</h3>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {ACTIONS.map(({ to, icon: Icon, title, text }) => (
            <Link key={to} to={to}>
              <Card className="group h-full p-5 transition hover:-translate-y-0.5 hover:border-indigo-300 hover:shadow-lg hover:shadow-indigo-500/10 dark:hover:border-indigo-500/40">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 transition group-hover:bg-brand group-hover:text-white dark:bg-indigo-500/10 dark:text-indigo-300">
                  <Icon className="h-5 w-5" />
                </div>
                <p className="mt-4 flex items-center gap-1 font-semibold text-slate-900 dark:text-white">
                  {title} <ArrowRight className="h-4 w-4 -translate-x-1 opacity-0 transition group-hover:translate-x-0 group-hover:opacity-100" />
                </p>
                <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">{text}</p>
              </Card>
            </Link>
          ))}
        </div>
      </section>

      <Card className="p-6">
        <h3 className="font-semibold text-slate-900 dark:text-white">How it works</h3>
        <p className="text-sm text-slate-500 dark:text-slate-400">Structure-aware ingestion and hybrid retrieval keep every answer grounded in your documents.</p>
        <ol className="mt-6 grid gap-4 sm:grid-cols-5">
          {PIPELINE.map(({ icon: Icon, title, text }, i) => (
            <li key={title} className="relative flex flex-col items-center text-center">
              {i < PIPELINE.length - 1 && <span className="absolute left-1/2 top-6 hidden h-px w-full bg-gradient-to-r from-indigo-300 to-violet-300 sm:block dark:from-indigo-500/40 dark:to-violet-500/40" />}
              <div className="relative flex h-12 w-12 items-center justify-center rounded-2xl bg-white text-indigo-600 shadow-md ring-1 ring-slate-200 dark:bg-slate-800 dark:text-indigo-300 dark:ring-slate-700">
                <Icon className="h-5 w-5" />
              </div>
              <p className="mt-3 text-sm font-semibold text-slate-800 dark:text-slate-100">{title}</p>
              <p className="text-xs text-slate-500 dark:text-slate-400">{text}</p>
            </li>
          ))}
        </ol>
      </Card>
    </div>
  );
}
