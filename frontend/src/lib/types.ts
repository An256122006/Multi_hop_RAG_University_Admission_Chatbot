export type RagMode = "multihop_graph" | "hybrid_rerank" | "naive_dense";

export interface CitationItem {
  citation_id: string;
  index: number;
  chunk_id: string;
  parent_id: string;
  doc_id: string;
  doc_title: string;
  doc_type: string;
  academic_year: string;
  section_hierarchy: string;
  page_number: number;
  content_type: string;
  source_url: string;
  excerpt: string;
  score: number;
}

export interface PipelineStepLog {
  step: string;
  label: string;
  status: "done" | "skipped" | "fallback";
  detail: string;
  latency_ms: number;
}

export interface FailoverAttempt {
  provider_id: string;
  provider_name: string;
  model_name: string;
  success: boolean;
  latency_ms: number;
  error_type?: string | null;
  error_message?: string | null;
  http_status?: number | null;
}

export interface CalculationResult {
  label: string;
  formula: string;
  payable_credits_hk1: number;
  unit_price_vnd: number;
  tuition_only_vnd: number;
  tuition_only_formatted: string;
  exemption_fee_hk1_only_vnd: number;
  total_with_hk1_exemption_fee: string;
  exemption_fee_all_courses_vnd: number;
  total_with_all_exemption_fees: string;
  exempt_courses: string[];
  total_exempt_credits_program: number;
  savings_program_tuition: string;
}

export interface ChatResponse {
  chat_log_id: string;
  session_id: string;
  question: string;
  rewritten_question: string;
  route: "single_hop" | "multi_hop" | "out_of_scope";
  sub_queries: string[];
  answer: string;
  citations: CitationItem[];
  calculations: CalculationResult[];
  graph_paths: string[];
  pipeline_steps: PipelineStepLog[];
  provider_id?: string | null;
  provider_name: string;
  model_name: string;
  failover_triggered: boolean;
  failover_attempts: FailoverAttempt[];
  cache_hit: boolean;
  ttft_ms: number;
  total_latency_ms: number;
  prompt_version: string;
}

export interface ChatMessageUI {
  id: string;
  role: "user" | "assistant";
  content: string;
  isStreaming?: boolean;
  response?: ChatResponse;
  liveSteps?: PipelineStepLog[];
  liveModelInfo?: {
    provider_name: string;
    model_name: string;
    failover_triggered: boolean;
  };
  feedback?: 1 | -1 | null;
}

export type ProviderType = "openrouter" | "groq" | "gemini" | "openai" | "ollama" | "custom";

export interface LLMProvider {
  id: string;
  name: string;
  provider_type: ProviderType;
  base_url: string;
  model_name: string;
  api_key_masked: string;
  priority: number;
  is_enabled: boolean;
  timeout_seconds: number;
  status: "healthy" | "cooldown" | "invalid" | "disabled";
  cooldown_until?: string | null;
  consecutive_failures: number;
  total_requests: number;
  total_successes: number;
  total_failures: number;
  avg_latency_ms: number;
  last_error?: string | null;
  last_used_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProviderPreset {
  provider_type: ProviderType;
  label: string;
  base_url: string;
  recommended_models: string[];
}

export interface ProviderTestResult {
  provider_id: string;
  provider_name: string;
  model_name: string;
  ok: boolean;
  latency_ms: number;
  response_preview: string;
  error?: string | null;
}

export interface FailoverEvent {
  id: number;
  request_id: string;
  from_provider_id?: string | null;
  from_provider_name?: string | null;
  to_provider_id?: string | null;
  to_provider_name?: string | null;
  error_type: string;
  error_message: string;
  http_status?: number | null;
  created_at: string;
}

export interface IndexedDocument {
  doc_id: string;
  doc_title: string;
  doc_type: string;
  academic_year: string;
  source_path: string;
  source_url?: string | null;
  checksum: string;
  page_count: number;
  parent_chunk_count: number;
  child_chunk_count: number;
  index_status?: string;
  error_message?: string | null;
  indexed_at: string;
}

export interface IngestSummary {
  documents_processed: number;
  documents_skipped: number;
  total_parent_chunks: number;
  total_child_chunks: number;
  graph_nodes: number;
  graph_edges: number;
  elapsed_ms: number;
  doc_id?: string | null;
  page_count?: number;
  extracted_chars?: number;
  ocr_pages?: number;
  ocr_provider?: string | null;
  ocr_model?: string | null;
  doc_parent_chunks?: number;
  doc_child_chunks?: number;
}

export interface DocumentInspection {
  filename: string;
  extension: string;
  file_kind: string;
  page_count: number;
  text_pages: number;
  scan_pages: number;
  native_chars: number;
  ocr_mode: "none" | "optional" | "required";
  needs_ocr: boolean;
  summary: string;
}

export type UserRole = "admin" | "student";

export interface UserProfile {
  id: string;
  email: string;
  phone: string;
  full_name: string;
  role: UserRole;
  avatar_url?: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  access_expires_in: number;
  refresh_expires_in: number;
  user: UserProfile;
}

export interface DetailedFeedbackItem {
  id: number;
  chat_log_id: string;
  session_id: string;
  rating: 1 | -1;
  comment?: string | null;
  user_email?: string | null;
  question?: string | null;
  answer?: string | null;
  route?: string | null;
  model_name?: string | null;
  created_at: string;
}

export interface UnansweredItem {
  id: number;
  chat_log_id?: string | null;
  user_id?: string | null;
  user_email?: string | null;
  question: string;
  reason: "out_of_scope" | "low_confidence" | "negative_feedback" | string;
  status: "unresolved" | "resolved";
  admin_note?: string | null;
  created_at: string;
  resolved_at?: string | null;
}

export interface GraphNode {
  id: string;
  label: string;
  type: string;
  chunk_count: number;
  doc_ids: string[];
  attributes: Record<string, unknown>;
}

export interface GraphEdge {
  source: string;
  target: string;
  relation: string;
  description: string;
  chunk_ids: string[];
}

export interface KnowledgeGraphData {
  stats: {
    node_count: number;
    edge_count: number;
    filtered_nodes: number;
    filtered_edges: number;
  };
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface DocumentParentChunk {
  parent_id: string;
  doc_id: string;
  doc_title?: string;
  section_hierarchy: string;
  page_number: number;
  content_type?: string;
  text: string;
}

export interface AdminOverviewData {
  system: {
    storage_mode?: string;
    vector_store_mode: string;
    vector_chunks: number;
    parent_chunks: number;
    documents_indexed: number;
    graph_nodes: number;
    graph_edges: number;
    providers_total: number;
    providers_healthy: number;
    phoenix_url: string;
    embedding_model: string;
  };
  users: {
    total: number;
    admins: number;
    students: number;
    active: number;
  };
  unanswered: {
    total: number;
    unresolved: number;
    resolved: number;
  };
  traffic: {
    total_chats: number;
    avg_ttft_ms: number;
    avg_total_latency_ms: number;
    total_failovers: number;
    total_cache_hits: number;
    routes: Record<string, number>;
  };
  feedback: {
    total: number;
    thumbs_up: number;
    thumbs_down: number;
  };
  top_unanswered: Array<{
    id: number;
    question: string;
    reason: string;
    user_email?: string | null;
    status: "unresolved" | "resolved";
    created_at: string;
  }>;
  recent_documents: Array<{
    doc_id: string;
    doc_title: string;
    doc_type: string;
    academic_year: string;
    page_count: number;
    parent_chunk_count: number;
    child_chunk_count: number;
    index_status?: string;
    indexed_at: string;
  }>;
  providers_preview: Array<{
    id: string;
    name: string;
    provider_type: string;
    model_name: string;
    priority: number;
    status: string;
    is_enabled: boolean;
  }>;
  recent_chats: Array<{
    id: string;
    question: string;
    route: string;
    provider_name?: string | null;
    model_name?: string | null;
    failover_triggered?: number;
    ttft_ms?: number;
    total_latency_ms?: number;
    cache_hit?: number;
    created_at: string;
  }>;
  clo1_benchmark: Record<string, unknown> | null;
  eval_gate: Record<string, unknown> | null;
}
