import {
  API_BASE,
  authFetch,
  clearAuthSession,
  getAccessToken,
  getRefreshToken,
  saveAuthSession,
  saveStoredUser,
} from "./auth";
import type {
  AdminOverviewData,
  AuthTokenResponse,
  CalculationResult,
  ChatResponse,
  CitationItem,
  DetailedFeedbackItem,
  DocumentInspection,
  DocumentParentChunk,
  FailoverEvent,
  IndexedDocument,
  IngestSummary,
  KnowledgeGraphData,
  LLMProvider,
  PipelineStepLog,
  ProviderPreset,
  ProviderTestResult,
  ProviderType,
  RagMode,
  UnansweredItem,
  UserProfile,
  UserRole,
} from "./types";

export { API_BASE };

function adminHeaders(token?: string, isJson = true): Record<string, string> {
  const headers: Record<string, string> = {};
  if (isJson) headers["Content-Type"] = "application/json";
  const bearer = token || getAccessToken();
  if (bearer) {
    headers["Authorization"] = `Bearer ${bearer}`;
  }
  return headers;
}

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      msg = err.detail || JSON.stringify(err);
    } catch {
      msg = await res.text();
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

// ============================================================================
// Authentication (Email + Phone + Password, JWT 30m Access / 7d Refresh, Avatar)
// ============================================================================
export async function registerAccount(payload: {
  full_name: string;
  email: string;
  phone: string;
  password: string;
}): Promise<AuthTokenResponse> {
  const res = await fetch(`${API_BASE}/api/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await handleJson<AuthTokenResponse>(res);
  saveAuthSession(data);
  return data;
}

export async function loginAccount(payload: {
  email: string;
  password: string;
}): Promise<AuthTokenResponse> {
  const res = await fetch(`${API_BASE}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await handleJson<AuthTokenResponse>(res);
  saveAuthSession(data);
  return data;
}

export async function logoutAccount(): Promise<void> {
  const rt = getRefreshToken();
  clearAuthSession();
  if (rt) {
    try {
      await fetch(`${API_BASE}/api/auth/logout`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: rt }),
      });
    } catch {
      // Non-blocking
    }
  }
}

export async function fetchCurrentUser(): Promise<UserProfile | null> {
  if (!getAccessToken() && !getRefreshToken()) return null;
  try {
    const res = await authFetch("/api/auth/me", { cache: "no-store" });
    if (!res.ok) return null;
    const user = (await res.json()) as UserProfile;
    saveStoredUser(user);
    return user;
  } catch {
    return null;
  }
}

export async function updateMyProfile(payload: {
  full_name?: string;
  phone?: string;
}): Promise<UserProfile> {
  const res = await authFetch("/api/auth/me", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const user = await handleJson<UserProfile>(res);
  saveStoredUser(user);
  return user;
}

export async function uploadMyAvatar(file: File): Promise<{
  ok: boolean;
  storage_backend: string;
  avatar_url: string;
  user: UserProfile;
}> {
  const fd = new FormData();
  fd.append("file", file);
  const res = await authFetch("/api/auth/avatar", {
    method: "POST",
    body: fd,
  });
  const data = await handleJson<{
    ok: boolean;
    storage_backend: string;
    avatar_url: string;
    user: UserProfile;
  }>(res);
  saveStoredUser(data.user);
  return data;
}

export async function fetchMyChatHistory(): Promise<
  Array<{
    id: string;
    question: string;
    route: string;
    answer: string;
    model_name: string;
    ttft_ms: number;
    created_at: string;
  }>
> {
  const res = await authFetch("/api/auth/my-history", { cache: "no-store" });
  const data = await handleJson<{ items: Array<Record<string, unknown>> }>(res);
  return data.items as Array<{
    id: string;
    question: string;
    route: string;
    answer: string;
    model_name: string;
    ttft_ms: number;
    created_at: string;
  }>;
}

export interface PersistedChatTurn {
  chat_log_id: string;
  question: string;
  rewritten_question: string;
  route: "single_hop" | "multi_hop" | "out_of_scope";
  sub_queries: string[];
  answer: string;
  citations: CitationItem[];
  calculations: CalculationResult[];
  provider_name: string;
  model_name: string;
  ttft_ms: number;
  total_latency_ms: number;
  cache_hit: boolean;
  rating?: 1 | -1 | null;
  created_at: string;
}

export interface PersistedChatSession {
  session_id: string;
  title: string;
  updated_at: string;
  turns: PersistedChatTurn[];
}

export async function fetchMyChatSessions(limit = 150): Promise<PersistedChatSession[]> {
  const res = await authFetch(`/api/auth/my-sessions?limit=${limit}`, { cache: "no-store" });
  const data = await handleJson<{ sessions: PersistedChatSession[] }>(res);
  return data.sessions ?? [];
}

export async function deleteMyChatSession(sessionId: string): Promise<{
  ok: boolean;
  session_id: string;
  deleted_count: number;
}> {
  const res = await authFetch(`/api/auth/my-sessions/${encodeURIComponent(sessionId)}`, {
    method: "DELETE",
  });
  return handleJson(res);
}

// ============================================================================
// Public Chat SSE, Models & Document Library
// ============================================================================
export async function fetchPublicModels(): Promise<{
  active_count: number;
  total_configured: number;
  chain: Array<{
    id: string;
    name: string;
    provider_type: string;
    model_name: string;
    priority: number;
    status: string;
    is_enabled: boolean;
  }>;
}> {
  const res = await fetch(`${API_BASE}/api/public/models`, { cache: "no-store" });
  return handleJson(res);
}

export interface PublicLibrarySource {
  id: string;
  doc_id: string;
  title: string;
  category: string;
  doc_type: string;
  academicYear?: string | null;
  section?: string | null;
  page?: number | null;
  excerpt: string;
  url?: string | null;
}

export async function fetchPublicDocuments(category = "all"): Promise<PublicLibrarySource[]> {
  const q = category && category !== "all" ? `?category=${encodeURIComponent(category)}` : "";
  const res = await fetch(`${API_BASE}/api/public/documents${q}`, { cache: "no-store" });
  const data = await handleJson<{ count: number; sources: PublicLibrarySource[] }>(res);
  return data.sources;
}

export async function streamChat(params: {
  question: string;
  session_id: string;
  history: Array<{ role: "user" | "assistant"; content: string }>;
  rag_mode: RagMode;
  use_cache?: boolean;
  onStep: (step: PipelineStepLog) => void;
  onModelInfo: (info: {
    provider_name: string;
    model_name: string;
    failover_triggered: boolean;
  }) => void;
  onToken: (text: string) => void;
  onDone: (resp: ChatResponse) => void;
  signal?: AbortSignal;
}): Promise<void> {
  const res = await authFetch("/api/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question: params.question,
      session_id: params.session_id,
      history: params.history,
      rag_mode: params.rag_mode,
      use_cache: params.use_cache ?? true,
    }),
    signal: params.signal,
  });

  if (!res.ok || !res.body) {
    throw new Error(`Không thể kết nối máy chủ AI (HTTP ${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  const processBlock = (block: string) => {
    const lines = block.split("\n");
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of lines) {
      if (line.startsWith("event:")) eventName = line.slice(6).trim();
      else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
    }
    if (!dataLines.length) return;
    try {
      const parsed = JSON.parse(dataLines.join("\n"));
      if (eventName === "step") params.onStep(parsed as PipelineStepLog);
      else if (eventName === "model_info") params.onModelInfo(parsed);
      else if (eventName === "token") params.onToken(String(parsed.text ?? ""));
      else if (eventName === "done") params.onDone(parsed as ChatResponse);
    } catch {
      // Ignore partial frame
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";
    for (const part of parts) {
      if (part.trim()) processBlock(part);
    }
  }
  if (buffer.trim()) processBlock(buffer);
}

export async function submitFeedback(payload: {
  chat_log_id: string;
  session_id: string;
  rating: 1 | -1;
  comment?: string;
}): Promise<void> {
  const res = await authFetch("/api/feedback", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  await handleJson(res);
}

// ============================================================================
// Admin APIs (RBAC: strictly requires JWT role == 'admin')
// ============================================================================
export async function fetchProviderPresets(token?: string): Promise<ProviderPreset[]> {
  const res = await authFetch("/api/admin/providers/presets", { headers: adminHeaders(token) });
  const data = await handleJson<{ presets: ProviderPreset[] }>(res);
  return data.presets;
}

export async function fetchProviders(token?: string): Promise<LLMProvider[]> {
  const res = await authFetch("/api/admin/providers", {
    headers: adminHeaders(token),
    cache: "no-store",
  });
  return handleJson(res);
}

export async function createProvider(
  token: string,
  payload: {
    name: string;
    provider_type: ProviderType;
    base_url?: string;
    model_name: string;
    api_key: string;
    priority: number;
    is_enabled: boolean;
    timeout_seconds: number;
  }
): Promise<LLMProvider> {
  const res = await authFetch("/api/admin/providers", {
    method: "POST",
    headers: adminHeaders(token),
    body: JSON.stringify(payload),
  });
  return handleJson(res);
}

export async function updateProvider(
  token: string,
  id: string,
  payload: Partial<{
    name: string;
    provider_type: ProviderType;
    base_url: string;
    model_name: string;
    api_key: string;
    priority: number;
    is_enabled: boolean;
    timeout_seconds: number;
  }>
): Promise<LLMProvider> {
  const res = await authFetch(`/api/admin/providers/${id}`, {
    method: "PATCH",
    headers: adminHeaders(token),
    body: JSON.stringify(payload),
  });
  return handleJson(res);
}

export async function deleteProvider(token: string, id: string): Promise<void> {
  const res = await authFetch(`/api/admin/providers/${id}`, {
    method: "DELETE",
    headers: adminHeaders(token),
  });
  await handleJson(res);
}

export async function reorderProviders(
  token: string,
  items: Array<{ id: string; priority: number }>
): Promise<LLMProvider[]> {
  const res = await authFetch("/api/admin/providers/reorder", {
    method: "POST",
    headers: adminHeaders(token),
    body: JSON.stringify(items),
  });
  return handleJson(res);
}

export async function testProvider(token: string, id: string): Promise<ProviderTestResult> {
  const res = await authFetch(`/api/admin/providers/${id}/test`, {
    method: "POST",
    headers: adminHeaders(token),
  });
  return handleJson(res);
}

export async function resetProvider(token: string, id: string): Promise<LLMProvider> {
  const res = await authFetch(`/api/admin/providers/${id}/reset`, {
    method: "POST",
    headers: adminHeaders(token),
  });
  return handleJson(res);
}

export async function fetchFailoverEvents(token?: string): Promise<FailoverEvent[]> {
  const res = await authFetch("/api/admin/providers/failover-events?limit=40", {
    headers: adminHeaders(token),
    cache: "no-store",
  });
  return handleJson(res);
}

// --- Admin Documents (List, Upload, Replace, Reindex, Delete) ---
export async function fetchDocuments(token?: string): Promise<IndexedDocument[]> {
  const res = await authFetch("/api/admin/documents", {
    headers: adminHeaders(token),
    cache: "no-store",
  });
  return handleJson(res);
}

export async function inspectDocument(
  token: string,
  file: File
): Promise<DocumentInspection> {
  const fd = new FormData();
  fd.append("file", file);
  const res = await authFetch("/api/admin/documents/inspect", {
    method: "POST",
    headers: adminHeaders(token, false),
    body: fd,
  });
  return handleJson(res);
}

export async function uploadDocument(
  token: string,
  formData: FormData
): Promise<IngestSummary> {
  const res = await authFetch("/api/admin/documents/upload", {
    method: "POST",
    headers: adminHeaders(token, false),
    body: formData,
  });
  return handleJson(res);
}

export async function replaceDocument(
  token: string,
  docId: string,
  formData: FormData
): Promise<IngestSummary> {
  const res = await authFetch(`/api/admin/documents/${encodeURIComponent(docId)}/replace`, {
    method: "POST",
    headers: adminHeaders(token, false),
    body: formData,
  });
  return handleJson(res);
}

export async function reindexDocuments(
  token: string,
  force = false
): Promise<IngestSummary> {
  const res = await authFetch(`/api/admin/documents/reindex?force=${force}`, {
    method: "POST",
    headers: adminHeaders(token),
  });
  return handleJson(res);
}

export async function deleteDocument(token: string, docId: string): Promise<void> {
  const res = await authFetch(`/api/admin/documents/${encodeURIComponent(docId)}`, {
    method: "DELETE",
    headers: adminHeaders(token),
  });
  await handleJson(res);
}

export async function fetchDocumentChunks(
  token: string,
  docId: string
): Promise<{ doc_id: string; count: number; parent_chunks: DocumentParentChunk[] }> {
  const res = await authFetch(`/api/admin/documents/${encodeURIComponent(docId)}/chunks`, {
    headers: adminHeaders(token),
    cache: "no-store",
  });
  return handleJson(res);
}

// --- Admin Users & RBAC ---
export async function fetchAdminUsers(token?: string): Promise<UserProfile[]> {
  const res = await authFetch("/api/admin/users", {
    headers: adminHeaders(token),
    cache: "no-store",
  });
  return handleJson(res);
}

export async function createAdminUser(
  token: string,
  payload: {
    full_name: string;
    email: string;
    phone: string;
    password: string;
    role: UserRole;
  }
): Promise<UserProfile> {
  const res = await authFetch("/api/admin/users", {
    method: "POST",
    headers: adminHeaders(token),
    body: JSON.stringify(payload),
  });
  return handleJson(res);
}

export async function updateAdminUser(
  token: string,
  userId: string,
  payload: { role?: UserRole; is_active?: boolean }
): Promise<UserProfile> {
  const res = await authFetch(`/api/admin/users/${encodeURIComponent(userId)}`, {
    method: "PATCH",
    headers: adminHeaders(token),
    body: JSON.stringify(payload),
  });
  return handleJson(res);
}

export async function deleteAdminUser(token: string, userId: string): Promise<void> {
  const res = await authFetch(`/api/admin/users/${encodeURIComponent(userId)}`, {
    method: "DELETE",
    headers: adminHeaders(token),
  });
  await handleJson(res);
}

// --- Admin Detailed Feedback & Unanswered Questions ---
export async function fetchDetailedFeedback(
  token?: string,
  rating?: 1 | -1
): Promise<{ count: number; items: DetailedFeedbackItem[] }> {
  const q = rating ? `?rating=${rating}` : "";
  const res = await authFetch(`/api/admin/analytics/feedback${q}`, {
    headers: adminHeaders(token),
    cache: "no-store",
  });
  return handleJson(res);
}

export async function fetchUnansweredQuestions(
  token?: string,
  statusFilter?: "unresolved" | "resolved"
): Promise<{
  stats: { total: number; unresolved: number; resolved: number };
  items: UnansweredItem[];
}> {
  const q = statusFilter ? `?status_filter=${statusFilter}` : "";
  const res = await authFetch(`/api/admin/analytics/unanswered${q}`, {
    headers: adminHeaders(token),
    cache: "no-store",
  });
  return handleJson(res);
}

export async function updateUnansweredStatus(
  token: string,
  itemId: number,
  payload: { status: "unresolved" | "resolved"; admin_note?: string }
): Promise<UnansweredItem> {
  const res = await authFetch(`/api/admin/analytics/unanswered/${itemId}`, {
    method: "PATCH",
    headers: adminHeaders(token),
    body: JSON.stringify(payload),
  });
  return handleJson(res);
}

// --- Graph & Analytics ---
export async function fetchKnowledgeGraph(search = ""): Promise<KnowledgeGraphData> {
  const res = await fetch(`${API_BASE}/api/graph?search=${encodeURIComponent(search)}`, {
    cache: "no-store",
  });
  return handleJson(res);
}

export async function previewGraphTraversal(query: string): Promise<{
  query: string;
  matched_entities: string[];
  paths: string[];
  linked_parent_chunks: Array<{
    parent_id: string;
    doc_id: string;
    doc_title: string;
    section_hierarchy: string;
    page_number: number;
    score: number;
  }>;
}> {
  const res = await fetch(`${API_BASE}/api/graph/traverse?query=${encodeURIComponent(query)}`);
  return handleJson(res);
}

export async function fetchAnalyticsOverview(token?: string): Promise<AdminOverviewData> {
  const res = await authFetch("/api/admin/analytics/overview", {
    headers: adminHeaders(token),
    cache: "no-store",
  });
  return handleJson(res);
}
