import { useMutation } from "@tanstack/react-query";
import { Bot, ChevronDown, FileSearch, ListChecks, MessageSquareText, Play, ScanText, Sparkles, Timer, Wrench } from "lucide-react";
import { useState } from "react";
import { Button } from "../components/ui/Button";
import { Card, CardHeader } from "../components/ui/Card";
import { Alert, EmptyState, ThinkingDots } from "../components/ui/Feedback";
import { Textarea } from "../components/ui/Form";
import { DocumentPicker } from "../components/ui/DocumentPicker";
import { Markdown } from "../components/ui/Markdown";
import { CopyButton } from "../components/ui/Misc";
import { api, errorMessage } from "../lib/api";
import type { AgentStep } from "../lib/types";
import { cn, ms } from "../lib/utils";

const EXAMPLES = [
  "Find the service agreement and tell me when it expires and how it renews.",
  "Extract the invoice details from the ACME invoice and give me the total and due date as JSON.",
  "Compare the 99.99% SLA plans in the vendor comparison and recommend the cheapest one.",
  "Summarise the employee handbook's leave policies.",
];

const TOOL_META: Record<string, { icon: typeof Bot; label: string; color: string }> = {
  list_documents: { icon: ListChecks, label: "List documents", color: "bg-sky-500" },
  search_documents: { icon: FileSearch, label: "Search documents", color: "bg-amber-500" },
  answer_question: { icon: MessageSquareText, label: "Answer question", color: "bg-indigo-500" },
  extract_structured_data: { icon: ScanText, label: "Extract structured data", color: "bg-violet-500" },
  summarize_document: { icon: Sparkles, label: "Summarise document", color: "bg-fuchsia-500" },
};

function Step({ step, index }: { step: AgentStep; index: number }) {
  const [open, setOpen] = useState(false);
  const meta = TOOL_META[step.tool] ?? { icon: Wrench, label: step.tool, color: "bg-slate-500" };
  const Icon = meta.icon;
  const failed = step.output_preview.startsWith("Tool error") || step.output_preview.startsWith("Unknown tool");
  return (
    <li className="relative pl-12 animate-slide-up" style={{ animationDelay: `${index * 80}ms` }}>
      <span className={cn("absolute left-0 top-0 flex h-9 w-9 items-center justify-center rounded-xl text-white shadow-md", failed ? "bg-rose-500" : meta.color)}>
        <Icon className="h-4 w-4" />
      </span>
      <button onClick={() => setOpen((o) => !o)} className="flex w-full items-center gap-2 text-left">
        <span className="text-xs font-semibold text-slate-400">Step {index + 1}</span>
        <span className="font-medium text-slate-900 dark:text-white">{meta.label}</span>
        <code className="hidden truncate rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[0.7rem] text-slate-500 sm:block dark:bg-slate-800">
          {Object.entries(step.tool_input).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(" ").slice(0, 80) || "()"}
        </code>
        <ChevronDown className={cn("ml-auto h-4 w-4 shrink-0 text-slate-400 transition", open && "rotate-180")} />
      </button>
      {open && (
        <div className="mt-3 space-y-2 animate-fade-in">
          <p className="text-[0.7rem] font-semibold uppercase tracking-wide text-slate-400">Input</p>
          <pre className="overflow-x-auto rounded-xl bg-slate-950 p-3 font-mono text-xs text-indigo-100">{JSON.stringify(step.tool_input, null, 2)}</pre>
          <p className="text-[0.7rem] font-semibold uppercase tracking-wide text-slate-400">Output (preview)</p>
          <pre className="max-h-60 overflow-auto whitespace-pre-wrap rounded-xl bg-slate-50 p-3 font-mono text-xs text-slate-700 ring-1 ring-slate-200 dark:bg-slate-900 dark:text-slate-300 dark:ring-slate-800">{step.output_preview}</pre>
        </div>
      )}
    </li>
  );
}

export default function AgentPage() {
  const [instruction, setInstruction] = useState("");
  const [scope, setScope] = useState<string[]>([]);
  const run = useMutation({ mutationFn: (text: string) => api.agent(text, scope) });
  const result = run.data;

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6 animate-fade-in xl:grid-cols-[26rem_minmax(0,1fr)]">
      <Card className="h-fit">
        <CardHeader title="Give the agent a task" description="It plans, calls tools, and reports back" icon={<Bot className="h-4 w-4" />} />
        <div className="space-y-4 p-5">
          <Textarea
            rows={5}
            value={instruction}
            onChange={(e) => setInstruction(e.target.value)}
            onKeyDown={(e) => (e.metaKey || e.ctrlKey) && e.key === "Enter" && instruction.trim() && run.mutate(instruction)}
            placeholder="Describe what you need, e.g. 'Find the invoice from ACME and return the total and due date as JSON'"
          />
          <div className="flex items-center justify-between gap-2">
            <DocumentPicker value={scope} onChange={setScope} />
            <Button loading={run.isPending} disabled={!instruction.trim()} icon={<Play className="h-4 w-4" />} onClick={() => run.mutate(instruction)}>Run</Button>
          </div>
          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">Try</p>
            <div className="space-y-2">
              {EXAMPLES.map((ex) => (
                <button key={ex} onClick={() => setInstruction(ex)} className="w-full rounded-xl bg-slate-50 px-3 py-2.5 text-left text-sm text-slate-600 ring-1 ring-transparent transition hover:bg-indigo-50 hover:text-indigo-700 hover:ring-indigo-200 dark:bg-slate-800/50 dark:text-slate-300 dark:hover:bg-indigo-500/10 dark:hover:text-indigo-200">
                  {ex}
                </button>
              ))}
            </div>
          </div>
          <div className="rounded-xl bg-slate-50 p-3 text-xs text-slate-500 dark:bg-slate-800/40 dark:text-slate-400">
            <p className="mb-2 font-semibold text-slate-600 dark:text-slate-300">Available tools</p>
            <div className="flex flex-wrap gap-1.5">
              {Object.values(TOOL_META).map(({ icon: Icon, label, color }) => (
                <span key={label} className="inline-flex items-center gap-1.5 rounded-full bg-white px-2 py-1 ring-1 ring-slate-200 dark:bg-slate-900 dark:ring-slate-700">
                  <span className={cn("flex h-4 w-4 items-center justify-center rounded-full text-white", color)}><Icon className="h-2.5 w-2.5" /></span>
                  {label}
                </span>
              ))}
            </div>
          </div>
        </div>
      </Card>

      <div className="space-y-6">
        {run.isPending ? (
          <Card className="p-8"><ThinkingDots label="Planning and calling tools… multi-step tasks can take up to a minute" /></Card>
        ) : run.isError ? (
          <Alert tone="error" title="Agent run failed">{errorMessage(run.error)}</Alert>
        ) : result ? (
          <>
            <Card className="overflow-hidden">
              <div className="bg-brand px-5 py-4 text-white">
                <div className="flex items-center gap-2">
                  <Sparkles className="h-4 w-4" />
                  <h3 className="font-semibold">Result</h3>
                  <span className="ml-auto flex items-center gap-1 text-xs text-indigo-100"><Timer className="h-3.5 w-3.5" />{ms(result.latency_ms)} · {result.steps.length} tool calls</span>
                </div>
              </div>
              <div className="relative p-5">
                <CopyButton text={result.output} className="absolute right-3 top-3" />
                <Markdown className="pr-8">{result.output || "_No output_"}</Markdown>
              </div>
            </Card>
            <Card>
              <CardHeader title="Execution trace" description="Every tool the agent used, in order" icon={<ListChecks className="h-4 w-4" />} />
              {result.steps.length ? (
                <ol className="relative space-y-6 p-5 before:absolute before:bottom-8 before:left-[2.375rem] before:top-8 before:w-px before:bg-slate-200 dark:before:bg-slate-800">
                  {result.steps.map((s, i) => <Step key={i} step={s} index={i} />)}
                </ol>
              ) : (
                <p className="p-5 text-sm text-slate-500">The agent answered without calling any tools.</p>
              )}
            </Card>
          </>
        ) : (
          <Card>
            <EmptyState icon={<Bot className="h-6 w-6" />} title="Automate multi-step document work" description="The agent can list documents, search, answer, extract JSON and summarise — and shows every step it took, so results stay auditable." />
          </Card>
        )}
      </div>
    </div>
  );
}
