"use client";

import { AlertTriangle, CheckCircle2, Cpu, GitBranch } from "lucide-react";
import type { PipelineStepLog } from "@/lib/types";

interface PipelineStepperProps {
  steps: PipelineStepLog[];
  graphPaths?: string[];
  isStreaming?: boolean;
}

export default function PipelineStepper({
  steps,
  graphPaths = [],
  isStreaming,
}: PipelineStepperProps) {
  if (!steps.length && !graphPaths.length) return null;

  const totalMs = steps.reduce((acc, s) => acc + (s.latency_ms || 0), 0);

  return (
    <div className="mt-3 rounded-xl border border-[#ece6dc] bg-[#faf8f4] p-3.5 text-xs">
      <div className="mb-2.5 flex items-center justify-between gap-2 text-[#434e60]">
        <span className="flex items-center gap-1.5 font-bold text-[#222c3d]">
          <Cpu className={`h-3.5 w-3.5 text-[#9a4524] ${isStreaming ? "animate-pulse" : ""}`} />
          <span>
            {isStreaming
              ? "Đang tra cứu & suy luận từ tài liệu PTIT..."
              : `Chi tiết quá trình tra cứu (${steps.length} bước · ${Math.round(totalMs)} ms)`}
          </span>
        </span>
      </div>

      {steps.length > 0 && (
        <div className="space-y-2 border-t border-[#ece6dc] pt-2.5">
          {steps.map((s, idx) => (
            <div key={`${s.step}-${idx}`} className="flex items-start justify-between gap-3">
              <div className="flex items-start gap-2">
                {s.status === "fallback" ? (
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#b45309]" />
                ) : (
                  <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#246447]" />
                )}
                <div>
                  <span className="font-semibold text-[#222c3d]">{s.label}</span>
                  {s.detail && <p className="text-[11px] text-[#596272]">{s.detail}</p>}
                </div>
              </div>
              {s.latency_ms > 0 && (
                <span className="shrink-0 font-mono text-[11px] text-[#6b7280]">
                  {Math.round(s.latency_ms)}ms
                </span>
              )}
            </div>
          ))}
        </div>
      )}

      {graphPaths.length > 0 && (
        <div className="mt-3 border-t border-[#ece6dc] pt-2.5">
          <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-bold text-[#345990]">
            <GitBranch className="h-3.5 w-3.5" /> Liên kết giữa các điều khoản
          </div>
          <div className="flex flex-wrap gap-1.5">
            {graphPaths.slice(0, 5).map((p, idx) => (
              <span
                key={idx}
                className="rounded-lg border border-[#d6e4fb] bg-[#eff5ff] px-2 py-1 text-[11px] font-medium text-[#2c4f82]"
              >
                {p}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
