import { useMutation } from "@tanstack/react-query";
import { FileSearch, Hash, Layers, Search as SearchIcon, Table2, Text } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Alert, EmptyState, Skeleton } from "../components/ui/Feedback";
import { Slider } from "../components/ui/Form";
import { DocumentPicker } from "../components/ui/DocumentPicker";
import { Markdown } from "../components/ui/Markdown";
import { CopyButton, ScoreBar } from "../components/ui/Misc";
import { api, errorMessage } from "../lib/api";
import { useHealth } from "../lib/hooks";
import type { SearchHit } from "../lib/types";
import { cn } from "../lib/utils";

const EXAMPLES = ["INV-2026-0042", "termination notice period", "business class approval", "revenue by region"];

function ResultCard({ hit, rank, maxKeyword }: { hit: SearchHit; rank: number; maxKeyword: number }) {
  const [expanded, setExpanded] = useState(false);
  const isTable = hit.chunk_type === "table";
  const long = hit.content.length > 600;
  return (
    <Card className="overflow-hidden animate-slide-up" style={{ animationDelay: `${rank * 40}ms` }}>
      <div className="flex flex-col gap-4 p-5 sm:flex-row">
        <div className="flex items-start gap-4 sm:w-14 sm:flex-col sm:items-center">
          <div className={cn("flex h-10 w-10 items-center justify-center rounded-xl text-sm font-bold", rank === 1 ? "bg-brand text-white shadow-lg shadow-indigo-500/30" : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300")}>
            #{rank}
          </div>
          <div className="text-center sm:mt-1">
            <p className="text-lg font-bold text-slate-900 dark:text-white">{hit.score.toFixed(2)}</p>
            <p className="text-[0.65rem] uppercase tracking-wider text-slate-400">score</p>
          </div>
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-semibold text-slate-900 dark:text-white">{hit.filename}</span>
            <Badge tone="slate">page {hit.page}</Badge>
            <Badge tone={isTable ? "violet" : "sky"} icon={isTable ? <Table2 className="h-3 w-3" /> : <Text className="h-3 w-3" />}>{hit.chunk_type}</Badge>
            <CopyButton text={hit.content} className="ml-auto" />
          </div>
          {hit.section && (
            <p className="mt-1.5 flex items-center gap-1.5 truncate text-xs text-indigo-600 dark:text-indigo-300">
              <Layers className="h-3.5 w-3.5 shrink-0" /> {hit.section}
            </p>
          )}
          <div className={cn("relative mt-3 overflow-hidden rounded-xl bg-slate-50 p-4 dark:bg-slate-950/50", !expanded && long && "max-h-56")}>
            <Markdown>{isTable ? hit.content : hit.content.replace(/\n/g, "  \n")}</Markdown>
            {!expanded && long && <div className="absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-slate-50 dark:from-slate-950" />}
          </div>
          {long && (
            <button onClick={() => setExpanded((e) => !e)} className="mt-2 text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400">
              {expanded ? "Show less" : "Show full chunk"}
            </button>
          )}
          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <ScoreBar label="Dense (cosine)" value={hit.dense_score} tone="indigo" />
            <ScoreBar label="Keyword (BM25)" value={hit.keyword_score} max={maxKeyword || 1} tone="amber" />
            <ScoreBar label="Reranker" value={hit.rerank_score} tone="emerald" />
          </div>
          <p className="mt-3 flex items-center gap-1 font-mono text-[0.65rem] text-slate-400"><Hash className="h-3 w-3" />{hit.chunk_id}</p>
        </div>
      </div>
    </Card>
  );
}

export default function SearchPage() {
  const [params] = useSearchParams();
  const { data: health } = useHealth();
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState(5);
  const [scope, setScope] = useState<string[]>(() => (params.get("doc") ? [params.get("doc")!] : []));
  const search = useMutation({ mutationFn: (q: string) => api.search(q, topK, scope) });
  const results = search.data?.results ?? [];
  const maxKeyword = Math.max(0, ...results.map((r) => r.keyword_score ?? 0));

  const run = (q = query) => {
    if (!q.trim()) return;
    setQuery(q);
    search.mutate(q.trim());
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <Card className="p-5">
        <form onSubmit={(e) => { e.preventDefault(); run(); }} className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <SearchIcon className="pointer-events-none absolute left-4 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-400" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search by meaning or exact terms — e.g. ‘late payment fee’ or ‘GX-7781’"
              className="h-12 w-full rounded-xl bg-slate-50 pl-12 pr-4 text-sm ring-1 ring-slate-200 outline-none transition focus:bg-white focus:ring-2 focus:ring-indigo-500 dark:bg-slate-950 dark:ring-slate-700 dark:focus:bg-slate-900"
            />
          </div>
          <Button type="submit" size="lg" loading={search.isPending} icon={<SearchIcon className="h-4 w-4" />}>Search</Button>
        </form>
        <div className="mt-4 grid gap-4 sm:grid-cols-[1fr_16rem] sm:items-end">
          <div className="flex flex-wrap items-center gap-2">
            <DocumentPicker value={scope} onChange={setScope} />
            {EXAMPLES.map((ex) => (
              <button key={ex} onClick={() => run(ex)} className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-600 transition hover:bg-indigo-100 hover:text-indigo-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-indigo-500/20 dark:hover:text-indigo-200">
                {ex}
              </button>
            ))}
          </div>
          <Slider label="Results" value={topK} onChange={setTopK} min={1} max={20} />
        </div>
        {health && (
          <p className="mt-4 text-xs text-slate-500 dark:text-slate-400">
            Mode: <span className="font-medium text-slate-700 dark:text-slate-200">{health.retrieval_mode === "hybrid" ? "Hybrid (dense vectors + BM25 keywords, fused with RRF)" : "Dense vectors"}</span>
            {health.reranker !== "none" && <> → <span className="font-medium text-slate-700 dark:text-slate-200">{health.reranker} cross-encoder rerank</span></>}
          </p>
        )}
      </Card>

      {search.isError && <Alert tone="error" title="Search failed">{errorMessage(search.error)}</Alert>}
      {search.isPending ? (
        <div className="space-y-4">{[0, 1, 2].map((i) => <Card key={i} className="space-y-3 p-5"><Skeleton className="w-1/3" /><Skeleton className="h-20" /><Skeleton className="w-2/3" /></Card>)}</div>
      ) : search.data ? (
        results.length ? (
          <div className="space-y-4">
            <p className="text-sm text-slate-500 dark:text-slate-400">{results.length} passages for <span className="font-medium text-slate-800 dark:text-slate-100">“{search.data.query}”</span></p>
            {results.map((hit, i) => <ResultCard key={hit.chunk_id} hit={hit} rank={i + 1} maxKeyword={maxKeyword} />)}
          </div>
        ) : (
          <Card><EmptyState icon={<FileSearch className="h-6 w-6" />} title="No relevant passages" description="Nothing passed the relevance threshold. Try different wording or broaden the document scope." /></Card>
        )
      ) : (
        <Card>
          <EmptyState icon={<FileSearch className="h-6 w-6" />} title="Explore what the retriever finds" description="Each result shows the section it belongs to and how dense similarity, keyword match and the reranker scored it — useful for tuning and trust." />
        </Card>
      )}
    </div>
  );
}
