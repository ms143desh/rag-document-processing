import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { cn } from "../../lib/utils";

const CITE = /\[(S\d+)\]/g;

/** Renders Markdown; `[S1]` markers become clickable citation chips when `onCite` is given. */
export function Markdown({ children, onCite, activeCite, className }: { children: string; onCite?: (id: string) => void; activeCite?: string | null; className?: string }) {
  const text = onCite ? children.replace(CITE, (_, id) => `[${id}](#cite-${id})`) : children;
  return (
    <div className={cn("md", className)}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          table: ({ children }) => (
            <div className="table-wrap">
              <table>{children}</table>
            </div>
          ),
          a: ({ href, children }) => {
            if (href?.startsWith("#cite-") && onCite) {
              const id = href.slice(6);
              return (
                <button
                  type="button"
                  onClick={() => onCite(id)}
                  className={cn(
                    "mx-0.5 inline-flex -translate-y-px items-center rounded-md px-1.5 py-px align-middle text-[0.7rem] font-semibold no-underline ring-1 ring-inset transition",
                    activeCite === id
                      ? "bg-indigo-600 text-white ring-indigo-600"
                      : "bg-indigo-50 text-indigo-700 ring-indigo-200 hover:bg-indigo-100 dark:bg-indigo-500/15 dark:text-indigo-300 dark:ring-indigo-500/30",
                  )}
                >
                  {id}
                </button>
              );
            }
            return (
              <a href={href} target="_blank" rel="noreferrer">
                {children}
              </a>
            );
          },
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}
