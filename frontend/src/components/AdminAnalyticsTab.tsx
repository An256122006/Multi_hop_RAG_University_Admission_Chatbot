"use client";

import { useEffect, useState } from "react";
import { BarChart3, ExternalLink, Loader2, ThumbsUp, Timer } from "lucide-react";
import { fetchAnalyticsOverview } from "@/lib/api";
import type { AdminOverviewData } from "@/lib/types";

interface Props {
  token: string;
  initialOverview?: AdminOverviewData | null;
}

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
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-[#9a4524]" /> Đang tải dữ liệu giám sát
        &amp; KPI...
      </div>
    );
  }

  if (!data) return null;

  const { system: sys, traffic, feedback: fb, recent_chats: recent, eval_gate: evalGate, clo1_benchmark: clo1 } = data;

  return (
    <div className="space-y-6">
      {/* Top 4 KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-[18px] border border-[#e6dfd3] bg-white p-4">
          <div className="text-xs font-medium text-[#596272]">Tổng lượt hỏi đáp</div>
          <div className="mt-1 text-2xl font-extrabold text-[#222c3d]">{traffic.total_chats}</div>
          <div className="mt-1 text-[11px] text-[#596272]">
            Cache hit: {traffic.total_cache_hits} · Auto-failover:{" "}
            <strong className="text-[#9a4524]">{traffic.total_failovers}</strong>
          </div>
        </div>

        <div className="rounded-[18px] border border-[#e6dfd3] bg-white p-4">
          <div className="flex items-center justify-between text-xs font-medium text-[#596272]">
            <span>TTFT TB (KPI ≤ 2500ms)</span>
            <Timer className="h-4 w-4 text-[#246447]" />
          </div>
          <div className="mt-1 text-2xl font-extrabold text-[#246447]">
            {traffic.avg_ttft_ms} ms
          </div>
          <div className="mt-1 text-[11px] text-[#596272]">
            Tổng thời gian TB: {traffic.avg_total_latency_ms} ms
          </div>
        </div>

        <div className="rounded-[18px] border border-[#e6dfd3] bg-white p-4">
          <div className="text-xs font-medium text-[#596272]">Kho tri thức &amp; Đồ thị</div>
          <div className="mt-1 text-2xl font-extrabold text-[#222c3d]">
            {sys.vector_chunks} <span className="text-xs font-normal text-[#596272]">chunks</span>
          </div>
          <div className="mt-1 text-[11px] text-[#596272]">
            {sys.documents_indexed} văn bản · {sys.graph_nodes} nút / {sys.graph_edges} cạnh
          </div>
        </div>

        <div className="rounded-[18px] border border-[#e6dfd3] bg-white p-4">
          <div className="flex items-center justify-between text-xs font-medium text-[#596272]">
            <span>Phản hồi người dùng</span>
            <ThumbsUp className="h-4 w-4 text-[#345990]" />
          </div>
          <div className="mt-1 text-2xl font-extrabold text-[#222c3d]">
            👍 {fb.thumbs_up} / 👎 {fb.thumbs_down}
          </div>
          <div className="mt-1 text-[11px] text-[#596272]">
            AI Keys khỏe: {sys.providers_healthy}/{sys.providers_total}
          </div>
        </div>
      </div>

      {/* Arize Phoenix & Supabase Status Banner */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-[18px] border border-[#c9dcf7] bg-[#e7f0fe]/60 p-4 text-xs">
        <div>
          <strong className="text-[#202a3a]">
            Arize Phoenix LLMOps Tracing &amp; Supabase Vector Store
          </strong>
          <p className="mt-0.5 text-[#434e60]">
            Vector DB: <code className="font-semibold">{sys.vector_store_mode}</code> · Embedding:{" "}
            <code className="font-semibold">{sys.embedding_model}</code>
          </p>
        </div>
        {sys.phoenix_url && (
          <a
            href={sys.phoenix_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex min-h-10 items-center gap-1.5 rounded-xl bg-[#253248] px-3.5 font-bold text-white hover:bg-[#3a4b66]"
          >
            Mở Arize Phoenix Traces <ExternalLink className="h-3.5 w-3.5" />
          </a>
        )}
      </div>

      {/* Evaluation Gate & CLO1 Reports */}
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-[18px] border border-[#e6dfd3] bg-white p-4 text-xs">
          <h3 className="mb-2 flex items-center gap-2 text-sm font-bold text-[#222c3d]">
            <BarChart3 className="h-4 w-4 text-[#246447]" />
            Kết quả Automated Evaluation Gate (CI/CD)
          </h3>
          {evalGate ? (
            <pre className="max-h-72 overflow-auto rounded-xl border border-[#ede8e0] bg-[#faf8f4] p-3 font-mono text-[11px] text-[#222c3d]">
              {JSON.stringify(evalGate, null, 2)}
            </pre>
          ) : (
            <p className="text-[#596272]">
              Chưa có báo cáo Evaluation Gate. Chạy{" "}
              <code>python eval/run_eval_gate.py --tier tier1_pr</code>.
            </p>
          )}
        </div>

        <div className="rounded-[18px] border border-[#e6dfd3] bg-white p-4 text-xs">
          <h3 className="mb-2 flex items-center gap-2 text-sm font-bold text-[#222c3d]">
            <BarChart3 className="h-4 w-4 text-[#9a4524]" />
            Kết quả Thực nghiệm CLO1 (3 Embeddings · 3 RAG · 4 LLMs)
          </h3>
          {clo1 ? (
            <pre className="max-h-72 overflow-auto rounded-xl border border-[#ede8e0] bg-[#faf8f4] p-3 font-mono text-[11px] text-[#222c3d]">
              {JSON.stringify(clo1, null, 2)}
            </pre>
          ) : (
            <p className="text-[#596272]">
              Chưa có báo cáo CLO1. Chạy <code>python eval/benchmark_clo1.py</code>.
            </p>
          )}
        </div>
      </div>

      {/* Recent Chat Logs */}
      <div className="overflow-hidden rounded-[18px] border border-[#e6dfd3] bg-white">
        <div className="border-b border-[#ede8e0] bg-[#faf8f4] px-5 py-3.5 text-sm font-bold text-[#222c3d]">
          Lịch sử Truy vấn gần nhất ({recent.length})
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#faf8f4] text-[11px] font-bold uppercase text-[#596272]">
              <tr>
                <th className="px-4 py-2.5">Câu hỏi</th>
                <th className="px-4 py-2.5">Luồng</th>
                <th className="px-4 py-2.5">Model xử lý</th>
                <th className="px-4 py-2.5">TTFT</th>
                <th className="px-4 py-2.5">Failover</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#efebe3]">
              {recent.map((r) => (
                <tr key={r.id} className="hover:bg-[#fffaf3]">
                  <td className="max-w-md truncate px-4 py-2.5 font-medium text-[#222c3d]">
                    {r.question}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-[11px] font-semibold text-[#345990]">
                    {r.route}
                  </td>
                  <td className="px-4 py-2.5 text-[#434e60]">{r.model_name || "—"}</td>
                  <td className="px-4 py-2.5 font-mono font-semibold text-[#246447]">
                    {Math.round(Number(r.ttft_ms ?? 0))}ms
                  </td>
                  <td className="px-4 py-2.5">
                    {Number(r.failover_triggered) ? (
                      <span className="rounded-md bg-[#fff4e2] px-2 py-0.5 text-[11px] font-semibold text-[#843e20]">
                        Failover
                      </span>
                    ) : (
                      <span className="text-[#8c857b]">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
