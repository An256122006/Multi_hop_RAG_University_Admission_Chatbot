"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  Eye,
  FileText,
  FileUp,
  Loader2,
  RefreshCw,
  Replace,
  Search,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";
import {
  deleteDocument,
  fetchDocumentChunks,
  fetchDocuments,
  fetchProviders,
  inspectDocument,
  reindexDocuments,
  replaceDocument,
  uploadDocument,
} from "@/lib/api";
import type {
  DocumentInspection,
  DocumentParentChunk,
  IndexedDocument,
  LLMProvider,
} from "@/lib/types";

interface Props {
  token: string;
  onChanged?: () => void;
}

const DOC_TYPES: Array<{ value: string; label: string }> = [
  { value: "all", label: "Tất cả" },
  { value: "admission", label: "Tuyển sinh" },
  { value: "curriculum", label: "Chương trình ĐT" },
  { value: "handbook", label: "Quy chế / Sổ tay" },
  { value: "faq", label: "FAQ / Học vụ" },
];

const DOC_TYPE_LABEL: Record<string, string> = {
  admission: "Tuyển sinh",
  curriculum: "Chương trình ĐT",
  handbook: "Quy chế / Sổ tay",
  faq: "FAQ / Học vụ",
};

const inputCls =
  "min-h-10 w-full rounded-xl border border-[#e3ddd3] bg-white px-3 text-[13px] text-[#222c3d] transition focus:border-[#9a4524] focus:outline-none";

const cardCls =
  "rounded-2xl border border-[#e8e2d8] bg-white shadow-[0_1px_4px_rgba(29,40,58,0.04)]";

export default function AdminDocumentsTab({ token, onChanged }: Props) {
  const [docs, setDocs] = useState<IndexedDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("all");

  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [inspection, setInspection] = useState<DocumentInspection | null>(null);
  const [inspecting, setInspecting] = useState(false);
  const [enableOptionalOcr, setEnableOptionalOcr] = useState(false);
  const [docTitle, setDocTitle] = useState("");
  const [docType, setDocType] = useState("admission");
  const [academicYear, setAcademicYear] = useState("2025-2026");
  const [ocrProviderId, setOcrProviderId] = useState("");
  const [providers, setProviders] = useState<LLMProvider[]>([]);
  const [uploading, setUploading] = useState(false);
  const [reindexing, setReindexing] = useState(false);

  const [replacingId, setReplacingId] = useState<string | null>(null);
  const [replaceFile, setReplaceFile] = useState<File | null>(null);
  const [replacingBusy, setReplacingBusy] = useState(false);

  const [previewDoc, setPreviewDoc] = useState<IndexedDocument | null>(null);
  const [previewChunks, setPreviewChunks] = useState<DocumentParentChunk[]>([]);
  const [previewLoading, setPreviewLoading] = useState(false);

  const loadDocs = useCallback(async () => {
    setLoading(true);
    try {
      setDocs(await fetchDocuments(token));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải danh sách văn bản.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    loadDocs();
  }, [loadDocs]);

  useEffect(() => {
    fetchProviders(token)
      .then((list) => setProviders(list.filter((p) => p.is_enabled && p.status !== "invalid")))
      .catch(() => {});
  }, [token]);

  const filteredDocs = useMemo(() => {
    const q = search.trim().toLowerCase();
    return docs.filter((d) => {
      if (typeFilter !== "all" && d.doc_type !== typeFilter) return false;
      if (!q) return true;
      return (
        d.doc_title.toLowerCase().includes(q) ||
        d.doc_id.toLowerCase().includes(q) ||
        d.academic_year.toLowerCase().includes(q)
      );
    });
  }, [docs, search, typeFilter]);

  const totalPages = docs.reduce((s, d) => s + d.page_count, 0);
  const totalParents = docs.reduce((s, d) => s + d.parent_chunk_count, 0);
  const totalChildren = docs.reduce((s, d) => s + d.child_chunk_count, 0);
  const indexedCount = docs.filter((d) => d.parent_chunk_count > 0).length;

  const handleSelectFile = useCallback(
    async (selected: File | null) => {
      setFile(selected);
      setInspection(null);
      setEnableOptionalOcr(false);
      setError(null);
      setStatusMsg(null);
      if (!selected) return;
      setInspecting(true);
      try {
        const info = await inspectDocument(token, selected);
        setInspection(info);
        setEnableOptionalOcr(info.ocr_mode === "optional" && info.needs_ocr);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Không thể kiểm tra định dạng tệp.");
      } finally {
        setInspecting(false);
      }
    },
    [token]
  );

  const showOcrSelector =
    inspection?.ocr_mode === "required" ||
    (inspection?.ocr_mode === "optional" && enableOptionalOcr);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setError(null);
    setStatusMsg(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("doc_title", docTitle);
      fd.append("doc_type", docType);
      fd.append("academic_year", academicYear);
      const useOcrFlag =
        inspection?.ocr_mode === "none"
          ? "off"
          : inspection?.ocr_mode === "optional"
            ? enableOptionalOcr
              ? "on"
              : "off"
            : "auto";
      fd.append("use_ocr", useOcrFlag);
      if (showOcrSelector && ocrProviderId) {
        fd.append("ocr_provider_id", ocrProviderId);
      }
      const summary = await uploadDocument(token, fd);
      const ocrModelLabel = summary.ocr_model ? ` (${summary.ocr_model})` : "";
      const ocrNote =
        summary.ocr_pages && summary.ocr_pages > 0
          ? `, OCR ${summary.ocr_pages} trang${ocrModelLabel}`
          : "";
      setStatusMsg(
        `Đã nạp ${summary.doc_id ?? ""}: ${(summary.extracted_chars ?? 0).toLocaleString("vi-VN")} ký tự · ${summary.page_count ?? 1} trang${ocrNote} · ${summary.doc_parent_chunks ?? 0}P / ${summary.doc_child_chunks ?? 0}C.`
      );
      setFile(null);
      setInspection(null);
      setEnableOptionalOcr(false);
      setDocTitle("");
      await loadDocs();
      onChanged?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Tải lên thất bại.");
    } finally {
      setUploading(false);
    }
  };

  const handleReplaceSubmit = async (docId: string) => {
    if (!replaceFile) return;
    setReplacingBusy(true);
    setError(null);
    setStatusMsg(null);
    try {
      const fd = new FormData();
      fd.append("file", replaceFile);
      if (ocrProviderId) {
        fd.append("ocr_provider_id", ocrProviderId);
      }
      const summary = await replaceDocument(token, docId, fd);
      const ocrModelLabel = summary.ocr_model ? ` (${summary.ocr_model})` : "";
      const ocrNote =
        summary.ocr_pages && summary.ocr_pages > 0
          ? `, OCR ${summary.ocr_pages} trang${ocrModelLabel}`
          : "";
      setStatusMsg(
        `Đã thay thế ${docId}: ${(summary.extracted_chars ?? 0).toLocaleString("vi-VN")} ký tự · ${summary.page_count ?? 1} trang${ocrNote} · ${summary.doc_parent_chunks ?? 0}P / ${summary.doc_child_chunks ?? 0}C.`
      );
      setReplacingId(null);
      setReplaceFile(null);
      await loadDocs();
      onChanged?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Thay thế văn bản thất bại.");
    } finally {
      setReplacingBusy(false);
    }
  };

  const handleReindex = async (force: boolean) => {
    setReindexing(true);
    setError(null);
    setStatusMsg(null);
    try {
      const summary = await reindexDocuments(token, force);
      setStatusMsg(
        `Lập chỉ mục hoàn tất: ${summary.documents_processed} văn bản cập nhật, ${summary.documents_skipped} văn bản giữ nguyên.`
      );
      await loadDocs();
      onChanged?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Lập chỉ mục thất bại.");
    } finally {
      setReindexing(false);
    }
  };

  const handleDelete = async (docId: string) => {
    if (!confirm(`Xóa văn bản ${docId} khỏi kho tri thức?`)) return;
    try {
      await deleteDocument(token, docId);
      await loadDocs();
      onChanged?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Xóa văn bản thất bại.");
    }
  };

  const handlePreviewChunks = async (doc: IndexedDocument) => {
    setPreviewDoc(doc);
    setPreviewChunks([]);
    setPreviewLoading(true);
    try {
      const res = await fetchDocumentChunks(token, doc.doc_id);
      setPreviewChunks(res.parent_chunks);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể đọc chi tiết phân đoạn.");
      setPreviewDoc(null);
    } finally {
      setPreviewLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Compact KPI Strip */}
      <div className="grid gap-4 sm:grid-cols-3">
        <div className={`${cardCls} px-5 py-4`}>
          <div className="text-xs font-semibold text-[#667085]">Tổng văn bản</div>
          <div className="mt-1 text-2xl font-extrabold tabular-nums text-[#1d283a]">
            {docs.length}{" "}
            <span className="text-xs font-medium text-[#667085]">({totalPages} trang)</span>
          </div>
        </div>
        <div className={`${cardCls} px-5 py-4`}>
          <div className="text-xs font-semibold text-[#667085]">Phân đoạn Parent / Child</div>
          <div className="mt-1 text-2xl font-extrabold tabular-nums text-[#246447]">
            {totalParents}P <span className="text-base font-medium text-[#8c857b]">/</span>{" "}
            {totalChildren}C
          </div>
        </div>
        <div className={`${cardCls} px-5 py-4`}>
          <div className="text-xs font-semibold text-[#667085]">Sẵn sàng tra cứu</div>
          <div className="mt-1 text-2xl font-extrabold tabular-nums text-[#9a4524]">
            {indexedCount}
            <span className="text-base font-medium text-[#8c857b]">/{docs.length}</span>
          </div>
        </div>
      </div>

      {/* Upload Form */}
      <form onSubmit={handleUpload} className={`${cardCls} p-5`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 className="flex items-center gap-2 text-sm font-bold text-[#1d283a]">
            <FileUp className="h-4 w-4 text-[#9a4524]" />
            Tải lên &amp; Lập chỉ mục tài liệu
          </h2>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={reindexing}
              onClick={() => handleReindex(false)}
              className="inline-flex min-h-9 items-center gap-1.5 rounded-xl border border-[#e3ddd3] bg-[#faf9f6] px-3 text-xs font-semibold text-[#222c3d] transition hover:bg-[#f5ede0]"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${reindexing ? "animate-spin" : ""}`} />
              Lập chỉ mục phần thay đổi
            </button>
            <button
              type="button"
              disabled={reindexing}
              onClick={() => handleReindex(true)}
              className="inline-flex min-h-9 items-center gap-1.5 rounded-xl border border-[#e6c099] bg-[#fff4e2] px-3 text-xs font-semibold text-[#843e20] transition hover:bg-[#fbedd6]"
            >
              Lập lại toàn bộ
            </button>
          </div>
        </div>

        {/* Drag and Drop Zone */}
        <label
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            const dropped = e.dataTransfer.files?.[0] ?? null;
            if (dropped) void handleSelectFile(dropped);
          }}
          className={`mb-4 flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-4 py-6 text-center transition ${
            dragOver
              ? "border-[#9a4524] bg-[#fff4e2]"
              : file
                ? "border-[#246447] bg-[#edf7f1]"
                : "border-[#dfd9cf] bg-[#faf9f6] hover:border-[#d59e78] hover:bg-[#fffaf3]"
          }`}
        >
          <UploadCloud className={`h-6 w-6 ${file ? "text-[#246447]" : "text-[#9a4524]"}`} />
          <span className="mt-2 text-[13px] font-semibold text-[#1d283a]">
            {file
              ? `${file.name} (${(file.size / 1024).toFixed(1)} KB)`
              : "Kéo thả tệp vào đây hoặc bấm để chọn tệp"}
          </span>
          <input
            type="file"
            onChange={(e) => {
              void handleSelectFile(e.target.files?.[0] ?? null);
              e.target.value = "";
            }}
            className="hidden"
          />
        </label>

        {/* Auto-detected OCR classification strip */}
        {(inspecting || inspection) && (
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#ece7de] bg-[#faf8f4] px-3.5 py-2.5 text-[13px]">
            {inspecting ? (
              <span className="inline-flex items-center gap-2 text-[#596272]">
                <Loader2 className="h-4 w-4 animate-spin text-[#9a4524]" />
                Đang kiểm tra tệp...
              </span>
            ) : (
              inspection && (
                <>
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                        inspection.ocr_mode === "none"
                          ? "bg-[#e8f3ec] text-[#246447]"
                          : inspection.ocr_mode === "required"
                            ? "bg-[#fff4e2] text-[#843e20]"
                            : "bg-[#e7f0fe] text-[#345990]"
                      }`}
                    >
                      {inspection.ocr_mode === "none"
                        ? "Không cần OCR"
                        : inspection.ocr_mode === "required"
                          ? "Bắt buộc dùng OCR"
                          : "OCR tùy chọn"}
                    </span>
                    <span className="text-[#222c3d]">{inspection.summary}</span>
                  </div>
                  {inspection.ocr_mode === "optional" && (
                    <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-semibold text-[#1d283a]">
                      <input
                        type="checkbox"
                        checked={enableOptionalOcr}
                        onChange={(e) => setEnableOptionalOcr(e.target.checked)}
                        className="size-4 rounded border-[#cfc7ba] accent-[#1d283a]"
                      />
                      Chạy OCR cho {inspection.scan_pages} trang ảnh
                    </label>
                  )}
                </>
              )
            )}
          </div>
        )}

        <div className={`grid gap-3 sm:grid-cols-2 ${showOcrSelector ? "lg:grid-cols-4" : "lg:grid-cols-3"}`}>
          <div>
            <label className="mb-1 block text-xs font-semibold text-[#344054]">Tiêu đề hiển thị</label>
            <input
              type="text"
              value={docTitle}
              onChange={(e) => setDocTitle(e.target.value)}
              placeholder="VD: Thông báo tuyển sinh 2026"
              className={inputCls}
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-[#344054]">Nhóm tài liệu</label>
            <select
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
              className={inputCls}
            >
              <option value="admission">Đề án &amp; Quy chế Tuyển sinh</option>
              <option value="curriculum">Chương trình Đào tạo</option>
              <option value="handbook">Sổ tay SV &amp; Quy chế Đào tạo</option>
              <option value="faq">FAQ &amp; Thông báo Học vụ</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-[#344054]">Năm học</label>
            <input
              type="text"
              value={academicYear}
              onChange={(e) => setAcademicYear(e.target.value)}
              className={inputCls}
            />
          </div>
          {showOcrSelector && (
            <div>
              <label className="mb-1 block text-xs font-semibold text-[#344054]">Model OCR</label>
              <select
                value={ocrProviderId}
                onChange={(e) => setOcrProviderId(e.target.value)}
                className={inputCls}
              >
                <option value="">Tự động (mọi model đọc ảnh)</option>
                {providers.map((p) => (
                  <option key={p.id} value={p.id}>
                    #{p.priority} · {p.name} ({p.model_name})
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        <div className="mt-4 flex justify-end">
          <button
            type="submit"
            disabled={!file || uploading}
            className="inline-flex min-h-10 items-center gap-1.5 rounded-xl bg-[#1d283a] px-4 text-[13px] font-semibold text-white transition hover:bg-[#31415c] disabled:opacity-40"
          >
            {uploading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <FileUp className="h-4 w-4" />
            )}
            {uploading ? "Đang xử lý & lập chỉ mục..." : "Tải lên & Lập chỉ mục"}
          </button>
        </div>

        {statusMsg && (
          <div className="mt-3 flex items-center gap-2 rounded-xl border border-[#c4e2d0] bg-[#edf7f1] px-3.5 py-2.5 text-[13px] font-medium text-[#246447]">
            <CheckCircle2 className="h-4 w-4 shrink-0" /> {statusMsg}
          </div>
        )}
        {error && (
          <div className="mt-3 rounded-xl border border-[#edc1b1] bg-[#fff4ee] px-3.5 py-2.5 text-[13px] font-medium text-[#8c331f]">
            {error}
          </div>
        )}
      </form>

      {/* Documents Registry Table */}
      <div className={`overflow-hidden ${cardCls}`}>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#ece7de] bg-[#faf8f4] px-5 py-3.5">
          <h2 className="flex items-center gap-2 text-sm font-bold text-[#1d283a]">
            <Database className="h-4 w-4 text-[#345990]" />
            Danh sách văn bản ({filteredDocs.length}/{docs.length})
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-[#667085]" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Tìm mã hoặc tên văn bản..."
                className="min-h-9 rounded-xl border border-[#e3ddd3] bg-white pl-8 pr-3 text-[13px] text-[#222c3d] focus:border-[#9a4524] focus:outline-none"
              />
            </div>
            {loading && <Loader2 className="h-4 w-4 animate-spin text-[#667085]" />}
          </div>
        </div>

        {/* Category Filter Pills */}
        <div className="flex flex-wrap gap-1.5 border-b border-[#f1ede6] bg-white px-5 py-2.5">
          {DOC_TYPES.map((t) => (
            <button
              key={t.value}
              type="button"
              onClick={() => setTypeFilter(t.value)}
              className={`min-h-8 rounded-full border px-3 text-xs font-semibold transition ${
                typeFilter === t.value
                  ? "border-[#1d283a] bg-[#1d283a] text-white"
                  : "border-[#e3ddd3] bg-[#faf9f6] text-[#434e60] hover:bg-[#fff0dd]"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left font-sans text-[13px] leading-5 text-[#222c3d]">
            <thead className="border-b border-[#ece7de] bg-[#faf8f4] text-[11px] font-semibold uppercase tracking-[0.06em] text-[#667085]">
              <tr>
                <th className="whitespace-nowrap px-5 py-3.5">Mã văn bản</th>
                <th className="px-5 py-3.5">Tên văn bản</th>
                <th className="whitespace-nowrap px-5 py-3.5">Trạng thái</th>
                <th className="whitespace-nowrap px-5 py-3.5">Trang / Chunks</th>
                <th className="whitespace-nowrap px-5 py-3.5">Cập nhật</th>
                <th className="whitespace-nowrap px-5 py-3.5 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#f1ede6]">
              {filteredDocs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-10 text-center text-[13px] text-[#667085]">
                    Không tìm thấy văn bản nào.
                  </td>
                </tr>
              ) : (
                filteredDocs.map((d) => (
                  <tr key={d.doc_id} className="transition-colors hover:bg-[#fcf9f3]">
                    <td className="whitespace-nowrap px-5 py-3.5 align-middle font-semibold text-[#8d3f1c] tabular-nums">
                      {d.doc_id}
                    </td>
                    <td className="max-w-sm px-5 py-3.5 align-middle">
                      <div className="font-semibold text-[#1d283a]">{d.doc_title}</div>
                      <div className="mt-0.5 text-xs text-[#667085] tabular-nums">
                        {DOC_TYPE_LABEL[d.doc_type] ?? d.doc_type} · Năm học {d.academic_year}
                      </div>
                      {replacingId === d.doc_id && (
                        <div className="mt-2.5 flex flex-wrap items-center gap-2 rounded-xl border border-[#e6c099] bg-[#fff9ed] p-2.5">
                          <input
                            type="file"
                            onChange={(e) => setReplaceFile(e.target.files?.[0] ?? null)}
                            className="max-w-[220px] text-xs"
                          />
                          <button
                            type="button"
                            disabled={!replaceFile || replacingBusy}
                            onClick={() => void handleReplaceSubmit(d.doc_id)}
                            className="rounded-lg bg-[#1d283a] px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-40"
                          >
                            {replacingBusy ? "Đang thay..." : "Xác nhận"}
                          </button>
                        </div>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5 align-middle">
                      {d.parent_chunk_count === 0 ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-[#fff4ee] px-2.5 py-1 text-xs font-semibold text-[#8c331f]">
                          <AlertTriangle className="h-3.5 w-3.5" />
                          Chưa có chữ
                        </span>
                      ) : (
                        <span
                          className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${
                            (d.index_status ?? "indexed") === "indexed"
                              ? "bg-[#e8f3ec] text-[#246447]"
                              : "bg-[#fff4ee] text-[#8c331f]"
                          }`}
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          {(d.index_status ?? "indexed") === "indexed"
                            ? "Đã lập chỉ mục"
                            : d.index_status}
                        </span>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5 align-middle tabular-nums text-[#222c3d]">
                      <span>{d.page_count} trang</span>
                      <span className="mx-1.5 text-[#c7c0b5]">·</span>
                      <span className="font-semibold text-[#246447]">
                        {d.parent_chunk_count}P / {d.child_chunk_count}C
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5 align-middle tabular-nums text-[#596272]">
                      {new Date(d.indexed_at).toLocaleString("vi-VN")}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5 align-middle text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => void handlePreviewChunks(d)}
                          className="inline-flex items-center gap-1 rounded-lg border border-[#e3ddd3] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#345990] transition hover:bg-[#e7f0fe]"
                        >
                          <Eye className="h-3.5 w-3.5" /> Xem
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setReplacingId(replacingId === d.doc_id ? null : d.doc_id);
                            setReplaceFile(null);
                          }}
                          className="inline-flex items-center gap-1 rounded-lg border border-[#e3ddd3] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#222c3d] transition hover:bg-[#fff0dd]"
                        >
                          <Replace className="h-3.5 w-3.5 text-[#9a4524]" /> Thay thế
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDelete(d.doc_id)}
                          className="rounded-lg p-1.5 text-[#667085] transition hover:bg-[#fff4ee] hover:text-[#8c331f]"
                          title="Xóa văn bản"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Parent Chunks Inspector Drawer */}
      {previewDoc && (
        <div
          className="fixed inset-0 z-50 flex justify-end bg-[#1b2638]/40 backdrop-blur-[1px]"
          onClick={() => setPreviewDoc(null)}
        >
          <div
            className="flex h-dvh w-full max-w-2xl flex-col bg-[#faf9f6] shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between gap-3 border-b border-[#e8e2d8] bg-white px-5 py-4">
              <div className="min-w-0">
                <div className="flex items-center gap-2 text-xs tabular-nums">
                  <span className="rounded-md bg-[#fff0dd] px-2 py-0.5 font-bold text-[#843e20]">
                    {previewDoc.doc_id}
                  </span>
                  <span className="text-[#667085]">
                    {previewDoc.parent_chunk_count} phân đoạn · {previewDoc.page_count} trang
                  </span>
                </div>
                <h4 className="mt-1 truncate text-sm font-bold text-[#1d283a]">
                  {previewDoc.doc_title}
                </h4>
              </div>
              <button
                type="button"
                onClick={() => setPreviewDoc(null)}
                className="grid size-9 shrink-0 place-items-center rounded-xl border border-[#e3ddd3] bg-[#faf9f6] text-[#222c3d] hover:bg-[#fff0dd]"
                aria-label="Đóng"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 space-y-3 overflow-y-auto p-5">
              {previewLoading ? (
                <div className="flex items-center justify-center py-12 text-[13px] text-[#667085]">
                  <Loader2 className="mr-2 h-4 w-4 animate-spin text-[#9a4524]" /> Đang tải nội
                  dung...
                </div>
              ) : (
                previewChunks.map((chunk, idx) => (
                  <article
                    key={chunk.parent_id}
                    className="rounded-2xl border border-[#e8e2d8] bg-white p-4 text-[13px]"
                  >
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 font-semibold text-[#9a4524] tabular-nums">
                        <FileText className="h-3.5 w-3.5" />#{idx + 1} · {chunk.section_hierarchy}
                      </span>
                      <span className="rounded-full bg-[#e7f0fe] px-2.5 py-0.5 text-xs font-semibold tabular-nums text-[#345990]">
                        Trang {chunk.page_number}
                      </span>
                    </div>
                    <pre className="whitespace-pre-wrap font-sans leading-relaxed text-[#364052]">
                      {chunk.text}
                    </pre>
                  </article>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
