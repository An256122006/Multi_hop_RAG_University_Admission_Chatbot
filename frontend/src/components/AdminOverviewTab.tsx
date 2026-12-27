"use client";

import {
  Activity,
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Database,
  ExternalLink,
  GitBranch,
  KeyRound,
  MessageSquare,
  MessageSquareWarning,
  ShieldCheck,
  Sparkles,
  ThumbsUp,
  Timer,
  Users,
} from "lucide-react";
import type { AdminOverviewData } from "@/lib/types";

export type AdminTabKey =
  | "overview"
  | "documents"
  | "providers"
  | "feedback"
  | "users"
  | "graph"
  | "analytics";

interface Props {
  overview: AdminOverviewData | null;
  onNavigate: (tab: AdminTabKey) => void;
}

const ROUTE_META: Array<{ key: string; label: string; color: string; bg: string }> = [
  { key: "single_hop", label: "Tra cứu đơn bước (Single-hop)", color: "#246447", bg: "#e8f3ec" },
  { key: "multi_hop", label: "Suy luận đa chặng (Multi-hop + Graph)", color: "#9a4524", bg: "#fff0dd" },
  { key: "out_of_scope", label: "Từ chối ngoài phạm vi (Abstention)", color: "#345990", bg: "#e7f0fe" },
];

const REASON_TAG: Record<string, { label: string; cls: string }> = {
  out_of_scope: { label: "Ngoài phạm vi", cls: "bg-[#fff4e2] text-[#843e20]" },
  low_confidence: { label: "Thiếu dữ liệu", cls: "bg-[#fff4ee] text-[#8c331f]" },
  negative_feedback: { label: "Chưa hữu ích", cls: "bg-[#ecebfc] text-[#51438e]" },
};

const DOC_TYPE_LABEL: Record<string, string> = {
  admission: "Tuyển sinh",
  curriculum: "CTĐT",
  handbook: "Quy chế / Sổ tay",
  faq: "FAQ / Học vụ",
};

export default function AdminOverviewTab({ overview, onNavigate }: Props) {
  if (!overview) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 6 }).map((_, idx) => (
          <div
            key={idx}
            className="h-32 animate-pulse rounded-[18px] border border-[#e6dfd3] bg-white p-5"
          />
        ))}
      </div>
    );
  }

  const { system, users, unanswered, traffic, feedback } = overview;
  const totalFeedback = feedback.thumbs_up + feedback.thumbs_down;
  const satisfactionPct =
    totalFeedback > 0 ? Math.round((feedback.thumbs_up / totalFeedback) * 100) : 100;

  const totalRoutes = Object.values(traffic.routes || {}).reduce((acc, n) => acc + n, 0);
  const ttftPass = traffic.avg_ttft_ms <= 2500;
  const isFullSupabase = system.storage_mode === "supabase_cloud";

  return (
    <div className="space-y-6">
      {!isFullSupabase && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-[16px] border border-[#e6c099] bg-[#fff4e2] px-4 py-3 text-xs text-[#843e20]">
          <div>
            <strong>Chế độ dự phòng Local:</strong> Hãy dán{" "}
            <code className="rounded bg-white px-1.5 py-0.5 font-mono font-bold text-[#222c3d]">
              SUPABASE_SERVICE_ROLE_KEY
            </code>{" "}
            (Secret key từ Supabase Dashboard → Project Settings → API) vào file <code>.env</code>{" "}
            và khởi động lại Backend để <strong>100% dữ liệu</strong> ghi trực tiếp lên Supabase Cloud.
          </div>
        </div>
      )}

      {/* Executive 6-Card KPI Grid (Click to drill down) */}
      <section aria-label="Chỉ số tổng quan hệ thống" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {/* 1. Documents & Supabase pgvector */}
        <button
          type="button"
          onClick={() => onNavigate("documents")}
          className="group rounded-[18px] border border-[#e6dfd3] bg-white p-5 text-left transition hover:-translate-y-0.5 hover:border-[#d59e78] hover:shadow-[0_10px_24px_#32230a0d]"
        >
          <div className="flex items-center justify-between">
            <span className="grid size-10 place-items-center rounded-xl bg-[#fff0dd] text-[#9a4524]">
              <Database className="h-5 w-5" />
            </span>
            <span className="inline-flex items-center gap-1 rounded-full bg-[#e8f3ec] px-2.5 py-0.5 text-[11px] font-bold text-[#246447]">
              {system.vector_store_mode === "supabase_pgvector" ? "Supabase Live" : "Hybrid Ready"}
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <div>
              <div className="text-2xl font-extrabold text-[#222c3d]">{system.documents_indexed}</div>
              <div className="text-xs font-semibold text-[#596272]">Văn bản chính thức đã lập chỉ mục</div>
            </div>
            <ArrowRight className="h-4 w-4 text-[#9a4524] opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100" />
          </div>
          <div className="mt-2.5 text-[11px] text-[#596272]">
            <strong className="text-[#222c3d]">{system.parent_chunks}</strong> Parent ·{" "}
            <strong className="text-[#222c3d]">{system.vector_chunks}</strong> Child chunks ·{" "}
            <strong className="text-[#222c3d]">{system.graph_nodes}</strong> nút Graph
          </div>
        </button>

        {/* 2. AI API Keys & Failover Pool */}
        <button
          type="button"
          onClick={() => onNavigate("providers")}
          className="group rounded-[18px] border border-[#e6dfd3] bg-white p-5 text-left transition hover:-translate-y-0.5 hover:border-[#d59e78] hover:shadow-[0_10px_24px_#32230a0d]"
        >
          <div className="flex items-center justify-between">
            <span className="grid size-10 place-items-center rounded-xl bg-[#e7f0fe] text-[#345990]">
              <KeyRound className="h-5 w-5" />
            </span>
            <span
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                system.providers_healthy > 0
                  ? "bg-[#e8f3ec] text-[#246447]"
                  : "bg-[#fff4e2] text-[#843e20]"
              }`}
            >
              {system.providers_healthy > 0 ? "Failover sẵn sàng" : "Fallback trích xuất"}
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <div>
              <div className="text-2xl font-extrabold text-[#222c3d]">
                {system.providers_healthy}
                <span className="text-base font-bold text-[#8c857b]">/{system.providers_total}</span>
              </div>
              <div className="text-xs font-semibold text-[#596272]">AI API Keys đang hoạt động (Chỉ Admin)</div>
            </div>
            <ArrowRight className="h-4 w-4 text-[#9a4524] opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100" />
          </div>
          <div className="mt-2.5 text-[11px] text-[#596272]">
            Số lần tự chuyển đổi failover:{" "}
            <strong className="text-[#9a4524]">{traffic.total_failovers}</strong>
          </div>
        </button>

        {/* 3. Unanswered Questions Queue */}
        <button
          type="button"
          onClick={() => onNavigate("feedback")}
          className={`group rounded-[18px] border p-5 text-left transition hover:-translate-y-0.5 hover:shadow-[0_10px_24px_#32230a0d] ${
            unanswered.unresolved > 0
              ? "border-[#edc1b1] bg-[#fffaf6] hover:border-[#c97654]"
              : "border-[#e6dfd3] bg-white hover:border-[#d59e78]"
          }`}
        >
          <div className="flex items-center justify-between">
            <span className="grid size-10 place-items-center rounded-xl bg-[#fff4ee] text-[#8c331f]">
              <MessageSquareWarning className="h-5 w-5" />
            </span>
            <span
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                unanswered.unresolved > 0
                  ? "bg-[#8c331f] text-white"
                  : "bg-[#e8f3ec] text-[#246447]"
              }`}
            >
              {unanswered.unresolved > 0 ? `${unanswered.unresolved} cần rà soát` : "Đã xử lý hết"}
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <div>
              <div className="text-2xl font-extrabold text-[#222c3d]">{unanswered.unresolved}</div>
              <div className="text-xs font-semibold text-[#596272]">Câu hỏi chưa trả lời được (chờ xử lý)</div>
            </div>
            <ArrowRight className="h-4 w-4 text-[#9a4524] opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100" />
          </div>
          <div className="mt-2.5 text-[11px] text-[#596272]">
            Tổng ghi nhận: <strong>{unanswered.total}</strong> · Đã xử lý:{" "}
            <strong className="text-[#246447]">{unanswered.resolved}</strong>
          </div>
        </button>

        {/* 4. Total Chats & Latency KPI */}
        <button
          type="button"
          onClick={() => onNavigate("analytics")}
          className="group rounded-[18px] border border-[#e6dfd3] bg-white p-5 text-left transition hover:-translate-y-0.5 hover:border-[#d59e78] hover:shadow-[0_10px_24px_#32230a0d]"
        >
          <div className="flex items-center justify-between">
            <span className="grid size-10 place-items-center rounded-xl bg-[#e8f3ec] text-[#246447]">
              <Timer className="h-5 w-5" />
            </span>
            <span
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                ttftPass ? "bg-[#e8f3ec] text-[#246447]" : "bg-[#fff4ee] text-[#8c331f]"
              }`}
            >
              {ttftPass ? "Đạt KPI ≤ 2.5s" : "Cần tối ưu"}
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <div>
              <div className="text-2xl font-extrabold text-[#222c3d]">{traffic.total_chats}</div>
              <div className="text-xs font-semibold text-[#596272]">Tổng lượt hỏi đáp tư vấn 24/7</div>
            </div>
            <ArrowRight className="h-4 w-4 text-[#9a4524] opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100" />
          </div>
          <div className="mt-2.5 text-[11px] text-[#596272]">
            TTFT TB: <strong className="text-[#246447]">{traffic.avg_ttft_ms} ms</strong> · Cache hit:{" "}
            <strong>{traffic.total_cache_hits}</strong>
          </div>
        </button>

        {/* 5. User Satisfaction */}
        <button
          type="button"
          onClick={() => onNavigate("feedback")}
          className="group rounded-[18px] border border-[#e6dfd3] bg-white p-5 text-left transition hover:-translate-y-0.5 hover:border-[#d59e78] hover:shadow-[0_10px_24px_#32230a0d]"
        >
          <div className="flex items-center justify-between">
            <span className="grid size-10 place-items-center rounded-xl bg-[#ecebfc] text-[#51438e]">
              <ThumbsUp className="h-5 w-5" />
            </span>
            <span className="rounded-full bg-[#faf8f4] px-2.5 py-0.5 text-[11px] font-bold text-[#222c3d]">
              {totalFeedback} lượt đánh giá
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <div>
              <div className="text-2xl font-extrabold text-[#222c3d]">
                {totalFeedback > 0 ? `${satisfactionPct}%` : "—"}
              </div>
              <div className="text-xs font-semibold text-[#596272]">Mức độ hài lòng câu trả lời</div>
            </div>
            <ArrowRight className="h-4 w-4 text-[#9a4524] opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100" />
          </div>
          <div className="mt-2.5 flex items-center gap-2 text-[11px] text-[#596272]">
            <span className="font-bold text-[#246447]">👍 {feedback.thumbs_up}</span>
            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-[#f0ebe2]">
              <div
                className="h-full rounded-full bg-[#246447] transition-all"
                style={{ width: `${totalFeedback > 0 ? satisfactionPct : 0}%` }}
              />
            </div>
            <span className="font-bold text-[#8c331f]">👎 {feedback.thumbs_down}</span>
          </div>
        </button>

        {/* 6. Accounts & RBAC */}
        <button
          type="button"
          onClick={() => onNavigate("users")}
          className="group rounded-[18px] border border-[#e6dfd3] bg-white p-5 text-left transition hover:-translate-y-0.5 hover:border-[#d59e78] hover:shadow-[0_10px_24px_#32230a0d]"
        >
          <div className="flex items-center justify-between">
            <span className="grid size-10 place-items-center rounded-xl bg-[#253248] text-[#f4ad79]">
              <Users className="h-5 w-5" />
            </span>
            <span className="rounded-full bg-[#f8ecd5] px-2.5 py-0.5 text-[11px] font-bold text-[#7c431f]">
              RBAC Active
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <div>
              <div className="text-2xl font-extrabold text-[#222c3d]">{users.total}</div>
              <div className="text-xs font-semibold text-[#596272]">Tài khoản đã đăng ký hệ thống</div>
            </div>
            <ArrowRight className="h-4 w-4 text-[#9a4524] opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100" />
          </div>
          <div className="mt-2.5 text-[11px] text-[#596272]">
            <strong className="text-[#222c3d]">{users.admins}</strong> Admin ·{" "}
            <strong className="text-[#345990]">{users.students}</strong> Student ·{" "}
            <strong className="text-[#246447]">{users.active}</strong> hoạt động
          </div>
        </button>
      </section>

      {/* Row 2: Two-column operational workspace */}
      <div className="grid gap-5 lg:grid-cols-12">
        {/* Left Column (7 cols): Unanswered Queue + Route Breakdown */}
        <div className="space-y-5 lg:col-span-7">
          {/* Actionable Unanswered Queue */}
          <div className="overflow-hidden rounded-[18px] border border-[#e6dfd3] bg-white">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ede8e0] bg-[#faf8f4] px-5 py-3.5">
              <h2 className="flex items-center gap-2 text-sm font-extrabold text-[#222c3d]">
                <AlertCircle className="h-4 w-4 text-[#9a4524]" />
                Hàng đợi Câu hỏi chưa trả lời / Cần bổ sung tri thức
              </h2>
              <button
                type="button"
                onClick={() => onNavigate("feedback")}
                className="text-xs font-bold text-[#9a4524] hover:underline"
              >
                Xem toàn bộ →
              </button>
            </div>
            {overview.top_unanswered.length === 0 ? (
              <div className="flex flex-col items-center justify-center px-5 py-8 text-center">
                <CheckCircle2 className="h-7 w-7 text-[#246447]" />
                <p className="mt-2 text-sm font-bold text-[#222c3d]">Không có câu hỏi tồn đọng</p>
                <p className="mt-0.5 text-xs text-[#596272]">
                  Mọi câu hỏi ngoài phạm vi hoặc đánh giá chưa tốt sẽ tự động xuất hiện tại đây.
                </p>
              </div>
            ) : (
              <div className="divide-y divide-[#efebe3]">
                {overview.top_unanswered.map((item) => {
                  const tag = REASON_TAG[item.reason] ?? {
                    label: item.reason,
                    cls: "bg-[#f3f1ec] text-[#596272]",
                  };
                  return (
                    <div
                      key={item.id}
                      className="flex flex-wrap items-start justify-between gap-3 px-5 py-3.5 hover:bg-[#fffaf3]"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="text-xs font-bold text-[#222c3d]">{item.question}</p>
                        <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px]">
                          <span className={`rounded-md px-2 py-0.5 font-semibold ${tag.cls}`}>
                            {tag.label}
                          </span>
                          <span className="text-[#596272]">
                            {item.user_email || "Khách vãng lai"}
                          </span>
                          <span className="text-[#8c857b]">
                            · {new Date(item.created_at).toLocaleString("vi-VN")}
                          </span>
                        </div>
                      </div>
                      <span
                        className={`shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                          item.status === "resolved"
                            ? "bg-[#e8f3ec] text-[#246447]"
                            : "bg-[#fff4ee] text-[#8c331f]"
                        }`}
                      >
                        {item.status === "resolved" ? "Đã xử lý" : "Chưa xử lý"}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Query Routing Distribution */}
          <div className="rounded-[18px] border border-[#e6dfd3] bg-white p-5">
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-extrabold text-[#222c3d]">
                <Activity className="h-4 w-4 text-[#345990]" />
                Phân bố luồng suy luận Multi-hop RAG
              </h2>
              <span className="text-xs font-semibold text-[#596272]">
                {totalRoutes} lượt đã phân loại
              </span>
            </div>
            <div className="mt-4 space-y-3.5">
              {ROUTE_META.map((r) => {
                const count = traffic.routes?.[r.key] ?? 0;
                const pct = totalRoutes > 0 ? Math.round((count / totalRoutes) * 100) : 0;
                return (
                  <div key={r.key}>
                    <div className="mb-1 flex items-center justify-between text-xs">
                      <span className="font-semibold text-[#222c3d]">{r.label}</span>
                      <span className="font-mono font-bold text-[#434e60]">
                        {count} ({pct}%)
                      </span>
                    </div>
                    <div className="h-2.5 overflow-hidden rounded-full bg-[#f3efe7]">
                      <div
                        className="h-full rounded-full transition-all"
                        style={{ width: `${pct}%`, backgroundColor: r.color }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Recent Q&A Activity */}
          <div className="overflow-hidden rounded-[18px] border border-[#e6dfd3] bg-white">
            <div className="flex items-center justify-between border-b border-[#ede8e0] bg-[#faf8f4] px-5 py-3.5">
              <h2 className="flex items-center gap-2 text-sm font-extrabold text-[#222c3d]">
                <MessageSquare className="h-4 w-4 text-[#246447]" />
                Lượt tư vấn gần nhất
              </h2>
              <button
                type="button"
                onClick={() => onNavigate("analytics")}
                className="text-xs font-bold text-[#9a4524] hover:underline"
              >
                Chi tiết KPI →
              </button>
            </div>
            {overview.recent_chats.length === 0 ? (
              <div className="px-5 py-6 text-center text-xs text-[#596272]">
                Chưa có lượt hội thoại nào được ghi nhận.
              </div>
            ) : (
              <div className="divide-y divide-[#efebe3]">
                {overview.recent_chats.slice(0, 5).map((c) => (
                  <div
                    key={c.id}
                    className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 text-xs hover:bg-[#fffaf3]"
                  >
                    <p className="min-w-0 flex-1 truncate font-semibold text-[#222c3d]">
                      {c.question}
                    </p>
                    <div className="flex shrink-0 items-center gap-2 text-[11px]">
                      <span className="rounded bg-[#e7f0fe] px-2 py-0.5 font-mono font-semibold text-[#345990]">
                        {c.route}
                      </span>
                      <span className="font-mono font-semibold text-[#246447]">
                        {Math.round(Number(c.ttft_ms ?? 0))}ms
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right Column (5 cols): Failover Pool + Recent Docs + Infra Health */}
        <div className="space-y-5 lg:col-span-5">
          {/* AI Model Failover Chain Status */}
          <div className="overflow-hidden rounded-[18px] border border-[#e6dfd3] bg-white">
            <div className="flex items-center justify-between border-b border-[#ede8e0] bg-[#faf8f4] px-5 py-3.5">
              <h2 className="flex items-center gap-2 text-sm font-extrabold text-[#222c3d]">
                <ShieldCheck className="h-4 w-4 text-[#246447]" />
                Chuỗi AI API Keys (Failover Pool)
              </h2>
              <button
                type="button"
                onClick={() => onNavigate("providers")}
                className="text-xs font-bold text-[#9a4524] hover:underline"
              >
                Quản lý Key →
              </button>
            </div>
            <div className="space-y-2.5 p-4">
              {overview.providers_preview.length === 0 ? (
                <div className="rounded-xl border border-[#e6c099] bg-[#fff4e2] p-3 text-xs text-[#843e20]">
                  Chưa thêm API Key nào. Hệ thống đang trả lời bằng{" "}
                  <strong>Extractive Grounded Fallback</strong>. Hãy vào mục{" "}
                  <strong>AI Models &amp; API Keys</strong> để nạp key OpenRouter / Groq / Gemini.
                </div>
              ) : (
                overview.providers_preview.map((p) => (
                  <div
                    key={p.id}
                    className="flex items-center justify-between gap-2 rounded-xl border border-[#efebe3] bg-[#faf8f4] px-3.5 py-2.5 text-xs"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="font-mono text-[11px] font-extrabold text-[#9a4524]">
                          P{p.priority}
                        </span>
                        <span className="truncate font-bold text-[#222c3d]">{p.name}</span>
                      </div>
                      <div className="mt-0.5 truncate font-mono text-[11px] text-[#596272]">
                        {p.model_name}
                      </div>
                    </div>
                    <span
                      className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold ${
                        p.is_enabled && p.status === "healthy"
                          ? "bg-[#e8f3ec] text-[#246447]"
                          : p.status === "cooldown"
                            ? "bg-[#fff4e2] text-[#843e20]"
                            : "bg-[#f3f1ec] text-[#596272]"
                      }`}
                    >
                      {!p.is_enabled ? "Tắt" : p.status}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Recently Indexed Documents */}
          <div className="overflow-hidden rounded-[18px] border border-[#e6dfd3] bg-white">
            <div className="flex items-center justify-between border-b border-[#ede8e0] bg-[#faf8f4] px-5 py-3.5">
              <h2 className="flex items-center gap-2 text-sm font-extrabold text-[#222c3d]">
                <Database className="h-4 w-4 text-[#345990]" />
                Văn bản cập nhật gần nhất
              </h2>
              <button
                type="button"
                onClick={() => onNavigate("documents")}
                className="text-xs font-bold text-[#9a4524] hover:underline"
              >
                Kho tài liệu →
              </button>
            </div>
            <div className="divide-y divide-[#efebe3]">
              {overview.recent_documents.map((doc) => (
                <div key={doc.doc_id} className="px-4 py-3 text-xs hover:bg-[#fffaf3]">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="truncate font-bold text-[#222c3d]">{doc.doc_title}</div>
                      <div className="mt-0.5 text-[11px] text-[#596272]">
                        {DOC_TYPE_LABEL[doc.doc_type] ?? doc.doc_type} · {doc.page_count} trang ·{" "}
                        <span className="font-mono font-semibold text-[#246447]">
                          {doc.parent_chunk_count}P/{doc.child_chunk_count}C
                        </span>
                      </div>
                    </div>
                    <span className="shrink-0 rounded-full bg-[#e8f3ec] px-2 py-0.5 text-[10px] font-bold text-[#246447]">
                      {doc.index_status === "indexed" || !doc.index_status ? "Indexed" : doc.index_status}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Infrastructure & Observability Card */}
          <div className="rounded-[18px] border border-[#e6dfd3] bg-[#202a3a] p-5 text-[#e5e9ef]">
            <div className="flex items-center gap-2 text-xs font-extrabold tracking-[.12em] text-[#f4ad79]">
              <Sparkles className="h-4 w-4" /> HẠ TẦNG MULTI-HOP RAG
            </div>
            <dl className="mt-3.5 space-y-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <dt className="text-[#b9c5d4]">Lưu trữ hệ thống</dt>
                <dd
                  className={`font-mono font-bold ${
                    isFullSupabase ? "text-[#7ee2a8]" : "text-[#f4ad79]"
                  }`}
                >
                  {isFullSupabase ? "100% Supabase Cloud" : "Local Fallback (thiếu Service Key)"}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-2">
                <dt className="text-[#b9c5d4]">Vector DB</dt>
                <dd className="max-w-[210px] truncate font-mono font-bold text-white">
                  {system.vector_store_mode}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-2">
                <dt className="text-[#b9c5d4]">Embedding</dt>
                <dd className="max-w-[210px] truncate font-mono text-[11px] text-white">
                  {system.embedding_model}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-2">
                <dt className="text-[#b9c5d4]">GraphRAG (NetworkX)</dt>
                <dd className="font-mono font-bold text-[#ffcfad]">
                  {system.graph_nodes} nút · {system.graph_edges} cạnh
                </dd>
              </div>
            </dl>
            <div className="mt-4 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => onNavigate("graph")}
                className="inline-flex min-h-9 items-center gap-1.5 rounded-lg bg-[#344158] px-3 text-xs font-bold text-white hover:bg-[#42526e]"
              >
                <GitBranch className="h-3.5 w-3.5 text-[#f4ad79]" /> Khám phá GraphRAG
              </button>
              {system.phoenix_url && (
                <a
                  href={system.phoenix_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex min-h-9 items-center gap-1.5 rounded-lg bg-[#f4ad79] px-3 text-xs font-bold text-[#202a3a] hover:bg-[#ffc094]"
                >
                  Arize Phoenix <ExternalLink className="h-3.5 w-3.5" />
                </a>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
