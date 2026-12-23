import { useQueryClient } from "@tanstack/react-query";
import { BookOpen, KeyRound, Moon, Server, Sun, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card, CardHeader } from "../components/ui/Card";
import { Alert } from "../components/ui/Feedback";
import { Input, Label, Switch } from "../components/ui/Form";
import { api, errorMessage, getApiKey, setApiKey } from "../lib/api";
import { useHealth, useTheme } from "../lib/hooks";

export default function SettingsPage() {
  const qc = useQueryClient();
  const { data: health, error, refetch, isFetching } = useHealth();
  const { dark, toggle } = useTheme();
  const [key, setKey] = useState(getApiKey());

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6 animate-fade-in lg:grid-cols-2">
      <Card>
        <CardHeader title="API connection" description="Status of the backend this UI talks to" icon={<Server className="h-4 w-4" />} actions={<Button size="sm" variant="secondary" loading={isFetching} onClick={() => refetch()}>Test</Button>} />
        <div className="space-y-3 p-5 text-sm">
          {error ? (
            <Alert tone="error" title="API unreachable">{errorMessage(error)}</Alert>
          ) : (
            health &&
            Object.entries(health).map(([k, v]) => (
              <div key={k} className="flex items-center justify-between">
                <span className="text-slate-500 dark:text-slate-400">{k.replace(/_/g, " ")}</span>
                {k === "status" ? <Badge tone="green">{v}</Badge> : <code className="rounded-lg bg-slate-100 px-2 py-0.5 font-mono text-xs dark:bg-slate-800">{v}</code>}
              </div>
            ))
          )}
          <a href="/docs" target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1.5 font-medium text-indigo-600 hover:underline dark:text-indigo-400">
            <BookOpen className="h-4 w-4" /> Open interactive API docs (Swagger)
          </a>
        </div>
      </Card>

      <Card>
        <CardHeader title="API key" description="Only needed when the server sets API_KEY" icon={<KeyRound className="h-4 w-4" />} />
        <div className="space-y-4 p-5">
          <div>
            <Label hint="stored in this browser only">X-API-Key</Label>
            <Input type="password" value={key} onChange={(e) => setKey(e.target.value)} placeholder="Leave empty if the API is open" autoComplete="off" />
          </div>
          <div className="flex gap-2">
            <Button
              onClick={() => {
                setApiKey(key.trim());
                qc.invalidateQueries();
                toast.success(key.trim() ? "API key saved" : "API key cleared");
              }}
            >
              Save
            </Button>
            <Button variant="ghost" onClick={() => { setKey(""); setApiKey(""); qc.invalidateQueries(); toast.success("API key cleared"); }}>Clear</Button>
          </div>
        </div>
      </Card>

      <Card>
        <CardHeader title="Appearance" icon={dark ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />} />
        <div className="p-5"><Switch checked={dark} onChange={toggle} label="Dark mode" description="Saved for this browser" /></div>
      </Card>

      <Card>
        <CardHeader title="Data" description="Chat history is stored on the server with your documents" icon={<Trash2 className="h-4 w-4" />} />
        <div className="space-y-3 p-5 text-sm text-slate-500 dark:text-slate-400">
          <p>Purging the database (<code className="font-mono text-xs">./stop.sh --purge</code>) also clears the history; this page refreshes automatically.</p>
          <Button
            variant="secondary"
            icon={<Trash2 className="h-4 w-4" />}
            onClick={async () => {
              try {
                const { deleted } = await api.clearHistory();
                qc.invalidateQueries({ queryKey: ["history"] });
                toast.success(`Cleared ${deleted} saved question${deleted === 1 ? "" : "s"}`);
              } catch (e) {
                toast.error("Could not clear history", { description: errorMessage(e) });
              }
            }}
          >
            Clear chat history
          </Button>
        </div>
      </Card>
    </div>
  );
}
