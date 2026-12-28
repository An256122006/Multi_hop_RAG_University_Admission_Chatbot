"use client";

import { useEffect, useState } from "react";
import { GitBranch, Search } from "lucide-react";
import { fetchKnowledgeGraph, previewGraphTraversal } from "@/lib/api";
import type { GraphNode, KnowledgeGraphData } from "@/lib/types";

const TYPE_COLORS: Record<string, string> = {
  Major: "#9a4524",
  AdmissionMethod: "#d97706",
  Certificate: "#246447",
  Course: "#345990",
  TuitionRule: "#51438e",
  RegulationArticle: "#c2410c",
};

const cardCls =
  "rounded-2xl border border-[#e8e2d8] bg-white shadow-[0_1px_4px_rgba(29,40,58,0.04)]";

export default function AdminGraphTab() {
  const [graph, setGraph] = useState<KnowledgeGraphData | null>(null);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<GraphNode | null>(null);
  const [traverseQuery, setTraverseQuery] = useState(
    "IELTS 6.5 ngành Công nghệ thông tin miễn học phần và học phí HK1"
  );
  const [traverseResult, setTraverseResult] = useState<{
    matched_entities: string[];
    paths: string[];
    linked_parent_chunks: Array<{ doc_id: string; section_hierarchy: string; page_number: number }>;
  } | null>(null);

  useEffect(() => {
    fetchKnowledgeGraph(search).then(setGraph).catch(() => {});
  }, [search]);

  const handleTraverse = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!traverseQuery.trim()) return;
    const res = await previewGraphTraversal(traverseQuery);
    setTraverseResult(res);
  };

  const nodes = graph?.nodes ?? [];
  const edges = graph?.edges ?? [];
  const cx = 420;
  const cy = 240;
  const coords = new Map<string, { x: number; y: number }>();
  const types = Array.from(new Set(nodes.map((n) => n.type)));
  nodes.forEach((n, idx) => {
    const groupIdx = types.indexOf(n.type);
    const angle = (idx / Math.max(1, nodes.length)) * Math.PI * 2;
    const radius = 125 + (groupIdx % 3) * 52;
    coords.set(n.id, {
      x: cx + Math.cos(angle) * radius,
      y: cy + Math.sin(angle) * radius * 0.72,
    });
  });

  const selectedEdges = selected
    ? edges.filter((e) => e.source === selected.id || e.target === selected.id)
    : [];

  return (
    <div className="space-y-6">
      {/* Live Multi-hop Traversal Tester */}
      <form onSubmit={handleTraverse} className={`${cardCls} p-5`}>
        <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-[#1d283a]">
          <GitBranch className="h-4 w-4 text-[#345990]" />
          Kiểm thử duyệt đồ thị đa chặng
        </h2>
        <div className="flex flex-wrap gap-2">
          <input
            type="text"
            value={traverseQuery}
            onChange={(e) => setTraverseQuery(e.target.value)}
            className="min-h-10 min-w-[240px] flex-1 rounded-xl border border-[#e3ddd3] bg-[#faf9f6] px-3.5 text-[13px] text-[#222c3d] focus:border-[#9a4524] focus:bg-white focus:outline-none"
            placeholder="Nhập câu hỏi đa bước..."
          />
          <button
            type="submit"
            className="min-h-10 rounded-xl bg-[#1d283a] px-4 text-[13px] font-semibold text-white transition hover:bg-[#31415c]"
          >
            Duyệt đồ thị
          </button>
        </div>

        {traverseResult && (
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <div className="rounded-xl border border-[#ece7de] bg-[#faf8f4] p-4 text-[13px]">
              <div className="mb-2 font-bold text-[#345990] tabular-nums">
                Đường đi liên kết ({traverseResult.paths.length})
              </div>
              <ul className="space-y-1 text-xs text-[#364052]">
                {traverseResult.paths.map((p, i) => (
                  <li key={i}>• {p}</li>
                ))}
              </ul>
            </div>
            <div className="rounded-xl border border-[#ece7de] bg-[#faf8f4] p-4 text-[13px]">
              <div className="mb-2 font-bold text-[#246447] tabular-nums">
                Phân đoạn liên quan ({traverseResult.linked_parent_chunks.length})
              </div>
              <ul className="space-y-1 text-xs text-[#364052]">
                {traverseResult.linked_parent_chunks.map((c, i) => (
                  <li key={i}>
                    • <strong>{c.doc_id}</strong> (Trang {c.page_number}): {c.section_hierarchy}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </form>

      {/* Interactive SVG Graph Explorer */}
      <div className="grid gap-5 lg:grid-cols-3">
        <div className={`${cardCls} p-5 lg:col-span-2`}>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="text-[13px] tabular-nums text-[#596272]">
              <strong className="text-[#1d283a]">{graph?.stats.node_count ?? 0}</strong> thực thể ·{" "}
              <strong className="text-[#1d283a]">{graph?.stats.edge_count ?? 0}</strong> quan hệ
            </div>
            <div className="relative">
              <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-[#667085]" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Lọc thực thể..."
                className="min-h-9 rounded-xl border border-[#e3ddd3] bg-[#faf9f6] pl-8 pr-3 text-[13px] text-[#222c3d] focus:border-[#9a4524] focus:bg-white focus:outline-none"
              />
            </div>
          </div>

          <div className="mb-3 flex flex-wrap gap-3 text-xs font-medium text-[#434e60]">
            {Object.entries(TYPE_COLORS).map(([t, col]) => (
              <span key={t} className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: col }} />
                {t}
              </span>
            ))}
          </div>

          <div className="overflow-hidden rounded-xl border border-[#ece7de] bg-[#faf8f4]">
            <svg viewBox="0 0 840 480" className="h-[420px] w-full">
              {edges.map((e, i) => {
                const s = coords.get(e.source);
                const t = coords.get(e.target);
                if (!s || !t) return null;
                const highlight =
                  selected && (e.source === selected.id || e.target === selected.id);
                return (
                  <line
                    key={i}
                    x1={s.x}
                    y1={s.y}
                    x2={t.x}
                    y2={t.y}
                    stroke={highlight ? "#9a4524" : "#cfc7ba"}
                    strokeWidth={highlight ? 2.2 : 1}
                    strokeOpacity={highlight ? 0.95 : 0.65}
                  />
                );
              })}

              {nodes.map((n) => {
                const pos = coords.get(n.id);
                if (!pos) return null;
                const fill = TYPE_COLORS[n.type] ?? "#596272";
                const isSel = selected?.id === n.id;
                return (
                  <g key={n.id} onClick={() => setSelected(n)} className="cursor-pointer">
                    <circle
                      cx={pos.x}
                      cy={pos.y}
                      r={isSel ? 11 : 7}
                      fill={fill}
                      stroke={isSel ? "#1d283a" : "#ffffff"}
                      strokeWidth={isSel ? 2.5 : 1.5}
                    />
                    <text
                      x={pos.x}
                      y={pos.y + 16}
                      textAnchor="middle"
                      fill="#364052"
                      fontSize="9"
                      fontWeight={isSel ? "700" : "500"}
                    >
                      {n.label.slice(0, 22)}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>
        </div>

        {/* Node Inspector */}
        <div className={`${cardCls} p-5 text-[13px]`}>
          <h3 className="mb-3 text-sm font-bold text-[#1d283a]">Chi tiết thực thể</h3>
          {selected ? (
            <div className="space-y-3">
              <div>
                <span className="rounded-md bg-[#fff0dd] px-2.5 py-0.5 text-xs font-semibold text-[#843e20]">
                  {selected.type}
                </span>
                <h4 className="mt-2 text-sm font-bold text-[#1d283a]">{selected.label}</h4>
                <p className="mt-0.5 text-xs text-[#667085]">{selected.id}</p>
              </div>
              <div className="rounded-xl border border-[#ece7de] bg-[#faf8f4] p-3 text-xs tabular-nums">
                <div className="text-[#596272]">
                  Văn bản:{" "}
                  <strong className="text-[#1d283a]">{selected.doc_ids.join(", ") || "—"}</strong>
                </div>
                <div className="mt-1 text-[#596272]">
                  Phân đoạn liên kết:{" "}
                  <strong className="text-[#246447]">{selected.chunk_count}</strong>
                </div>
              </div>
              <div>
                <div className="mb-2 text-xs font-bold tabular-nums text-[#434e60]">
                  Quan hệ ({selectedEdges.length})
                </div>
                <div className="max-h-60 space-y-1.5 overflow-y-auto">
                  {selectedEdges.map((e, i) => (
                    <div
                      key={i}
                      className="rounded-xl border border-[#ece7de] bg-[#faf8f4] p-2.5 text-xs"
                    >
                      <div className="font-semibold text-[#8d3f1c]">{e.relation}</div>
                      <div className="text-[#1d283a]">
                        {e.source} → {e.target}
                      </div>
                      {e.description && <div className="mt-0.5 text-[#596272]">{e.description}</div>}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <div className="py-12 text-center text-xs text-[#667085]">
              Chọn một nút trên đồ thị để xem chi tiết.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
