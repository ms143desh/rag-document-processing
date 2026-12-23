export interface Health {
  status: string;
  data_id: string;
  llm_provider: string;
  llm_model: string;
  embedding_provider: string;
  vector_store: string;
  retrieval_mode: string;
  reranker: string;
}

export interface DocumentInfo {
  document_id: string;
  filename: string;
  content_type: string;
  pages: number;
  chunks: number;
  sha256: string;
  created_at: string;
  warnings: string[];
}

export interface SearchHit {
  content: string;
  score: number;
  document_id: string;
  filename: string;
  page: number;
  chunk_id: string;
  section: string;
  chunk_type: string;
  dense_score: number | null;
  keyword_score: number | null;
  rerank_score: number | null;
}

export interface SearchResponse {
  query: string;
  results: SearchHit[];
}

export interface Citation {
  source_id: string;
  document_id: string;
  filename: string;
  page: number;
  quote: string;
  section: string;
  chunk_id: string;
}

export interface QueryResponse {
  question: string;
  answer: string;
  answer_found: boolean;
  confidence: "high" | "medium" | "low";
  citations: Citation[];
  warnings: string[];
  model: string;
  latency_ms: number;
  retrieval_ms: number;
}

export type FieldType = "string" | "number" | "integer" | "boolean" | "date" | "list[string]";

export interface CustomField {
  name: string;
  type: FieldType;
  description: string;
  required: boolean;
}

export type SchemaName = "generic" | "invoice" | "contract" | "custom";

export interface ExtractionResponse {
  document_id: string;
  schema_name: string;
  data: Record<string, unknown>;
  warnings: string[];
  model: string;
  latency_ms: number;
}

export interface SummaryResponse {
  document_id: string;
  filename: string;
  summary: string;
  model: string;
  latency_ms: number;
}

export interface AgentStep {
  tool: string;
  tool_input: Record<string, unknown>;
  output_preview: string;
}

export interface AgentResponse {
  output: string;
  steps: AgentStep[];
  model: string;
  latency_ms: number;
}

export interface HistoryEntry {
  id: string;
  created_at: string;
  question: string;
  document_ids: string[];
  response: QueryResponse;
}
