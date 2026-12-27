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
  low_confidence: { label: "Thiếu dữ liệu kho", cls: "bg-[#fff4ee] text-[#8c331f]" },
  negative_feedback: { label: "Đánh giá chưa hữu ích", cls: "bg-[#ecebfc] text-[#51438e]" },
};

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
  const [noteDrafts, setNoteDrafts] = useState<Record<number, string>>({});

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
        (item.user_email || "").toLowerCase().includes(q) ||
        (item.admin_note || "").toLowerCase().includes(q)
      );
    });
  }, [unanswered, reasonFilter, search]);

  const handleToggleResolve = async (item: UnansweredItem) => {
    setBusyId(item.id);
    try {
      const nextStatus = item.status === "resolved" ? "unresolved" : "resolved";
      const customNote = noteDrafts[item.id]?.trim();
      await updateUnansweredStatus(token, item.id, {
        status: nextStatus,
        admin_note:
          customNote ||
          (nextStatus === "resolved" ? "Quản trị viên đã rà soát / bổ sung tài liệu" : undefined),
      });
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
      {/* Section 1: Unanswered / Needs-Review Questions History */}
      <div className="overflow-hidden rounded-[18px] border border-[#e6dfd3] bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#ede8e0] bg-[#faf8f4] px-5 py-4">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-extrabold text-[#222c3d]">
              <MessageSquareWarning className="h-4 w-4 text-[#9a4524]" />
              Lịch sử Câu hỏi chưa trả lời được / Cần bổ sung dữ liệu ({unansweredStats.total})
            </h3>
            <p className="mt-0.5 text-xs text-[#596272]">
              Tự động ghi nhận câu hỏi ngoài phạm vi, thiếu tài liệu hoặc bị đánh giá chưa hữu ích
              (Chưa xử lý:{" "}
              <strong className="text-[#8c331f]">{unansweredStats.unresolved}</strong> · Đã xử lý:{" "}
              <strong className="text-[#246447]">{unansweredStats.resolved}</strong>).
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {onJumpToDocuments && (
              <button
                type="button"
                onClick={onJumpToDocuments}
                className="inline-flex min-h-9 items-center gap-1 rounded-lg bg-[#f4ad79] px-3 text-xs font-bold text-[#202a3a] hover:bg-[#ffc094]"
              >
                Bổ sung văn bản <ArrowRight className="h-3.5 w-3.5" />
              </button>
            )}
            {(["all", "unresolved", "resolved"] as const).map((st) => (
              <button
                key={st}
                type="button"
                onClick={() => setStatusFilter(st)}
                className={`min-h-9 rounded-lg border px-3 text-xs font-semibold ${
                  statusFilter === st
                    ? "border-[#253248] bg-[#253248] text-white"
                    : "border-[#e3dfd7] bg-white text-[#222c3d] hover:bg-[#fff0dd]"
                }`}
              >
                {st === "all" ? "Tất cả" : st === "unresolved" ? "Chưa xử lý" : "Đã xử lý"}
              </button>
            ))}
            <button
              type="button"
              onClick={loadAll}
              className="grid size-9 place-items-center rounded-lg border border-[#e3dfd7] bg-white text-[#596272] hover:bg-[#faf8f4]"
              title="Làm mới"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            </button>
          </div>
        </div>

        {/* Search & Reason Filter Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#efebe3] bg-white px-5 py-2.5">
          <div className="flex flex-wrap gap-1.5">
            {[
              { k: "all", label: "Mọi nguyên nhân" },
              { k: "out_of_scope", label: "Ngoài phạm vi" },
              { k: "low_confidence", label: "Thiếu dữ liệu kho" },
              { k: "negative_feedback", label: "Đánh giá chưa hữu ích" },
            ].map((opt) => (
              <button
                key={opt.k}
                type="button"
                onClick={() => setReasonFilter(opt.k)}
                className={`min-h-8 rounded-full border px-3 text-xs font-semibold ${
                  reasonFilter === opt.k
                    ? "border-[#9a4524] bg-[#fff0dd] text-[#843e20]"
                    : "border-[#e3dfd7] bg-[#faf9f6] text-[#596272] hover:bg-[#fffaf3]"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[#596272]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Tìm nội dung câu hỏi / email..."
              className="min-h-9 rounded-lg border border-[#dfd9cf] bg-[#faf9f6] pl-8 pr-3 text-xs text-[#222c3d]"
            />
          </div>
        </div>

        {filteredUnanswered.length === 0 ? (
          <div className="p-8 text-center text-xs text-[#596272]">
            Chưa có câu hỏi chưa trả lời được nào khớp với bộ lọc hiện tại.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#faf8f4] text-[11px] font-bold uppercase text-[#596272]">
                <tr>
                  <th className="px-4 py-2.5">Câu hỏi &amp; Ghi chú xử lý</th>
                  <th className="px-4 py-2.5">Nguyên nhân</th>
                  <th className="px-4 py-2.5">Người gửi</th>
                  <th className="px-4 py-2.5">Trạng thái</th>
                  <th className="px-4 py-2.5 text-right">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#efebe3]">
                {filteredUnanswered.map((item) => {
                  const rMeta = REASON_LABELS[item.reason] ?? {
                    label: item.reason,
                    cls: "bg-[#f3f1ec] text-[#596272]",
                  };
                  return (
                    <tr key={item.id} className="hover:bg-[#fffaf3]">
                      <td className="max-w-md px-4 py-3">
                        <div className="font-semibold text-[#222c3d]">{item.question}</div>
                        <input
                          type="text"
                          value={noteDrafts[item.id] ?? item.admin_note ?? ""}
                          onChange={(e) =>
                            setNoteDrafts((prev) => ({ ...prev, [item.id]: e.target.value }))
                          }
                          placeholder="Ghi chú hướng xử lý (VD: Đã nạp thông báo học bổng 2026)..."
                          className="mt-1.5 w-full rounded-lg border border-[#ebe5dc] bg-[#faf9f6] px-2.5 py-1 text-[11px] text-[#434e60] focus:border-[#d59e78] focus:bg-white focus:outline-none"
                        />
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`rounded-md px-2 py-0.5 text-[11px] font-semibold ${rMeta.cls}`}
                        >
                          {rMeta.label}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-[#434e60]">
                        <div>{item.user_email || "Khách vãng lai"}</div>
                        <div className="font-mono text-[10px] text-[#6b7280]">
                          {new Date(item.created_at).toLocaleString("vi-VN")}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        {item.status === "resolved" ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#e8f3ec] px-2.5 py-0.5 text-[11px] font-semibold text-[#246447]">
                            <CheckCircle2 className="h-3 w-3" /> Đã xử lý
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#fff4ee] px-2.5 py-0.5 text-[11px] font-semibold text-[#8c331f]">
                            <AlertCircle className="h-3 w-3" /> Chưa xử lý
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          type="button"
                          disabled={busyId === item.id}
                          onClick={() => void handleToggleResolve(item)}
                          className="min-h-8 rounded-lg border border-[#e3dfd7] bg-white px-2.5 text-[11px] font-semibold text-[#222c3d] hover:bg-[#e8f3ec] hover:text-[#246447]"
                        >
                          {busyId === item.id ? (
                            <Loader2 className="h-3 w-3 animate-spin" />
                          ) : item.status === "resolved" ? (
                            "Mở lại"
                          ) : (
                            "Lưu & Đánh dấu xong"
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

      {/* Section 2: Detailed User Feedback Log */}
      <div className="overflow-hidden rounded-[18px] border border-[#e6dfd3] bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#ede8e0] bg-[#faf8f4] px-5 py-4">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-extrabold text-[#222c3d]">
              <ThumbsUp className="h-4 w-4 text-[#246447]" />
              Đánh giá chi tiết từ Người dùng ({feedback.length})
            </h3>
            {feedback.length > 0 && (
              <div className="mt-1 flex items-center gap-3 text-[11px] text-[#596272]">
                <span className="font-bold text-[#246447]">👍 {positiveCount} hữu ích</span>
                <span className="font-bold text-[#8c331f]">👎 {negativeCount} chưa hữu ích</span>
                <span className="rounded-full bg-[#e8f3ec] px-2 py-0.5 font-bold text-[#246447]">
                  {positivePct}% hài lòng
                </span>
              </div>
            )}
          </div>
          <div className="flex gap-1.5">
            {(
              [
                { k: "all", label: "Tất cả" },
                { k: "1", label: "Hữu ích (👍)" },
                { k: "-1", label: "Chưa hữu ích (👎)" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.k}
                type="button"
                onClick={() => setRatingFilter(opt.k)}
                className={`min-h-9 rounded-lg border px-3 text-xs font-semibold ${
                  ratingFilter === opt.k
                    ? "border-[#253248] bg-[#253248] text-white"
                    : "border-[#e3dfd7] bg-white text-[#222c3d] hover:bg-[#fff0dd]"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        {feedback.length === 0 ? (
          <div className="p-8 text-center text-xs text-[#596272]">
            Chưa có phản hồi đánh giá nào từ người dùng.
          </div>
        ) : (
          <div className="divide-y divide-[#efebe3]">
            {feedback.map((f) => (
              <div key={f.id} className="p-4 hover:bg-[#fffaf3]">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    {f.rating === 1 ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#e8f3ec] px-2.5 py-0.5 text-xs font-bold text-[#246447]">
                        <ThumbsUp className="h-3 w-3" /> Hữu ích
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#fff4ee] px-2.5 py-0.5 text-xs font-bold text-[#8c331f]">
                        <ThumbsDown className="h-3 w-3" /> Chưa hữu ích
                      </span>
                    )}
                    <span className="text-xs font-semibold text-[#222c3d]">
                      {f.user_email || "Khách vãng lai"}
                    </span>
                    {f.model_name && (
                      <span className="rounded bg-[#f3f1ec] px-2 py-0.5 font-mono text-[10px] text-[#596272]">
                        {f.model_name}
                      </span>
                    )}
                  </div>
                  <span className="font-mono text-[11px] text-[#596272]">
                    {new Date(f.created_at).toLocaleString("vi-VN")}
                  </span>
                </div>
                {f.question && (
                  <p className="mt-2 text-xs font-bold text-[#222c3d]">Câu hỏi: {f.question}</p>
                )}
                {f.answer && (
                  <p className="mt-1 line-clamp-2 text-xs text-[#596272]">Trả lời: {f.answer}</p>
                )}
                {f.comment && (
                  <p className="mt-1.5 rounded-lg bg-[#fff9ed] px-3 py-1.5 text-xs text-[#843e20]">
                    Góp ý: {f.comment}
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
