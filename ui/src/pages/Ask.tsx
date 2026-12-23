import { ArrowUp, BookOpenText, Bot, CircleHelp, FileText, MessageSquareText, Quote, Sparkles, Timer, Trash2, User } from "lucide-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { useSearchParams } from "react-router-dom";
import { ConfidenceBadge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Alert, EmptyState, ThinkingDots } from "../components/ui/Feedback";
import { Select } from "../components/ui/Form";
import { DocumentPicker } from "../components/ui/DocumentPicker";
import { Markdown } from "../components/ui/Markdown";
import { CopyButton, Kbd } from "../components/ui/Misc";
import { api, errorMessage } from "../lib/api";
import { useDocuments, useHistory, usePersistentState } from "../lib/hooks";
import type { QueryResponse } from "../lib/types";
import { cn, ms } from "../lib/utils";

interface Message {
  id: string;
  role: "user" | "assistant";
  text: string;
  response?: QueryResponse;
  error?: string;
  pending?: boolean;
}

const SUGGESTIONS = [
  "What are the payment terms and due dates?",
  "Summarise the termination and renewal clauses.",
  "Which plans offer a 99.99% SLA?",
  "How much parental leave do primary caregivers get?",
];

function SourcesPanel({ message, active, onSelect, existingDocs }: { message?: Message; active: string | null; onSelect: (id: string) => void; existingDocs: Set<string> }) {
  const citations = message?.response?.citations ?? [];
  return (
    <Card className="flex h-full flex-col overflow-hidden">
      <div className="flex items-center gap-2 border-b border-slate-100 px-5 py-4 dark:border-slate-800">
        <BookOpenText className="h-4 w-4 text-indigo-500" />
        <h3 className="font-semibold text-slate-900 dark:text-white">Sources</h3>
        {citations.length > 0 && <span className="ml-auto text-xs text-slate-400">{citations.length} cited</span>}
      </div>
      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {citations.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center px-4 text-center text-sm text-slate-400">
            <Quote className="mb-3 h-8 w-8 text-slate-300 dark:text-slate-600" />
            Citations for the selected answer appear here, with the exact page and supporting quote.
          </div>
        ) : (
          citations.map((c) => (
            <button
              key={c.source_id}
              onClick={() => onSelect(c.source_id)}
              className={cn(
                "w-full rounded-2xl p-4 text-left ring-1 transition animate-slide-up",
                active === c.source_id
                  ? "bg-indigo-50 ring-indigo-300 shadow-md shadow-indigo-500/10 dark:bg-indigo-500/10 dark:ring-indigo-500/40"
                  : "bg-white ring-slate-200 hover:ring-indigo-200 dark:bg-slate-900 dark:ring-slate-800 dark:hover:ring-indigo-500/30",
              )}
            >
              <div className="flex items-center gap-2">
                <span className="rounded-md bg-brand px-1.5 py-0.5 text-[0.7rem] font-bold text-white">{c.source_id}</span>
                <FileText className="h-3.5 w-3.5 text-slate-400" />
                <span className="truncate text-sm font-medium text-slate-800 dark:text-slate-100">{c.filename}</span>
                <span className="ml-auto shrink-0 rounded-md bg-slate-100 px-1.5 py-0.5 text-[0.7rem] font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300">p. {c.page}</span>
              </div>
              {!existingDocs.has(c.document_id) && (
                <p className="mt-2 text-xs font-medium text-rose-600 dark:text-rose-400">This document has since been deleted</p>
              )}
              {c.section && <p className="mt-2 truncate text-xs text-indigo-600 dark:text-indigo-300">§ {c.section}</p>}
              <blockquote className="mt-2 border-l-2 border-indigo-300 pl-3 text-sm italic text-slate-600 dark:border-indigo-500/50 dark:text-slate-300">“{c.quote}”</blockquote>
            </button>
          ))
        )}
      </div>
    </Card>
  );
}

function AssistantMessage({ m, active, selected, onCite, onSelect }: { m: Message; active: string | null; selected: boolean; onCite: (id: string) => void; onSelect: () => void }) {
  const r = m.response;
  return (
    <div className="flex gap-3 animate-slide-up">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-brand text-white shadow-md"><Bot className="h-4 w-4" /></div>
      <div
        onClick={onSelect}
        className={cn(
          "min-w-0 flex-1 cursor-default rounded-2xl rounded-tl-md px-4 py-3 ring-1 transition",
          selected ? "ring-indigo-200 dark:ring-indigo-500/30" : "ring-transparent",
          r && !r.answer_found ? "bg-amber-50/80 dark:bg-amber-500/5" : "bg-white dark:bg-slate-900",
          "shadow-sm",
        )}
      >
        {m.pending ? (
          <ThinkingDots label="Searching documents and composing a grounded answer…" />
        ) : m.error ? (
          <Alert tone="error" title="Request failed">{m.error}</Alert>
        ) : r ? (
          <>
            {!r.answer_found && (
              <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-amber-700 dark:text-amber-300">
                <CircleHelp className="h-3.5 w-3.5" /> Not found in your documents
              </p>
            )}
            <Markdown onCite={onCite} activeCite={selected ? active : null}>{r.answer}</Markdown>
            {r.citations.length > 0 && (
              <div className="mt-3 space-y-2 lg:hidden">
                {r.citations.map((c) => (
                  <div key={c.source_id} className="rounded-xl bg-slate-50 p-2.5 text-xs dark:bg-slate-800/60">
                    <span className="font-semibold text-indigo-600 dark:text-indigo-300">{c.source_id}</span> · {c.filename} · p. {c.page}
                    <p className="mt-1 italic text-slate-500 dark:text-slate-400">“{c.quote}”</p>
                  </div>
                ))}
              </div>
            )}
            {r.warnings.length > 0 && (
              <ul className="mt-3 space-y-1 text-xs text-amber-700 dark:text-amber-300">{r.warnings.map((w) => <li key={w}>⚠ {w}</li>)}</ul>
            )}
            <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3 text-xs text-slate-400 dark:border-slate-800">
              {r.answer_found && <ConfidenceBadge confidence={r.confidence} />}
              <span className="flex items-center gap-1"><Timer className="h-3.5 w-3.5" />{ms(r.latency_ms)}</span>
              <span>retrieval {ms(r.retrieval_ms)}</span>
              <span className="hidden sm:inline">· {r.model}</span>
              <CopyButton text={r.answer} className="ml-auto" />
            </div>
          </>
        ) : null}
      </div>
    </div>
  );
}

export default function AskPage() {
  const [params] = useSearchParams();
  const qc = useQueryClient();
  const { data: history = [], isLoading } = useHistory();
  const { data: docs = [] } = useDocuments();
  const [pending, setPending] = useState<Message[]>([]);
  const [scope, setScope] = useState<string[]>(() => (params.get("doc") ? [params.get("doc")!] : []));
  const [topK, setTopK] = usePersistentState("rag.topK", 5);
  const [input, setInput] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [activeCite, setActiveCite] = useState<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const busy = pending.some((m) => m.pending);
  const existingDocs = useMemo(() => new Set(docs.map((d) => d.document_id)), [docs]);

  // Conversation = saved server history + the in-flight / failed question of this session.
  const messages: Message[] = useMemo(
    () => [
      ...history.flatMap((h): Message[] => [
        { id: `${h.id}-q`, role: "user", text: h.question },
        { id: h.id, role: "assistant", text: "", response: h.response },
      ]),
      ...pending,
    ],
    [history, pending],
  );

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, busy]);

  const assistantMessages = messages.filter((m) => m.role === "assistant" && m.response);
  const selected = useMemo(
    () => messages.find((m) => m.id === selectedId) ?? assistantMessages[assistantMessages.length - 1],
    [messages, selectedId, assistantMessages],
  );

  async function ask(question: string) {
    const q = question.trim();
    if (!q || busy) return;
    const id = crypto.randomUUID();
    setInput("");
    setPending([{ id: `${id}-q`, role: "user", text: q }, { id, role: "assistant", text: "", pending: true }]);
    try {
      const response = await api.query(q, topK, scope);
      await qc.invalidateQueries({ queryKey: ["history"] });
      setPending([]);
      setSelectedId(null); // newest answer
      setActiveCite(response.citations[0]?.source_id ?? null);
    } catch (e) {
      setPending((m) => m.map((x) => (x.id === id ? { ...x, pending: false, error: errorMessage(e) } : x)));
    }
  }

  const clear = useMutation({
    mutationFn: api.clearHistory,
    onSuccess: () => {
      setPending([]);
      setSelectedId(null);
      qc.invalidateQueries({ queryKey: ["history"] });
    },
    onError: (e) => toast.error("Could not clear history", { description: errorMessage(e) }),
  });

  return (
    <div className="grid h-[calc(100vh-8.5rem)] grid-cols-[minmax(0,1fr)] gap-6 animate-fade-in lg:h-[calc(100vh-10rem)] lg:grid-cols-[minmax(0,1fr)_22rem]">
      <Card className="flex min-h-0 flex-col overflow-hidden">
        <div className="flex-1 space-y-6 overflow-y-auto bg-slate-50/50 p-4 sm:p-6 dark:bg-slate-950/30">
          {isLoading ? (
            <ThinkingDots label="Loading conversation…" />
          ) : messages.length === 0 ? (
            <EmptyState
              icon={<MessageSquareText className="h-6 w-6" />}
              title="Ask anything about your documents"
              description="Answers are grounded only in your uploaded files and cite the exact page. If the answer isn't there, you'll be told."
              action={
                <div className="grid gap-2 sm:grid-cols-2">
                  {SUGGESTIONS.map((s) => (
                    <button key={s} onClick={() => ask(s)} className="flex items-center gap-2 rounded-xl bg-white px-4 py-3 text-left text-sm text-slate-700 shadow-sm ring-1 ring-slate-200 transition hover:-translate-y-0.5 hover:ring-indigo-300 dark:bg-slate-900 dark:text-slate-200 dark:ring-slate-700">
                      <Sparkles className="h-4 w-4 shrink-0 text-indigo-500" /> {s}
                    </button>
                  ))}
                </div>
              }
            />
          ) : (
            messages.map((m) =>
              m.role === "user" ? (
                <div key={m.id} className="flex justify-end gap-3 animate-slide-up">
                  <div className="max-w-[85%] rounded-2xl rounded-tr-md bg-brand px-4 py-2.5 text-sm text-white shadow-md shadow-indigo-500/20">{m.text}</div>
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-300"><User className="h-4 w-4" /></div>
                </div>
              ) : (
                <AssistantMessage
                  key={m.id}
                  m={m}
                  active={activeCite}
                  selected={selected?.id === m.id}
                  onSelect={() => setSelectedId(m.id)}
                  onCite={(cite) => {
                    setSelectedId(m.id);
                    setActiveCite(cite);
                  }}
                />
              ),
            )
          )}
          <div ref={bottom} />
        </div>

        <div className="border-t border-slate-100 bg-white p-3 sm:p-4 dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <DocumentPicker value={scope} onChange={setScope} />
            <Select value={topK} onChange={(e) => setTopK(Number(e.target.value))} className="!h-9 !w-auto py-0 text-xs" aria-label="Passages">
              {[3, 5, 8, 10].map((k) => <option key={k} value={k}>{k} passages</option>)}
            </Select>
            {messages.length > 0 && (
              <Button variant="ghost" size="sm" className="ml-auto" icon={<Trash2 className="h-3.5 w-3.5" />} onClick={() => clear.mutate()} loading={clear.isPending} disabled={busy}>
                Clear chat
              </Button>
            )}
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              ask(input);
            }}
            className="flex items-end gap-2 rounded-2xl bg-slate-50 p-2 ring-1 ring-slate-200 transition focus-within:ring-2 focus-within:ring-indigo-500 dark:bg-slate-950 dark:ring-slate-700"
          >
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  ask(input);
                }
              }}
              rows={1}
              placeholder="Ask a question about your documents…"
              className="max-h-40 min-h-[2.5rem] flex-1 resize-none bg-transparent px-2 py-2 text-sm outline-none placeholder:text-slate-400"
            />
            <Button type="submit" size="icon" className="h-10 w-10 rounded-xl" disabled={!input.trim()} loading={busy} aria-label="Send">
              {!busy && <ArrowUp className="h-5 w-5" />}
            </Button>
          </form>
          <p className="mt-2 hidden text-center text-[0.7rem] text-slate-400 sm:block">
            <Kbd>Enter</Kbd> to send · <Kbd>Shift</Kbd>+<Kbd>Enter</Kbd> for a new line · answers cite sources like <span className="font-semibold text-indigo-500">S1</span>
          </p>
        </div>
      </Card>

      <div className="hidden min-h-0 lg:block">
        <SourcesPanel message={selected} active={activeCite} onSelect={setActiveCite} existingDocs={existingDocs} />
      </div>
    </div>
  );
}
