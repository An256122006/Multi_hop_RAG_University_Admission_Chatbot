"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronRight, Cpu } from "lucide-react";
import type { PipelineStepLog } from "@/lib/types";

interface PipelineStepperProps {
  steps: PipelineStepLog[];
  isStreaming?: boolean;
}

export default function PipelineStepper({ steps, isStreaming }: PipelineStepperProps) {
  const [expanded, setExpanded] = useState(Boolean(isStreaming));

  if (!steps.length) return null;

  const totalMs = steps.reduce((acc, s) => acc + (s.latency_ms || 0), 0);

  return (
    <div className="mb-3 rounded-xl border border-[#ece6dc] bg-[#faf8f4] text-xs">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between px-3 py-2 text-left text-[#434e60] transition hover:text-[#222c3d]"
      >
        <span className="flex items-center gap-2 font-semibold">
          <Cpu className={`h-3.5 w-3.5 text-[#9a4524] ${isStreaming ? "animate-pulse" : ""}`} />
          <span>
            {isStreaming
              ? "Đang suy luận Multi-hop RAG & tra cứu văn bản..."
              : `Luồng suy luận Multi-hop RAG (${steps.length} bước · ${Math.round(totalMs)} ms)`}
          </span>
        </span>
        {expanded ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
      </button>

      {expanded && (
        <div className="space-y-1.5 border-t border-[#ece6dc] px-3 py-2.5">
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
    </div>
  );
}
