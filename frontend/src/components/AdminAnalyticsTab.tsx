"use client";

import { useEffect, useState } from "react";
import { BarChart3, ExternalLink, Loader2, ThumbsUp, Timer } from "lucide-react";
import { fetchAnalyticsOverview } from "@/lib/api";
import type { AdminOverviewData } from "@/lib/types";

interface Props {
  token: string;
  initialOverview?: AdminOverviewData | null;
}

const cardCls =
  "rounded-2xl border border-[#e8e2d8] bg-white shadow-[0_1px_4px_rgba(29,40,58,0.04)]";

export default function AdminAnalyticsTab({ token, initialOverview }: Props) {
  const [data, setData] = useState<AdminOverviewData | null>(initialOverview ?? null);
  const [loading, setLoading] = useState(!initialOverview);

  useEffect(() => {
    if (initialOverview) {
      setData(initialOverview);
      setLoading(false);
      return;
    }
    fetchAnalyticsOverview(token)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [token, initialOverview]);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-16 text-sm text-[#596272]">
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-[#9a4524]" /> Đang tải dữ liệu...
      </div>
    );
  }

  if (!data) return null;

  const {
    system: sys,
    traffic,
    feedback: fb,
    recent_chats: recent,
    eval_gate: evalGate,
    clo1_benchmark: clo1,
  } = data;

  return (
    <div className="space-y-6">
      {/* Top 4 KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className={`${cardCls} p-5`}>
          <div className="text-xs font-semibold text-[#667085]">Tổng lượt hỏi đáp</div>
          <div className="mt-1.5 text-2xl font-extrabold tabular-nums text-[#1d283a]">
            {traffic.total_chats}
          </div>
          <div className="mt-1.5 text-xs tabular-nums text-[#667085]">
            Cache: {traffic.total_cache_hits} · Failover:{" "}
            <strong className="text-[#9a4524]">{traffic.total_failovers}</strong>
          </div>
        </div>

        <div className={`${cardCls} p-5`}>
          <div className="flex items-center justify-between text-xs font-semibold text-[#667085]">
            <span>TTFT trung bình</span>
            <Timer className="h-4 w-4 text-[#246447]" />
          </div>
          <div className="mt-1.5 text-2xl font-extrabold tabular-nums text-[#246447]">
            {traffic.avg_ttft_ms} ms
          </div>
          <div className="mt-1.5 text-xs tabular-nums text-[#667085]">
            Tổng phản hồi TB: {traffic.avg_total_latency_ms} ms
          </div>
        </div>

        <div className={`${cardCls} p-5`}>
          <div className="text-xs font-semibold text-[#667085]">Kho tri thức</div>
          <div className="mt-1.5 text-2xl font-extrabold tabular-nums text-[#1d283a]">
            {sys.vector_chunks}{" "}
            <span className="text-xs font-medium text-[#667085]">chunks</span>
          </div>
          <div className="mt-1.5 text-xs tabular-nums text-[#667085]">
            {sys.documents_indexed} văn bản · {sys.graph_nodes} nút / {sys.graph_edges} cạnh
          </div>
        </div>

        <div className={`${cardCls} p-5`}>
          <div className="flex items-center justify-between text-xs font-semibold text-[#667085]">
            <span>Phản hồi</span>
            <ThumbsUp className="h-4 w-4 text-[#345990]" />
          </div>
          <div className="mt-1.5 text-2xl font-extrabold tabular-nums text-[#1d283a]">
            👍 {fb.thumbs_up} / 👎 {fb.thumbs_down}
          </div>
          <div className="mt-1.5 text-xs tabular-nums text-[#667085]">
            AI Keys hoạt động: {sys.providers_healthy}/{sys.providers_total}
          </div>
        </div>
      </div>

      {/* Recent Chat Logs */}
      <div className={`overflow-hidden ${cardCls}`}>
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ece7de] bg-[#faf8f4] px-5 py-3.5">
          <h2 className="text-sm font-bold text-[#1d283a]">
            Lịch sử truy vấn gần nhất ({recent.length})
          </h2>
          {sys.phoenix_url && (
            <a
              href={sys.phoenix_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#e3ddd3] bg-white px-3 py-1.5 text-xs font-semibold text-[#1d283a] transition hover:bg-[#fff0dd]"
            >
              Arize Phoenix <ExternalLink className="h-3.5 w-3.5" />
            </a>
          )}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left font-sans text-[13px] leading-5 text-[#222c3d]">
            <thead className="border-b border-[#ece7de] bg-[#faf8f4] text-[11px] font-semibold uppercase tracking-[0.06em] text-[#667085]">
              <tr>
                <th className="px-5 py-3.5">Câu hỏi</th>
                <th className="whitespace-nowrap px-5 py-3.5">Luồng</th>
                <th className="whitespace-nowrap px-5 py-3.5">Model xử lý</th>
                <th className="whitespace-nowrap px-5 py-3.5">TTFT</th>
                <th className="whitespace-nowrap px-5 py-3.5">Failover</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#f1ede6]">
              {recent.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-5 py-10 text-center text-[13px] text-[#667085]">
                    Chưa có lịch sử truy vấn.
                  </td>
                </tr>
              ) : (
                recent.map((r) => (
                  <tr key={r.id} className="transition-colors hover:bg-[#fcf9f3]">
                    <td className="max-w-md truncate px-5 py-3.5 align-middle font-medium text-[#1d283a]">
                      {r.question}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5 align-middle">
                      <span className="rounded-md bg-[#e7f0fe] px-2.5 py-1 text-xs font-semibold text-[#345990]">
                        {r.route}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5 align-middle text-[#434e60]">
                      {r.model_name || "—"}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5 align-middle font-semibold tabular-nums text-[#246447]">
                      {Math.round(Number(r.ttft_ms ?? 0))} ms
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5 align-middle">
                      {Number(r.failover_triggered) ? (
                        <span className="rounded-md bg-[#fff4e2] px-2.5 py-1 text-xs font-semibold text-[#843e20]">
                          Failover
                        </span>
                      ) : (
                        <span className="text-[#8c857b]">—</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Evaluation Reports */}
      {(evalGate || clo1) && (
        <div className="grid gap-4 lg:grid-cols-2">
          {evalGate && (
            <div className={`${cardCls} p-5 text-[13px]`}>
              <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-[#1d283a]">
                <BarChart3 className="h-4 w-4 text-[#246447]" />
                Báo cáo Evaluation Gate
              </h3>
              <pre className="max-h-72 overflow-auto rounded-xl border border-[#ece7de] bg-[#faf8f4] p-3.5 text-xs text-[#222c3d]">
                {JSON.stringify(evalGate, null, 2)}
              </pre>
            </div>
          )}

          {clo1 && (
            <div className={`${cardCls} p-5 text-[13px]`}>
              <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-[#1d283a]">
                <BarChart3 className="h-4 w-4 text-[#9a4524]" />
                Báo cáo thực nghiệm CLO1
              </h3>
              <pre className="max-h-72 overflow-auto rounded-xl border border-[#ece7de] bg-[#faf8f4] p-3.5 text-xs text-[#222c3d]">
                {JSON.stringify(clo1, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
