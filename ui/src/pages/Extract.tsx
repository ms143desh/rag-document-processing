import { useMutation } from "@tanstack/react-query";
import { Braces, CheckCircle2, Download, FileSignature, FileText, Plus, Receipt, ScanText, Sparkles, Trash2, Wand2 } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card, CardHeader } from "../components/ui/Card";
import { Alert, EmptyState, Skeleton, ThinkingDots } from "../components/ui/Feedback";
import { Input, Label, Segmented, Select, Textarea } from "../components/ui/Form";
import { CopyButton } from "../components/ui/Misc";
import { api, errorMessage } from "../lib/api";
import { useDocuments } from "../lib/hooks";
import type { CustomField, FieldType, SchemaName } from "../lib/types";
import { cn, downloadJson, humanize, ms } from "../lib/utils";

const SCHEMAS: { value: SchemaName; title: string; text: string; icon: ReactNode }[] = [
  { value: "generic", title: "Generic", text: "Title, parties, dates, amounts, key points", icon: <FileText className="h-5 w-5" /> },
  { value: "invoice", title: "Invoice", text: "Numbers, dates, vendor, totals, line items", icon: <Receipt className="h-5 w-5" /> },
  { value: "contract", title: "Contract", text: "Parties, term, renewal, termination, law", icon: <FileSignature className="h-5 w-5" /> },
  { value: "custom", title: "Custom", text: "Define exactly the fields you need", icon: <Wand2 className="h-5 w-5" /> },
];
const TYPES: FieldType[] = ["string", "number", "integer", "boolean", "date", "list[string]"];
const DEFAULT_FIELDS: CustomField[] = [
  { name: "owner", type: "string", description: "Person or team that owns the document", required: false },
  { name: "effective_date", type: "date", description: "Date the document takes effect", required: false },
];

function isEmpty(v: unknown) {
  return v === null || v === undefined || v === "" || (Array.isArray(v) && v.length === 0);
}

function Value({ value }: { value: unknown }): ReactNode {
  if (isEmpty(value)) return <span className="text-sm italic text-slate-400">not found</span>;
  if (typeof value === "boolean")
    return <Badge tone={value ? "green" : "slate"}>{value ? "Yes" : "No"}</Badge>;
  if (typeof value === "number") return <span className="font-mono text-sm font-semibold text-slate-900 dark:text-white">{value.toLocaleString()}</span>;
  if (typeof value === "string") return <span className="text-sm text-slate-900 dark:text-white">{value}</span>;
  if (Array.isArray(value)) {
    if (value.every((v) => typeof v !== "object" || v === null))
      return (
        <ul className="space-y-1">
          {value.map((v, i) => (
            <li key={i} className="flex gap-2 text-sm text-slate-800 dark:text-slate-100"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-indigo-500" />{String(v)}</li>
          ))}
        </ul>
      );
    const cols = [...new Set(value.flatMap((v) => Object.keys(v as object)))];
    return (
      <div className="overflow-x-auto rounded-xl ring-1 ring-slate-200 dark:ring-slate-800">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 dark:bg-slate-800/60">
            <tr>{cols.map((c) => <th key={c} className="px-3 py-2 text-left text-xs font-semibold text-slate-600 dark:text-slate-300">{humanize(c)}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {value.map((row, i) => (
              <tr key={i}>{cols.map((c) => <td key={c} className="px-3 py-2">{isEmpty((row as Record<string, unknown>)[c]) ? <span className="text-slate-300">—</span> : String((row as Record<string, unknown>)[c])}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }
  return (
    <dl className="grid gap-2 rounded-xl bg-slate-50 p-3 sm:grid-cols-2 dark:bg-slate-800/40">
      {Object.entries(value as Record<string, unknown>).map(([k, v]) => (
        <div key={k}>
          <dt className="text-[0.7rem] uppercase tracking-wide text-slate-400">{humanize(k)}</dt>
          <dd><Value value={v} /></dd>
        </div>
      ))}
    </dl>
  );
}

function FieldBuilder({ fields, onChange }: { fields: CustomField[]; onChange: (f: CustomField[]) => void }) {
  const update = (i: number, patch: Partial<CustomField>) => onChange(fields.map((f, j) => (j === i ? { ...f, ...patch } : f)));
  return (
    <div className="space-y-3">
      {fields.map((f, i) => (
        <div key={i} className="grid gap-2 rounded-xl bg-slate-50 p-3 animate-slide-up sm:grid-cols-[10rem_8rem_1fr_auto_auto] sm:items-center dark:bg-slate-800/40">
          <Input value={f.name} placeholder="field_name" onChange={(e) => update(i, { name: e.target.value.replace(/[^a-zA-Z0-9_]/g, "_") })} className="font-mono text-xs" />
          <Select value={f.type} onChange={(e) => update(i, { type: e.target.value as FieldType })} className="text-xs">
            {TYPES.map((t) => <option key={t}>{t}</option>)}
          </Select>
          <Input value={f.description} placeholder="What should be extracted?" onChange={(e) => update(i, { description: e.target.value })} className="text-xs" />
          <label className="flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-300">
            <input type="checkbox" checked={f.required} onChange={(e) => update(i, { required: e.target.checked })} className="h-4 w-4 rounded accent-indigo-600" /> required
          </label>
          <Button variant="ghost" size="icon" onClick={() => onChange(fields.filter((_, j) => j !== i))} aria-label="Remove field"><Trash2 className="h-4 w-4" /></Button>
        </div>
      ))}
      <Button variant="outline" size="sm" icon={<Plus className="h-4 w-4" />} onClick={() => onChange([...fields, { name: "", type: "string", description: "", required: false }])}>
        Add field
      </Button>
    </div>
  );
}

export default function ExtractPage() {
  const [params] = useSearchParams();
  const { data: docs = [], isLoading } = useDocuments();
  const [docId, setDocId] = useState(params.get("doc") ?? "");
  const [schema, setSchema] = useState<SchemaName>("generic");
  const [fields, setFields] = useState<CustomField[]>(DEFAULT_FIELDS);
  const [instructions, setInstructions] = useState("");
  const [view, setView] = useState<"fields" | "json">("fields");

  useEffect(() => {
    if (!docId && docs.length) setDocId(docs[0].document_id);
  }, [docs, docId]);
  const filename = docs.find((d) => d.document_id === docId)?.filename.toLowerCase() ?? "";
  useEffect(() => {
    // suggest a schema from the file name when the document changes
    if (filename.includes("invoice")) setSchema("invoice");
    else if (/(agreement|contract)/.test(filename)) setSchema("contract");
  }, [filename]);

  const extract = useMutation({ mutationFn: () => api.extract(docId, schema, fields, instructions) });
  const result = extract.data;
  const doc = docs.find((d) => d.document_id === docId);
  const fieldsValid = schema !== "custom" || (fields.length > 0 && fields.every((f) => f.name && f.description));
  const found = result ? Object.values(result.data).filter((v) => !isEmpty(v)).length : 0;

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6 animate-fade-in xl:grid-cols-[26rem_minmax(0,1fr)]">
      <Card className="h-fit">
        <CardHeader title="Configure extraction" description="Choose a document and the structure you want back" icon={<ScanText className="h-4 w-4" />} />
        <div className="space-y-5 p-5">
          <div>
            <Label>Document</Label>
            {isLoading ? <Skeleton className="h-10" /> : (
              <Select value={docId} onChange={(e) => setDocId(e.target.value)}>
                {docs.length === 0 && <option value="">No documents uploaded</option>}
                {docs.map((d) => <option key={d.document_id} value={d.document_id}>{d.filename}</option>)}
              </Select>
            )}
          </div>
          <div>
            <Label>Schema</Label>
            <div className="grid grid-cols-2 gap-2">
              {SCHEMAS.map((s) => (
                <button
                  key={s.value}
                  type="button"
                  onClick={() => setSchema(s.value)}
                  className={cn(
                    "rounded-2xl p-3 text-left ring-1 transition",
                    schema === s.value
                      ? "bg-indigo-50 ring-2 ring-indigo-500 dark:bg-indigo-500/10"
                      : "ring-slate-200 hover:ring-indigo-300 dark:ring-slate-700 dark:hover:ring-indigo-500/40",
                  )}
                >
                  <div className={cn("mb-2 flex h-8 w-8 items-center justify-center rounded-lg", schema === s.value ? "bg-brand text-white" : "bg-slate-100 text-slate-500 dark:bg-slate-800")}>{s.icon}</div>
                  <p className="text-sm font-semibold text-slate-900 dark:text-white">{s.title}</p>
                  <p className="text-xs leading-snug text-slate-500 dark:text-slate-400">{s.text}</p>
                </button>
              ))}
            </div>
          </div>
          {schema === "custom" && (
            <div>
              <Label hint="snake_case names">Custom fields</Label>
              <FieldBuilder fields={fields} onChange={setFields} />
            </div>
          )}
          <div>
            <Label hint="optional">Extra instructions</Label>
            <Textarea rows={2} value={instructions} onChange={(e) => setInstructions(e.target.value)} placeholder="e.g. Amounts are in EUR unless stated otherwise" />
          </div>
          <Button className="w-full" size="lg" loading={extract.isPending} disabled={!docId || !fieldsValid} icon={<Sparkles className="h-4 w-4" />} onClick={() => extract.mutate()}>
            Extract structured data
          </Button>
        </div>
      </Card>

      <Card className="min-h-[28rem] overflow-hidden">
        <CardHeader
          title={result ? `${humanize(result.schema_name)} extraction` : "Results"}
          description={result ? `${doc?.filename ?? result.document_id} · ${found}/${Object.keys(result.data).length} fields found · ${ms(result.latency_ms)}` : "Validated JSON appears here"}
          icon={<Braces className="h-4 w-4" />}
          actions={
            result && (
              <>
                <Segmented value={view} onChange={setView} options={[{ value: "fields", label: "Fields" }, { value: "json", label: "JSON" }]} />
                <CopyButton text={JSON.stringify(result.data, null, 2)} />
                <Button variant="ghost" size="icon" onClick={() => downloadJson(result.data, `${doc?.filename ?? "extraction"}.${result.schema_name}.json`)} aria-label="Download JSON"><Download className="h-4 w-4" /></Button>
              </>
            )
          }
        />
        <div className="p-5">
          {extract.isPending ? (
            <div className="space-y-4">
              <ThinkingDots label="Reading the document and filling the schema…" />
              {[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-10" />)}
            </div>
          ) : extract.isError ? (
            <Alert tone="error" title="Extraction failed">{errorMessage(extract.error)}</Alert>
          ) : result ? (
            <div className="space-y-4 animate-fade-in">
              {result.warnings.map((w) => <Alert key={w} tone="warning">{w}</Alert>)}
              {view === "json" ? (
                <pre className="max-h-[36rem] overflow-auto rounded-xl bg-slate-950 p-4 font-mono text-xs leading-relaxed text-indigo-100">{JSON.stringify(result.data, null, 2)}</pre>
              ) : (
                <dl className="divide-y divide-slate-100 dark:divide-slate-800">
                  {Object.entries(result.data).map(([k, v]) => (
                    <div key={k} className="grid gap-1 py-3 sm:grid-cols-[12rem_1fr] sm:gap-4">
                      <dt className="flex items-center gap-2 text-sm font-medium text-slate-500 dark:text-slate-400">
                        <span className={cn("h-1.5 w-1.5 rounded-full", isEmpty(v) ? "bg-slate-300 dark:bg-slate-600" : "bg-emerald-500")} />
                        {humanize(k)}
                      </dt>
                      <dd className="min-w-0"><Value value={v} /></dd>
                    </div>
                  ))}
                </dl>
              )}
            </div>
          ) : (
            <EmptyState icon={<Braces className="h-6 w-6" />} title="No extraction yet" description="Values are only taken from the document. Anything missing comes back empty instead of being invented, and dates and totals are validated." />
          )}
        </div>
      </Card>
    </div>
  );
}
