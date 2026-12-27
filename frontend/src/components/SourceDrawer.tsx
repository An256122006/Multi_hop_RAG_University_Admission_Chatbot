"use client";

import { BookOpen, ExternalLink, FileText, Hash, X } from "lucide-react";
import type { CitationItem } from "@/lib/types";
import AnswerMarkdown from "./AnswerMarkdown";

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
    <div
      className="fixed inset-0 z-50 flex justify-end bg-[#1d283a]/30 backdrop-blur-[1px]"
      onClick={onClose}
    >
      <aside
        className="flex h-dvh w-full max-w-xl flex-col border-l border-[#e6dfd3] bg-[#faf9f6] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-[#e8e4de] bg-white px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="grid size-9 place-items-center rounded-xl bg-[#fff0dd] text-[#8d3f1c]">
              <BookOpen className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-extrabold text-[#222c3d]">Đối chiếu văn bản gốc</h3>
              <p className="text-xs text-[#596272]">
                Nguồn tham khảo chính thức · Trang {citation.page_number}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-2 text-[#596272] transition hover:bg-[#f8ecdc] hover:text-[#222c3d]"
            aria-label="Đóng khung trích dẫn"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {allCitations.length > 1 && (
          <div className="flex gap-1.5 overflow-x-auto border-b border-[#e8e4de] bg-[#f8f5ef] px-5 py-2.5">
            {allCitations.map((c, idx) => {
              const active = c.citation_id === citation.citation_id;
              return (
                <button
                  key={c.citation_id}
                  type="button"
                  onClick={() => onSelect(c)}
                  className={`shrink-0 rounded-full border px-3 py-1 text-xs font-semibold transition ${
                    active
                      ? "border-[#253248] bg-[#253248] text-white"
                      : "border-[#e3dfd7] bg-white text-[#222c3d] hover:bg-[#fff0dd]"
                  }`}
                >
                  Nguồn {idx + 1} · Tr.{c.page_number}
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
            </div>

            <h4 className="text-sm font-extrabold leading-snug text-[#222c3d]">
              {citation.doc_title}
            </h4>

            <div className="mt-2.5 flex items-start gap-1.5 text-xs font-medium text-[#434e60]">
              <Hash className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#9a4524]" />
              <span>{citation.section_hierarchy}</span>
            </div>

            {citation.source_url && citation.source_url.startsWith("http") && (
              <div className="mt-3 border-t border-[#e8d5b8] pt-2.5">
                <a
                  href={citation.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 text-xs font-bold text-[#8d3f1c] underline underline-offset-2 hover:text-[#202a3a]"
                >
                  Mở tài liệu gốc <ExternalLink className="h-3.5 w-3.5" />
                </a>
              </div>
            )}
          </div>

          <div>
            <div className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[#596272]">
              <FileText className="h-3.5 w-3.5 text-[#9a4524]" />
              Nội dung trích dẫn gốc
            </div>
            <div className="rounded-2xl border border-[#e6dfd3] bg-white p-4">
              <AnswerMarkdown content={citation.excerpt} compact />
            </div>
          </div>
        </div>
      </aside>
    </div>
  );
}
