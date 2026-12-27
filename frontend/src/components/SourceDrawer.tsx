"use client";

import { BookOpen, ExternalLink, FileText, Hash, X } from "lucide-react";
import type { CitationItem } from "@/lib/types";

interface SourceDrawerProps {
  citation: CitationItem | null;
  allCitations: CitationItem[];
  onSelect: (c: CitationItem) => void;
  onClose: () => void;
}

const DOC_TYPE_LABELS: Record<string, string> = {
  admission: "Đề án Tuyển sinh",
  curriculum: "Chương trình Đào tạo",
  handbook: "Quy chế & Sổ tay SV",
  faq: "FAQ & Thông báo Học vụ",
};

export default function SourceDrawer({
  citation,
  allCitations,
  onSelect,
  onClose,
}: SourceDrawerProps) {
  if (!citation) return null;

  return (
    <aside className="fixed inset-y-0 right-0 z-50 flex w-full max-w-lg flex-col border-l border-[#e6dfd3] bg-[#faf9f6] shadow-2xl">
      <div className="flex items-center justify-between border-b border-[#e8e4de] bg-white px-5 py-4">
        <div className="flex items-center gap-2.5">
          <div className="grid size-9 place-items-center rounded-xl bg-[#fff0dd] text-[#8d3f1c]">
            <BookOpen className="h-4 w-4" />
          </div>
          <div>
            <h3 className="text-sm font-bold text-[#222c3d]">Đối chiếu Văn bản Gốc PTIT</h3>
            <p className="text-xs text-[#596272]">
              Trích dẫn kiểm chứng chống ảo giác ([{citation.citation_id}])
            </p>
          </div>
        </div>
        <button
          onClick={onClose}
          className="rounded-lg p-2 text-[#596272] transition hover:bg-[#f8ecdc] hover:text-[#222c3d]"
          aria-label="Đóng khung trích dẫn"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {allCitations.length > 1 && (
        <div className="flex gap-1.5 overflow-x-auto border-b border-[#e8e4de] bg-[#f8f5ef] px-5 py-2.5">
          {allCitations.map((c) => {
            const active = c.citation_id === citation.citation_id;
            return (
              <button
                key={c.citation_id}
                onClick={() => onSelect(c)}
                className={`shrink-0 rounded-lg border px-3 py-1 text-xs font-semibold transition ${
                  active
                    ? "border-[#253248] bg-[#253248] text-white"
                    : "border-[#e3dfd7] bg-white text-[#222c3d] hover:bg-[#fff0dd]"
                }`}
              >
                [{c.citation_id}] {c.doc_id} · Tr.{c.page_number}
              </button>
            );
          })}
        </div>
      )}

      <div className="flex-1 space-y-4 overflow-y-auto p-5">
        <div className="rounded-2xl border border-[#efdfc4] bg-[#fbedd6]/65 p-4">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <span className="rounded-full border border-[#e6c099] bg-[#fff4e2] px-2.5 py-0.5 text-xs font-bold text-[#843e20]">
              {DOC_TYPE_LABELS[citation.doc_type] ?? citation.doc_type}
            </span>
            <span className="rounded-full bg-white px-2.5 py-0.5 text-xs font-medium text-[#4f4a43]">
              Năm học {citation.academic_year}
            </span>
            <span className="rounded-full bg-[#e8f3ec] px-2.5 py-0.5 text-xs font-semibold text-[#246447]">
              Trang {citation.page_number}
            </span>
            <span className="ml-auto text-xs font-medium text-[#596272]">
              Liên quan {(citation.score * 100).toFixed(0)}%
            </span>
          </div>

          <h4 className="text-sm font-bold leading-snug text-[#222c3d]">{citation.doc_title}</h4>

          <div className="mt-2.5 flex items-start gap-1.5 text-xs font-medium text-[#434e60]">
            <Hash className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#9a4524]" />
            <span>{citation.section_hierarchy}</span>
          </div>

          <div className="mt-2.5 flex items-center justify-between text-xs text-[#596272]">
            <span className="font-mono">
              {citation.doc_id} · {citation.parent_id}
            </span>
            {citation.source_url && citation.source_url.startsWith("http") && (
              <a
                href={citation.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 font-semibold text-[#8d3f1c] underline"
              >
                Mở tài liệu gốc <ExternalLink className="h-3 w-3" />
              </a>
            )}
          </div>
        </div>

        <div>
          <div className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[#596272]">
            <FileText className="h-3.5 w-3.5 text-[#9a4524]" />
            Đoạn trích gốc (Parent Chunk)
          </div>
          <blockquote className="whitespace-pre-wrap rounded-2xl border border-[#dedfdc] border-l-4 border-l-[#e8a679] bg-white p-4 text-xs leading-relaxed text-[#364052]">
            {citation.excerpt}
          </blockquote>
        </div>
      </div>
    </aside>
  );
}
