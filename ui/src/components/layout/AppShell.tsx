import {
  Bot,
  BrainCircuit,
  FileSearch,
  FileStack,
  LayoutDashboard,
  Menu,
  MessageSquareText,
  Moon,
  ScanText,
  Settings,
  Sun,
  X,
} from "lucide-react";
import { useCallback, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { toast } from "sonner";
import { useDataStoreSync, useDocuments, useHealth, useTheme } from "../../lib/hooks";
import { cn } from "../../lib/utils";

export const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, description: "Overview of your knowledge base" },
  { to: "/documents", label: "Documents", icon: FileStack, description: "Upload, organise and maintain documents" },
  { to: "/ask", label: "Ask", icon: MessageSquareText, description: "Grounded answers with citations" },
  { to: "/search", label: "Search", icon: FileSearch, description: "Hybrid semantic + keyword retrieval explorer" },
  { to: "/extract", label: "Extract", icon: ScanText, description: "Turn documents into structured JSON" },
  { to: "/agent", label: "Agent", icon: Bot, description: "Multi-step workflows with tools" },
  { to: "/settings", label: "Settings", icon: Settings, description: "Connection and preferences" },
];

function Brand() {
  return (
    <div className="flex items-center gap-3 px-2">
      <div className="relative">
        <div className="absolute inset-0 rounded-xl bg-brand opacity-50 blur-md" />
        <div className="relative flex h-10 w-10 items-center justify-center rounded-xl bg-brand text-white shadow-lg">
          <BrainCircuit className="h-5 w-5" />
        </div>
      </div>
      <div>
        <p className="text-base font-bold tracking-tight text-white">DocuMind</p>
        <p className="text-[0.7rem] font-medium uppercase tracking-widest text-indigo-300/80">RAG Studio</p>
      </div>
    </div>
  );
}

function HealthPill() {
  const { data, isError, isLoading } = useHealth();
  const ok = !!data && !isError;
  return (
    <div className="rounded-2xl bg-white/5 p-3 ring-1 ring-white/10">
      <div className="flex items-center gap-2 text-xs font-medium text-slate-300">
        <span className="relative flex h-2 w-2">
          {ok && <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />}
          <span className={cn("relative inline-flex h-2 w-2 rounded-full", isLoading ? "bg-slate-400" : ok ? "bg-emerald-400" : "bg-rose-500")} />
        </span>
        {isLoading ? "Connecting…" : ok ? "API online" : "API unreachable"}
      </div>
      {data && (
        <dl className="mt-2.5 space-y-1 text-[0.7rem] text-slate-400">
          <div className="flex justify-between gap-2"><dt>LLM</dt><dd className="truncate text-slate-200">{data.llm_model}</dd></div>
          <div className="flex justify-between gap-2"><dt>Vector DB</dt><dd className="text-slate-200">{data.vector_store}</dd></div>
          <div className="flex justify-between gap-2"><dt>Retrieval</dt><dd className="text-slate-200">{data.retrieval_mode}{data.reranker !== "none" ? " + rerank" : ""}</dd></div>
        </dl>
      )}
    </div>
  );
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { data: docs } = useDocuments();
  return (
    <div className="flex h-full flex-col gap-6 bg-slate-950 px-4 py-6">
      <Brand />
      <nav className="flex-1 space-y-1">
        {NAV.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                "group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition",
                isActive ? "bg-white/10 text-white" : "text-slate-400 hover:bg-white/5 hover:text-white",
              )
            }
          >
            {({ isActive }) => (
              <>
                {isActive && <span className="absolute left-0 top-1/2 h-5 w-1 -translate-y-1/2 rounded-r-full bg-brand" />}
                <Icon className={cn("h-[18px] w-[18px]", isActive ? "text-indigo-300" : "text-slate-500 group-hover:text-slate-300")} />
                {label}
                {to === "/documents" && docs && (
                  <span className="ml-auto rounded-full bg-white/10 px-2 py-0.5 text-[0.65rem] text-slate-300">{docs.length}</span>
                )}
              </>
            )}
          </NavLink>
        ))}
      </nav>
      <HealthPill />
    </div>
  );
}

export function AppShell() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { data: health } = useHealth();
  const [resetKey, setResetKey] = useState(0);
  const onReset = useCallback(() => {
    setResetKey((k) => k + 1); // remount pages so no in-memory results from the old data survive
    toast.info("The database was reset", { description: "Documents, history and results have been refreshed." });
  }, []);
  useDataStoreSync(health?.data_id, onReset);
  const { dark, toggle } = useTheme();
  const location = useLocation();
  const current = NAV.find((n) => (n.to === "/" ? location.pathname === "/" : location.pathname.startsWith(n.to))) ?? NAV[0];

  return (
    <div className="min-h-screen">
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-64 lg:block">
        <Sidebar />
      </aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-slate-950/60 animate-fade-in" onClick={() => setMobileOpen(false)} />
          <div className="relative h-full w-72 animate-slide-up">
            <Sidebar onNavigate={() => setMobileOpen(false)} />
            <button onClick={() => setMobileOpen(false)} className="absolute right-3 top-6 rounded-lg p-1.5 text-slate-400 hover:bg-white/10" aria-label="Close menu">
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>
      )}

      <div className="lg:pl-64">
        <header className="sticky top-0 z-30 border-b border-slate-200/70 bg-slate-50/80 backdrop-blur-xl dark:border-slate-800/70 dark:bg-slate-950/70">
          <div className="mx-auto flex h-16 max-w-7xl items-center gap-3 px-4 sm:px-6 lg:px-8">
            <button onClick={() => setMobileOpen(true)} className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 lg:hidden" aria-label="Open menu">
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <h1 className="truncate text-lg font-semibold text-slate-900 dark:text-white">{current.label}</h1>
              <p className="hidden truncate text-xs text-slate-500 sm:block dark:text-slate-400">{current.description}</p>
            </div>
            <div className="ml-auto flex items-center gap-1">
              <a href="/docs" target="_blank" rel="noreferrer" className="hidden rounded-lg px-3 py-2 text-sm font-medium text-slate-500 hover:bg-slate-100 hover:text-slate-900 sm:block dark:hover:bg-slate-800 dark:hover:text-white">
                API docs
              </a>
              <button onClick={toggle} className="rounded-lg p-2 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 dark:hover:bg-slate-800 dark:hover:text-white" aria-label="Toggle theme">
                {dark ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5" />}
              </button>
            </div>
          </div>
        </header>
        <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <Outlet key={resetKey} />
        </main>
      </div>
    </div>
  );
}
