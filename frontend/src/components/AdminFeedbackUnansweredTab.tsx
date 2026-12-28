"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Loader2,
  MessageSquareWarning,
  RefreshCw,
  Search,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import {
  fetchDetailedFeedback,
  fetchUnansweredQuestions,
  updateUnansweredStatus,
} from "@/lib/api";
import type { DetailedFeedbackItem, UnansweredItem } from "@/lib/types";

interface Props {
  token: string;
  onChanged?: () => void;
  onJumpToDocuments?: () => void;
}

const REASON_LABELS: Record<string, { label: string; cls: string }> = {
  out_of_scope: { label: "Ngoài phạm vi", cls: "bg-[#fff4e2] text-[#843e20]" },
  low_confidence: { label: "Thiếu dữ liệu", cls: "bg-[#fff4ee] text-[#8c331f]" },
  negative_feedback: { label: "Chưa hữu ích", cls: "bg-[#ecebfc] text-[#51438e]" },
};

const cardCls =
  "rounded-2xl border border-[#e8e2d8] bg-white shadow-[0_1px_4px_rgba(29,40,58,0.04)]";

export default function AdminFeedbackUnansweredTab({
  token,
  onChanged,
  onJumpToDocuments,
}: Props) {
  const [unanswered, setUnanswered] = useState<UnansweredItem[]>([]);
  const [unansweredStats, setUnansweredStats] = useState({ total: 0, unresolved: 0, resolved: 0 });
  const [statusFilter, setStatusFilter] = useState<"all" | "unresolved" | "resolved">("all");
  const [reasonFilter, setReasonFilter] = useState<string>("all");
  const [search, setSearch] = useState("");

  const [feedback, setFeedback] = useState<DetailedFeedbackItem[]>([]);
  const [ratingFilter, setRatingFilter] = useState<"all" | "1" | "-1">("all");
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [uRes, fRes] = await Promise.all([
        fetchUnansweredQuestions(token, statusFilter === "all" ? undefined : statusFilter),
        fetchDetailedFeedback(
          token,
          ratingFilter === "all" ? undefined : (Number(ratingFilter) as 1 | -1)
        ),
      ]);
      setUnanswered(uRes.items);
      setUnansweredStats(uRes.stats);
      setFeedback(fRes.items);
    } finally {
      setLoading(false);
    }
  }, [token, statusFilter, ratingFilter]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const filteredUnanswered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return unanswered.filter((item) => {
      if (reasonFilter !== "all" && item.reason !== reasonFilter) return false;
      if (!q) return true;
      return (
        item.question.toLowerCase().includes(q) ||
        (item.user_email || "").toLowerCase().includes(q)
      );
    });
  }, [unanswered, reasonFilter, search]);

  const handleToggleResolve = async (item: UnansweredItem) => {
    setBusyId(item.id);
    try {
      const nextStatus = item.status === "resolved" ? "unresolved" : "resolved";
      await updateUnansweredStatus(token, item.id, { status: nextStatus });
      await loadAll();
      onChanged?.();
    } finally {
      setBusyId(null);
    }
  };

  const positiveCount = feedback.filter((f) => f.rating === 1).length;
  const negativeCount = feedback.filter((f) => f.rating === -1).length;
  const positivePct =
    feedback.length > 0 ? Math.round((positiveCount / feedback.length) * 100) : 100;

  return (
    <div className="space-y-6">
      {/* Compact Stats Strip */}
      <div className="grid gap-4 sm:grid-cols-3">
        <div className={`${cardCls} px-5 py-4`}>
          <div className="text-xs font-semibold text-[#667085]">Chờ xử lý</div>
          <div className="mt-1 text-2xl font-extrabold tabular-nums text-[#8c331f]">
            {unansweredStats.unresolved}
          </div>
        </div>
        <div className={`${cardCls} px-5 py-4`}>
          <div className="text-xs font-semibold text-[#667085]">Đã xử lý</div>
          <div className="mt-1 text-2xl font-extrabold tabular-nums text-[#246447]">
            {unansweredStats.resolved}
          </div>
        </div>
        <div className={`${cardCls} px-5 py-4`}>
          <div className="text-xs font-semibold text-[#667085]">Tỷ lệ hài lòng</div>
          <div className="mt-1 text-2xl font-extrabold tabular-nums text-[#1d283a]">
            {feedback.length > 0 ? `${positivePct}%` : "—"}
          </div>
        </div>
      </div>

      {/* Section 1: Unanswered Questions */}
      <div className={`overflow-hidden ${cardCls}`}>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#ece7de] bg-[#faf8f4] px-5 py-3.5">
          <h2 className="flex items-center gap-2 text-sm font-bold text-[#1d283a]">
            <MessageSquareWarning className="h-4 w-4 text-[#9a4524]" />
            Câu hỏi chưa trả lời ({unansweredStats.total})
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            {onJumpToDocuments && (
              <button
                type="button"
                onClick={onJumpToDocuments}
                className="inline-flex min-h-9 items-center gap-1 rounded-xl bg-[#f4ad79] px-3 text-xs font-bold text-[#1b2638] transition hover:bg-[#ffc094]"
              >
                Bổ sung văn bản <ArrowRight className="h-3.5 w-3.5" />
              </button>
            )}
            {(["all", "unresolved", "resolved"] as const).map((st) => (
              <button
                key={st}
                type="button"
                onClick={() => setStatusFilter(st)}
                className={`min-h-9 rounded-xl border px-3 text-xs font-semibold transition ${
                  statusFilter === st
                    ? "border-[#1d283a] bg-[#1d283a] text-white"
                    : "border-[#e3ddd3] bg-white text-[#222c3d] hover:bg-[#fff0dd]"
                }`}
              >
                {st === "all" ? "Tất cả" : st === "unresolved" ? "Chưa xử lý" : "Đã xử lý"}
              </button>
            ))}
            <button
              type="button"
              onClick={loadAll}
              className="grid size-9 place-items-center rounded-xl border border-[#e3ddd3] bg-white text-[#596272] hover:bg-[#faf8f4]"
              title="Làm mới"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            </button>
          </div>
        </div>

        {/* Search & Reason Filter Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#f1ede6] bg-white px-5 py-2.5">
          <div className="flex flex-wrap gap-1.5">
            {[
              { k: "all", label: "Mọi nguyên nhân" },
              { k: "out_of_scope", label: "Ngoài phạm vi" },
              { k: "low_confidence", label: "Thiếu dữ liệu" },
              { k: "negative_feedback", label: "Chưa hữu ích" },
            ].map((opt) => (
              <button
                key={opt.k}
                type="button"
                onClick={() => setReasonFilter(opt.k)}
                className={`min-h-8 rounded-full border px-3 text-xs font-semibold transition ${
                  reasonFilter === opt.k
                    ? "border-[#9a4524] bg-[#fff0dd] text-[#843e20]"
                    : "border-[#e3ddd3] bg-[#faf9f6] text-[#596272] hover:bg-[#fffaf3]"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-[#667085]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Tìm câu hỏi hoặc email..."
              className="min-h-9 rounded-xl border border-[#e3ddd3] bg-[#faf9f6] pl-8 pr-3 text-[13px] text-[#222c3d] focus:border-[#9a4524] focus:bg-white focus:outline-none"
            />
          </div>
        </div>

        {filteredUnanswered.length === 0 ? (
          <div className="p-10 text-center text-[13px] text-[#667085]">
            Không có câu hỏi nào.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left font-sans text-[13px] leading-5 text-[#222c3d]">
              <thead className="border-b border-[#ece7de] bg-[#faf8f4] text-[11px] font-semibold uppercase tracking-[0.06em] text-[#667085]">
                <tr>
                  <th className="px-5 py-3.5">Câu hỏi</th>
                  <th className="whitespace-nowrap px-5 py-3.5">Nguyên nhân</th>
                  <th className="whitespace-nowrap px-5 py-3.5">Người gửi</th>
                  <th className="whitespace-nowrap px-5 py-3.5">Trạng thái</th>
                  <th className="whitespace-nowrap px-5 py-3.5 text-right">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#f1ede6]">
                {filteredUnanswered.map((item) => {
                  const rMeta = REASON_LABELS[item.reason] ?? {
                    label: item.reason,
                    cls: "bg-[#f3f1ec] text-[#596272]",
                  };
                  return (
                    <tr key={item.id} className="transition-colors hover:bg-[#fcf9f3]">
                      <td className="max-w-md px-5 py-3.5 align-middle font-medium text-[#1d283a]">
                        {item.question}
                      </td>
                      <td className="whitespace-nowrap px-5 py-3.5 align-middle">
                        <span className={`rounded-md px-2.5 py-1 text-xs font-semibold ${rMeta.cls}`}>
                          {rMeta.label}
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-5 py-3.5 align-middle">
                        <div className="font-medium text-[#222c3d]">
                          {item.user_email || "Khách"}
                        </div>
                        <div className="text-xs tabular-nums text-[#667085]">
                          {new Date(item.created_at).toLocaleString("vi-VN")}
                        </div>
                      </td>
                      <td className="whitespace-nowrap px-5 py-3.5 align-middle">
                        {item.status === "resolved" ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#e8f3ec] px-2.5 py-1 text-xs font-semibold text-[#246447]">
                            <CheckCircle2 className="h-3.5 w-3.5" /> Đã xử lý
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#fff4ee] px-2.5 py-1 text-xs font-semibold text-[#8c331f]">
                            <AlertCircle className="h-3.5 w-3.5" /> Chưa xử lý
                          </span>
                        )}
                      </td>
                      <td className="whitespace-nowrap px-5 py-3.5 align-middle text-right">
                        <button
                          type="button"
                          disabled={busyId === item.id}
                          onClick={() => void handleToggleResolve(item)}
                          className="min-h-8 rounded-lg border border-[#e3ddd3] bg-white px-3 text-xs font-semibold text-[#222c3d] transition hover:bg-[#e8f3ec] hover:text-[#246447]"
                        >
                          {busyId === item.id ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : item.status === "resolved" ? (
                            "Mở lại"
                          ) : (
                            "Đánh dấu xong"
                          )}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Section 2: Detailed User Feedback */}
      <div className={`overflow-hidden ${cardCls}`}>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#ece7de] bg-[#faf8f4] px-5 py-3.5">
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="flex items-center gap-2 text-sm font-bold text-[#1d283a]">
              <ThumbsUp className="h-4 w-4 text-[#246447]" />
              Đánh giá người dùng ({feedback.length})
            </h2>
            {feedback.length > 0 && (
              <div className="flex items-center gap-2 text-xs tabular-nums">
                <span className="font-semibold text-[#246447]">👍 {positiveCount}</span>
                <span className="font-semibold text-[#8c331f]">👎 {negativeCount}</span>
              </div>
            )}
          </div>
          <div className="flex gap-1.5">
            {(
              [
                { k: "all", label: "Tất cả" },
                { k: "1", label: "Hữu ích" },
                { k: "-1", label: "Chưa hữu ích" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.k}
                type="button"
                onClick={() => setRatingFilter(opt.k)}
                className={`min-h-9 rounded-xl border px-3 text-xs font-semibold transition ${
                  ratingFilter === opt.k
                    ? "border-[#1d283a] bg-[#1d283a] text-white"
                    : "border-[#e3ddd3] bg-white text-[#222c3d] hover:bg-[#fff0dd]"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        {feedback.length === 0 ? (
          <div className="p-10 text-center text-[13px] text-[#667085]">Chưa có đánh giá nào.</div>
        ) : (
          <div className="divide-y divide-[#f1ede6]">
            {feedback.map((f) => (
              <div key={f.id} className="px-5 py-4 transition-colors hover:bg-[#fcf9f3]">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    {f.rating === 1 ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#e8f3ec] px-2.5 py-0.5 text-xs font-semibold text-[#246447]">
                        <ThumbsUp className="h-3 w-3" /> Hữu ích
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#fff4ee] px-2.5 py-0.5 text-xs font-semibold text-[#8c331f]">
                        <ThumbsDown className="h-3 w-3" /> Chưa hữu ích
                      </span>
                    )}
                    <span className="text-[13px] font-semibold text-[#1d283a]">
                      {f.user_email || "Khách"}
                    </span>
                    {f.model_name && (
                      <span className="rounded-md bg-[#f3f1ec] px-2 py-0.5 text-xs text-[#596272]">
                        {f.model_name}
                      </span>
                    )}
                  </div>
                  <span className="text-xs tabular-nums text-[#667085]">
                    {new Date(f.created_at).toLocaleString("vi-VN")}
                  </span>
                </div>
                {f.question && (
                  <p className="mt-2 text-[13px] font-semibold text-[#1d283a]">{f.question}</p>
                )}
                {f.answer && (
                  <p className="mt-1 line-clamp-2 text-[13px] text-[#596272]">{f.answer}</p>
                )}
                {f.comment && (
                  <p className="mt-2 rounded-xl bg-[#fff9ed] px-3 py-2 text-xs text-[#843e20]">
                    {f.comment}
                  </p>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
