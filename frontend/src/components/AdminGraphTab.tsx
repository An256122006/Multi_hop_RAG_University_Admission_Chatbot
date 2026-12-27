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
      <form
        onSubmit={handleTraverse}
        className="rounded-[18px] border border-[#e6dfd3] bg-white p-5 shadow-[0_2px_10px_#32230a06]"
      >
        <h3 className="mb-2 flex items-center gap-2 text-sm font-extrabold text-[#222c3d]">
          <GitBranch className="h-4 w-4 text-[#345990]" />
          Kiểm thử Duyệt Đồ thị Đa chặng (GraphRAG Multi-hop Traversal)
        </h3>
        <div className="flex flex-wrap gap-2">
          <input
            type="text"
            value={traverseQuery}
            onChange={(e) => setTraverseQuery(e.target.value)}
            className="min-h-11 min-w-[240px] flex-1 rounded-xl border border-[#dfd9cf] bg-[#faf9f6] px-3.5 text-xs text-[#222c3d]"
            placeholder="Nhập câu hỏi đa bước để xem các đường đi trên đồ thị tri thức PTIT..."
          />
          <button
            type="submit"
            className="min-h-11 rounded-xl bg-[#253248] px-4 text-xs font-bold text-white hover:bg-[#3a4b66]"
          >
            Duyệt Graph
          </button>
        </div>

        {traverseResult && (
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <div className="rounded-xl border border-[#e6dfd3] bg-[#faf8f4] p-3.5 text-xs">
              <div className="mb-1.5 font-bold text-[#345990]">
                Đường đi liên kết ({traverseResult.paths.length})
              </div>
              <ul className="space-y-1 text-[11px] text-[#364052]">
                {traverseResult.paths.map((p, i) => (
                  <li key={i}>• {p}</li>
                ))}
              </ul>
            </div>
            <div className="rounded-xl border border-[#e6dfd3] bg-[#faf8f4] p-3.5 text-xs">
              <div className="mb-1.5 font-bold text-[#246447]">
                Parent Chunks truy hồi xuyên văn bản ({traverseResult.linked_parent_chunks.length})
              </div>
              <ul className="space-y-1 text-[11px] text-[#364052]">
                {traverseResult.linked_parent_chunks.map((c, i) => (
                  <li key={i}>
                    • <strong>{c.doc_id}</strong> (Tr.{c.page_number}): {c.section_hierarchy}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </form>

      {/* Interactive SVG Graph Explorer */}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded-[18px] border border-[#e6dfd3] bg-white p-4 lg:col-span-2">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs text-[#434e60]">
              Tổng đồ thị:{" "}
              <strong className="text-[#222c3d]">{graph?.stats.node_count ?? 0} thực thể</strong> ·{" "}
              <strong className="text-[#222c3d]">{graph?.stats.edge_count ?? 0} cạnh quan hệ</strong>
            </div>
            <div className="relative">
              <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[#596272]" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Lọc nút (CNTT, IELTS, BAS1157...)"
                className="min-h-9 rounded-lg border border-[#dfd9cf] bg-[#faf9f6] pl-8 pr-3 text-xs text-[#222c3d]"
              />
            </div>
          </div>

          <div className="mb-2.5 flex flex-wrap gap-3 text-[11px] font-medium text-[#434e60]">
            {Object.entries(TYPE_COLORS).map(([t, col]) => (
              <span key={t} className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: col }} />
                {t}
              </span>
            ))}
          </div>

          <div className="overflow-hidden rounded-xl border border-[#ede8e0] bg-[#faf8f4]">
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
                      stroke={isSel ? "#202a3a" : "#ffffff"}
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
        <div className="rounded-[18px] border border-[#e6dfd3] bg-white p-4 text-xs">
          <h4 className="mb-3 font-extrabold text-[#222c3d]">Chi tiết Thực thể &amp; Quan hệ</h4>
          {selected ? (
            <div className="space-y-3">
              <div>
                <span className="rounded-md bg-[#fff0dd] px-2 py-0.5 font-mono text-[11px] font-bold text-[#843e20]">
                  {selected.type}
                </span>
                <h5 className="mt-1.5 text-sm font-bold text-[#222c3d]">{selected.label}</h5>
                <p className="font-mono text-[11px] text-[#596272]">ID: {selected.id}</p>
              </div>
              <div className="rounded-xl border border-[#ede8e0] bg-[#faf8f4] p-3">
                <div className="text-[#596272]">
                  Văn bản liên kết:{" "}
                  <strong className="text-[#222c3d]">{selected.doc_ids.join(", ") || "—"}</strong>
                </div>
                <div className="mt-1 text-[#596272]">
                  Parent Chunks gắn kết:{" "}
                  <strong className="text-[#246447]">{selected.chunk_count}</strong>
                </div>
              </div>
              <div>
                <div className="mb-1.5 font-bold text-[#434e60]">
                  Cạnh kết nối ({selectedEdges.length})
                </div>
                <div className="max-h-60 space-y-1.5 overflow-y-auto">
                  {selectedEdges.map((e, i) => (
                    <div
                      key={i}
                      className="rounded-lg border border-[#ede8e0] bg-[#faf8f4] p-2 text-[11px]"
                    >
                      <div className="font-mono font-bold text-[#8d3f1c]">{e.relation}</div>
                      <div className="text-[#222c3d]">
                        {e.source} → {e.target}
                      </div>
                      {e.description && <div className="text-[#596272]">{e.description}</div>}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <p className="leading-relaxed text-[#596272]">
              Nhấp vào bất kỳ nút thực thể nào trên đồ thị bên trái để xem quan hệ đa chặng và các
              văn bản PTIT được liên kết.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
