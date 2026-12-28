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

const ROUTE_META: Array<{ key: string; label: string; color: string }> = [
  { key: "single_hop", label: "Tra cứu đơn bước", color: "#246447" },
  { key: "multi_hop", label: "Suy luận đa chặng", color: "#9a4524" },
  { key: "out_of_scope", label: "Ngoài phạm vi", color: "#345990" },
];

const REASON_TAG: Record<string, { label: string; cls: string }> = {
  out_of_scope: { label: "Ngoài phạm vi", cls: "bg-[#fff4e2] text-[#843e20]" },
  low_confidence: { label: "Thiếu dữ liệu", cls: "bg-[#fff4ee] text-[#8c331f]" },
  negative_feedback: { label: "Chưa hữu ích", cls: "bg-[#ecebfc] text-[#51438e]" },
};

const DOC_TYPE_LABEL: Record<string, string> = {
  admission: "Tuyển sinh",
  curriculum: "Chương trình ĐT",
  handbook: "Quy chế / Sổ tay",
  faq: "FAQ / Học vụ",
};

const cardCls =
  "rounded-2xl border border-[#e8e2d8] bg-white shadow-[0_1px_4px_rgba(29,40,58,0.04)]";

export default function AdminOverviewTab({ overview, onNavigate }: Props) {
  if (!overview) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 6 }).map((_, idx) => (
          <div
            key={idx}
            className="h-32 animate-pulse rounded-2xl border border-[#e8e2d8] bg-white p-5"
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
      {/* KPI Grid */}
      <section aria-label="Chỉ số tổng quan" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <button
          type="button"
          onClick={() => onNavigate("documents")}
          className={`group ${cardCls} p-5 text-left transition hover:-translate-y-0.5 hover:border-[#d59e78] hover:shadow-[0_8px_22px_rgba(29,40,58,0.07)]`}
        >
          <div className="flex items-center justify-between">
            <span className="grid size-10 place-items-center rounded-xl bg-[#fff0dd] text-[#9a4524]">
              <Database className="h-5 w-5" />
            </span>
            <span className="rounded-full bg-[#e8f3ec] px-2.5 py-0.5 text-xs font-semibold text-[#246447]">
              Hoạt động
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <div>
              <div className="text-2xl font-extrabold tabular-nums text-[#1d283a]">
                {system.documents_indexed}
              </div>
              <div className="mt-0.5 text-[13px] font-medium text-[#596272]">Văn bản đã lập chỉ mục</div>
            </div>
            <ArrowRight className="h-4 w-4 text-[#9a4524] opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100" />
          </div>
          <div className="mt-3 text-xs tabular-nums text-[#667085]">
            <strong className="text-[#222c3d]">{system.parent_chunks}</strong> Parent ·{" "}
            <strong className="text-[#222c3d]">{system.vector_chunks}</strong> Child ·{" "}
            <strong className="text-[#222c3d]">{system.graph_nodes}</strong> nút Graph
          </div>
        </button>

        <button
          type="button"
          onClick={() => onNavigate("providers")}
          className={`group ${cardCls} p-5 text-left transition hover:-translate-y-0.5 hover:border-[#d59e78] hover:shadow-[0_8px_22px_rgba(29,40,58,0.07)]`}
        >
          <div className="flex items-center justify-between">
            <span className="grid size-10 place-items-center rounded-xl bg-[#e7f0fe] text-[#345990]">
              <KeyRound className="h-5 w-5" />
            </span>
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                system.providers_healthy > 0
                  ? "bg-[#e8f3ec] text-[#246447]"
                  : "bg-[#fff4e2] text-[#843e20]"
              }`}
            >
              {system.providers_healthy > 0 ? "Sẵn sàng" : "Chưa bật Key"}
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <div>
              <div className="text-2xl font-extrabold tabular-nums text-[#1d283a]">
                {system.providers_healthy}
                <span className="text-base font-semibold text-[#8c857b]">/{system.providers_total}</span>
              </div>
              <div className="mt-0.5 text-[13px] font-medium text-[#596272]">AI API Keys hoạt động</div>
            </div>
            <ArrowRight className="h-4 w-4 text-[#9a4524] opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100" />
          </div>
          <div className="mt-3 text-xs tabular-nums text-[#667085]">
            Chuyển đổi dự phòng: <strong className="text-[#9a4524]">{traffic.total_failovers}</strong>
          </div>
        </button>

        <button
          type="button"
          onClick={() => onNavigate("feedback")}
          className={`group rounded-2xl border p-5 text-left shadow-[0_1px_4px_rgba(29,40,58,0.04)] transition hover:-translate-y-0.5 hover:shadow-[0_8px_22px_rgba(29,40,58,0.07)] ${
            unanswered.unresolved > 0
              ? "border-[#edc1b1] bg-[#fffaf6] hover:border-[#c97654]"
              : "border-[#e8e2d8] bg-white hover:border-[#d59e78]"
          }`}
        >
          <div className="flex items-center justify-between">
            <span className="grid size-10 place-items-center rounded-xl bg-[#fff4ee] text-[#8c331f]">
              <MessageSquareWarning className="h-5 w-5" />
            </span>
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold tabular-nums ${
                unanswered.unresolved > 0
                  ? "bg-[#8c331f] text-white"
                  : "bg-[#e8f3ec] text-[#246447]"
              }`}
            >
              {unanswered.unresolved > 0 ? `${unanswered.unresolved} chờ xử lý` : "Đã xử lý"}
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <div>
              <div className="text-2xl font-extrabold tabular-nums text-[#1d283a]">
                {unanswered.unresolved}
              </div>
              <div className="mt-0.5 text-[13px] font-medium text-[#596272]">Câu hỏi chưa trả lời</div>
            </div>
            <ArrowRight className="h-4 w-4 text-[#9a4524] opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100" />
          </div>
          <div className="mt-3 text-xs tabular-nums text-[#667085]">
            Tổng: <strong className="text-[#222c3d]">{unanswered.total}</strong> · Đã xử lý:{" "}
            <strong className="text-[#246447]">{unanswered.resolved}</strong>
          </div>
        </button>

        <button
          type="button"
          onClick={() => onNavigate("analytics")}
          className={`group ${cardCls} p-5 text-left transition hover:-translate-y-0.5 hover:border-[#d59e78] hover:shadow-[0_8px_22px_rgba(29,40,58,0.07)]`}
        >
          <div className="flex items-center justify-between">
            <span className="grid size-10 place-items-center rounded-xl bg-[#e8f3ec] text-[#246447]">
              <Timer className="h-5 w-5" />
            </span>
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                ttftPass ? "bg-[#e8f3ec] text-[#246447]" : "bg-[#fff4ee] text-[#8c331f]"
              }`}
            >
              {ttftPass ? "Đạt KPI" : "Chậm"}
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <div>
              <div className="text-2xl font-extrabold tabular-nums text-[#1d283a]">
                {traffic.total_chats}
              </div>
              <div className="mt-0.5 text-[13px] font-medium text-[#596272]">Tổng lượt hỏi đáp</div>
            </div>
            <ArrowRight className="h-4 w-4 text-[#9a4524] opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100" />
          </div>
          <div className="mt-3 text-xs tabular-nums text-[#667085]">
            TTFT TB: <strong className="text-[#246447]">{traffic.avg_ttft_ms} ms</strong> · Cache:{" "}
            <strong className="text-[#222c3d]">{traffic.total_cache_hits}</strong>
          </div>
        </button>

        <button
          type="button"
          onClick={() => onNavigate("feedback")}
          className={`group ${cardCls} p-5 text-left transition hover:-translate-y-0.5 hover:border-[#d59e78] hover:shadow-[0_8px_22px_rgba(29,40,58,0.07)]`}
        >
          <div className="flex items-center justify-between">
            <span className="grid size-10 place-items-center rounded-xl bg-[#ecebfc] text-[#51438e]">
              <ThumbsUp className="h-5 w-5" />
            </span>
            <span className="rounded-full bg-[#faf8f4] px-2.5 py-0.5 text-xs font-semibold tabular-nums text-[#222c3d]">
              {totalFeedback} đánh giá
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <div>
              <div className="text-2xl font-extrabold tabular-nums text-[#1d283a]">
                {totalFeedback > 0 ? `${satisfactionPct}%` : "—"}
              </div>
              <div className="mt-0.5 text-[13px] font-medium text-[#596272]">Mức độ hài lòng</div>
            </div>
            <ArrowRight className="h-4 w-4 text-[#9a4524] opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100" />
          </div>
          <div className="mt-3 flex items-center gap-2 text-xs tabular-nums text-[#667085]">
            <span className="font-semibold text-[#246447]">👍 {feedback.thumbs_up}</span>
            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-[#f0ebe2]">
              <div
                className="h-full rounded-full bg-[#246447] transition-all"
                style={{ width: `${totalFeedback > 0 ? satisfactionPct : 0}%` }}
              />
            </div>
            <span className="font-semibold text-[#8c331f]">👎 {feedback.thumbs_down}</span>
          </div>
        </button>

        <button
          type="button"
          onClick={() => onNavigate("users")}
          className={`group ${cardCls} p-5 text-left transition hover:-translate-y-0.5 hover:border-[#d59e78] hover:shadow-[0_8px_22px_rgba(29,40,58,0.07)]`}
        >
          <div className="flex items-center justify-between">
            <span className="grid size-10 place-items-center rounded-xl bg-[#1d283a] text-[#f4ad79]">
              <Users className="h-5 w-5" />
            </span>
            <span className="rounded-full bg-[#f8ecd5] px-2.5 py-0.5 text-xs font-semibold tabular-nums text-[#7c431f]">
              {users.active} hoạt động
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <div>
              <div className="text-2xl font-extrabold tabular-nums text-[#1d283a]">{users.total}</div>
              <div className="mt-0.5 text-[13px] font-medium text-[#596272]">Tài khoản hệ thống</div>
            </div>
            <ArrowRight className="h-4 w-4 text-[#9a4524] opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100" />
          </div>
          <div className="mt-3 text-xs tabular-nums text-[#667085]">
            <strong className="text-[#222c3d]">{users.admins}</strong> Admin ·{" "}
            <strong className="text-[#345990]">{users.students}</strong> Student
          </div>
        </button>
      </section>

      {/* Main Two-Column Overview */}
      <div className="grid gap-5 lg:grid-cols-12">
        <div className="space-y-5 lg:col-span-7">
          {/* Unanswered Queue */}
          <div className={`overflow-hidden ${cardCls}`}>
            <div className="flex items-center justify-between gap-2 border-b border-[#ece7de] bg-[#faf8f4] px-5 py-3.5">
              <h2 className="flex items-center gap-2 text-sm font-bold text-[#1d283a]">
                <AlertCircle className="h-4 w-4 text-[#9a4524]" />
                Câu hỏi chưa trả lời
              </h2>
              <button
                type="button"
                onClick={() => onNavigate("feedback")}
                className="text-xs font-semibold text-[#9a4524] hover:underline"
              >
                Xem toàn bộ →
              </button>
            </div>
            {overview.top_unanswered.length === 0 ? (
              <div className="flex flex-col items-center justify-center px-5 py-8 text-center">
                <CheckCircle2 className="h-6 w-6 text-[#246447]" />
                <p className="mt-2 text-[13px] font-semibold text-[#222c3d]">Không có câu hỏi tồn đọng</p>
              </div>
            ) : (
              <div className="divide-y divide-[#f1ede6]">
                {overview.top_unanswered.map((item) => {
                  const tag = REASON_TAG[item.reason] ?? {
                    label: item.reason,
                    cls: "bg-[#f3f1ec] text-[#596272]",
                  };
                  return (
                    <div
                      key={item.id}
                      className="flex flex-wrap items-start justify-between gap-3 px-5 py-3.5 transition hover:bg-[#fcf9f3]"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="text-[13px] font-semibold text-[#222c3d]">{item.question}</p>
                        <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs tabular-nums text-[#667085]">
                          <span className={`rounded-md px-2 py-0.5 text-xs font-semibold ${tag.cls}`}>
                            {tag.label}
                          </span>
                          <span>{item.user_email || "Khách"}</span>
                          <span>· {new Date(item.created_at).toLocaleString("vi-VN")}</span>
                        </div>
                      </div>
                      <span
                        className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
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
          <div className={`${cardCls} p-5`}>
            <div className="flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-bold text-[#1d283a]">
                <Activity className="h-4 w-4 text-[#345990]" />
                Phân bố luồng truy vấn
              </h2>
              <span className="text-xs font-medium tabular-nums text-[#667085]">
                {totalRoutes} lượt
              </span>
            </div>
            <div className="mt-4 space-y-3.5">
              {ROUTE_META.map((r) => {
                const count = traffic.routes?.[r.key] ?? 0;
                const pct = totalRoutes > 0 ? Math.round((count / totalRoutes) * 100) : 0;
                return (
                  <div key={r.key}>
                    <div className="mb-1.5 flex items-center justify-between text-[13px]">
                      <span className="font-medium text-[#222c3d]">{r.label}</span>
                      <span className="font-semibold tabular-nums text-[#434e60]">
                        {count} ({pct}%)
                      </span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-[#f1ede6]">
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
          <div className={`overflow-hidden ${cardCls}`}>
            <div className="flex items-center justify-between border-b border-[#ece7de] bg-[#faf8f4] px-5 py-3.5">
              <h2 className="flex items-center gap-2 text-sm font-bold text-[#1d283a]">
                <MessageSquare className="h-4 w-4 text-[#246447]" />
                Lượt tư vấn gần nhất
              </h2>
              <button
                type="button"
                onClick={() => onNavigate("analytics")}
                className="text-xs font-semibold text-[#9a4524] hover:underline"
              >
                Chi tiết →
              </button>
            </div>
            {overview.recent_chats.length === 0 ? (
              <div className="px-5 py-6 text-center text-[13px] text-[#667085]">
                Chưa có lượt hội thoại nào.
              </div>
            ) : (
              <div className="divide-y divide-[#f1ede6]">
                {overview.recent_chats.slice(0, 5).map((c) => (
                  <div
                    key={c.id}
                    className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 text-[13px] transition hover:bg-[#fcf9f3]"
                  >
                    <p className="min-w-0 flex-1 truncate font-medium text-[#222c3d]">
                      {c.question}
                    </p>
                    <div className="flex shrink-0 items-center gap-2.5 text-xs tabular-nums">
                      <span className="rounded-md bg-[#e7f0fe] px-2 py-0.5 font-semibold text-[#345990]">
                        {c.route}
                      </span>
                      <span className="font-semibold text-[#246447]">
                        {Math.round(Number(c.ttft_ms ?? 0))} ms
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right Column */}
        <div className="space-y-5 lg:col-span-5">
          {/* AI Models */}
          <div className={`overflow-hidden ${cardCls}`}>
            <div className="flex items-center justify-between border-b border-[#ece7de] bg-[#faf8f4] px-5 py-3.5">
              <h2 className="flex items-center gap-2 text-sm font-bold text-[#1d283a]">
                <ShieldCheck className="h-4 w-4 text-[#246447]" />
                Chuỗi AI Models
              </h2>
              <button
                type="button"
                onClick={() => onNavigate("providers")}
                className="text-xs font-semibold text-[#9a4524] hover:underline"
              >
                Quản lý →
              </button>
            </div>
            <div className="space-y-2.5 p-4">
              {overview.providers_preview.length === 0 ? (
                <div className="rounded-xl border border-[#e6c099] bg-[#fff4e2] p-3.5 text-[13px] text-[#843e20]">
                  Chưa có API Key nào được cấu hình.
                </div>
              ) : (
                overview.providers_preview.map((p) => (
                  <div
                    key={p.id}
                    className="flex items-center justify-between gap-2 rounded-xl border border-[#ece7de] bg-[#faf8f4] px-3.5 py-2.5"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 text-[13px]">
                        <span className="font-bold tabular-nums text-[#9a4524]">P{p.priority}</span>
                        <span className="truncate font-semibold text-[#1d283a]">{p.name}</span>
                      </div>
                      <div className="mt-0.5 truncate text-xs text-[#667085]">{p.model_name}</div>
                    </div>
                    <span
                      className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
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
          <div className={`overflow-hidden ${cardCls}`}>
            <div className="flex items-center justify-between border-b border-[#ece7de] bg-[#faf8f4] px-5 py-3.5">
              <h2 className="flex items-center gap-2 text-sm font-bold text-[#1d283a]">
                <Database className="h-4 w-4 text-[#345990]" />
                Văn bản gần nhất
              </h2>
              <button
                type="button"
                onClick={() => onNavigate("documents")}
                className="text-xs font-semibold text-[#9a4524] hover:underline"
              >
                Kho tài liệu →
              </button>
            </div>
            <div className="divide-y divide-[#f1ede6]">
              {overview.recent_documents.map((doc) => (
                <div key={doc.doc_id} className="px-5 py-3 transition hover:bg-[#fcf9f3]">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="truncate text-[13px] font-semibold text-[#1d283a]">
                        {doc.doc_title}
                      </div>
                      <div className="mt-0.5 text-xs tabular-nums text-[#667085]">
                        {DOC_TYPE_LABEL[doc.doc_type] ?? doc.doc_type} · {doc.page_count} trang ·{" "}
                        <span className="font-semibold text-[#246447]">
                          {doc.parent_chunk_count}P / {doc.child_chunk_count}C
                        </span>
                      </div>
                    </div>
                    <span
                      className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                        doc.parent_chunk_count === 0
                          ? "bg-[#fff4ee] text-[#8c331f]"
                          : "bg-[#e8f3ec] text-[#246447]"
                      }`}
                    >
                      {doc.parent_chunk_count === 0 ? "0 chunk" : "Đã nạp"}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Infrastructure Summary */}
          <div className="rounded-2xl bg-[#1b2638] p-5 text-[#e5e9ef] shadow-[0_2px_10px_rgba(27,38,56,0.12)]">
            <div className="flex items-center gap-2 text-xs font-bold tracking-[0.1em] text-[#f4ad79]">
              <Sparkles className="h-4 w-4" /> HẠ TẦNG HỆ THỐNG
            </div>
            <dl className="mt-4 space-y-2.5 text-[13px] tabular-nums">
              <div className="flex items-center justify-between gap-2">
                <dt className="text-[#9fb0c7]">Lưu trữ</dt>
                <dd className={`font-semibold ${isFullSupabase ? "text-[#7ee2a8]" : "text-[#f4ad79]"}`}>
                  {isFullSupabase ? "Supabase Cloud" : "Cục bộ"}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-2">
                <dt className="text-[#9fb0c7]">Embedding</dt>
                <dd className="max-w-[200px] truncate text-xs font-medium text-white">
                  {system.embedding_model}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-2">
                <dt className="text-[#9fb0c7]">Đồ thị tri thức</dt>
                <dd className="font-semibold text-[#ffcfad]">
                  {system.graph_nodes} nút · {system.graph_edges} cạnh
                </dd>
              </div>
            </dl>
            <div className="mt-4 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => onNavigate("graph")}
                className="inline-flex min-h-9 items-center gap-1.5 rounded-xl bg-[#2c3b52] px-3.5 text-xs font-semibold text-white transition hover:bg-[#394b66]"
              >
                <GitBranch className="h-3.5 w-3.5 text-[#f4ad79]" /> Xem đồ thị
              </button>
              {system.phoenix_url && (
                <a
                  href={system.phoenix_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex min-h-9 items-center gap-1.5 rounded-xl bg-[#f4ad79] px-3.5 text-xs font-semibold text-[#1b2638] transition hover:bg-[#ffc094]"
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
