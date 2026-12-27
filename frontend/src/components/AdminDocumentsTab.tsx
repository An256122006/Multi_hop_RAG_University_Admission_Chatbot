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
  reindexDocuments,
  replaceDocument,
  uploadDocument,
} from "@/lib/api";
import type { DocumentParentChunk, IndexedDocument } from "@/lib/types";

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

const inputCls =
  "min-h-11 w-full rounded-xl border border-[#dfd9cf] bg-white px-3 text-xs text-[#222c3d]";

export default function AdminDocumentsTab({ token, onChanged }: Props) {
  const [docs, setDocs] = useState<IndexedDocument[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("all");

  // Upload state
  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [docTitle, setDocTitle] = useState("");
  const [docType, setDocType] = useState("admission");
  const [academicYear, setAcademicYear] = useState("2025-2026");
  const [uploading, setUploading] = useState(false);
  const [reindexing, setReindexing] = useState(false);

  // Replace existing document state
  const [replacingId, setReplacingId] = useState<string | null>(null);
  const [replaceFile, setReplaceFile] = useState<File | null>(null);
  const [replacingBusy, setReplacingBusy] = useState(false);

  // Preview chunks drawer state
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
      const summary = await uploadDocument(token, fd);
      const ocrNote =
        summary.ocr_pages && summary.ocr_pages > 0
          ? `, nhận dạng OCR ${summary.ocr_pages} trang`
          : "";
      const charsNote = summary.extracted_chars
        ? `${summary.extracted_chars.toLocaleString("vi-VN")} ký tự (${summary.page_count ?? 1} trang${ocrNote})`
        : `${summary.page_count ?? 1} trang`;
      setStatusMsg(
        `Nạp thành công ${summary.doc_id ?? ""}! Đã chuyển thành ${charsNote} → ${summary.doc_parent_chunks ?? 0} Parent / ${summary.doc_child_chunks ?? 0} Child Chunks (Toàn kho: ${summary.total_parent_chunks}P / ${summary.total_child_chunks}C, Graph: ${summary.graph_nodes} nodes).`
      );
      setFile(null);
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
      const summary = await replaceDocument(token, docId, fd);
      const ocrNote =
        summary.ocr_pages && summary.ocr_pages > 0
          ? `, OCR ${summary.ocr_pages} trang`
          : "";
      setStatusMsg(
        `Đã thay thế ${docId}: trích xuất ${(summary.extracted_chars ?? 0).toLocaleString("vi-VN")} ký tự (${summary.page_count ?? 1} trang${ocrNote}) → ${summary.doc_parent_chunks ?? 0}P / ${summary.doc_child_chunks ?? 0}C trong ${Math.round(summary.elapsed_ms)}ms.`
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
        `Re-index hoàn tất (${summary.elapsed_ms}ms): xử lý ${summary.documents_processed} văn bản thay đổi, bỏ qua ${summary.documents_skipped} văn bản giữ nguyên.`
      );
      await loadDocs();
      onChanged?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Re-index thất bại.");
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
      {/* Compact Stats Strip */}
      <div className="grid gap-3 sm:grid-cols-3">
        <div className="rounded-2xl border border-[#e6dfd3] bg-white px-4 py-3.5">
          <div className="text-[11px] font-bold uppercase tracking-wider text-[#596272]">
            Tổng văn bản chính thức
          </div>
          <div className="mt-1 text-xl font-extrabold text-[#222c3d]">
            {docs.length} <span className="text-xs font-medium text-[#596272]">({totalPages} trang)</span>
          </div>
        </div>
        <div className="rounded-2xl border border-[#e6dfd3] bg-white px-4 py-3.5">
          <div className="text-[11px] font-bold uppercase tracking-wider text-[#596272]">
            Phân đoạn Parent / Child
          </div>
          <div className="mt-1 text-xl font-extrabold text-[#246447]">
            {totalParents}P <span className="text-sm font-bold text-[#596272]">/</span> {totalChildren}C
          </div>
        </div>
        <div className="rounded-2xl border border-[#e6dfd3] bg-white px-4 py-3.5">
          <div className="text-[11px] font-bold uppercase tracking-wider text-[#596272]">
            Cơ chế đồng bộ chỉ mục
          </div>
          <div className="mt-1 text-sm font-extrabold text-[#9a4524]">
            SHA-256 Incremental Re-index
          </div>
          <div className="text-[11px] text-[#596272]">Chỉ lập lại chỉ mục tệp có thay đổi nội dung</div>
        </div>
      </div>

      {/* Upload Form with Drag & Drop */}
      <form
        onSubmit={handleUpload}
        className="rounded-[18px] border border-[#e6dfd3] bg-white p-5 shadow-[0_2px_10px_#32230a06]"
      >
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-extrabold text-[#222c3d]">
              <FileUp className="h-4 w-4 text-[#9a4524]" />
              Nạp mới &amp; Cập nhật Văn bản (Tự động chuyển mọi tệp về chữ &amp; OCR)
            </h3>
            <p className="mt-0.5 text-xs text-[#596272]">
              Hỗ trợ PDF (kể cả bản scan), ảnh chụp, Word, Excel, PowerPoint, CSV, HTML, JSON, RTF,
              Markdown, TXT... Tự động nhận dạng chữ (OCR), tách mục, giữ số trang và đưa vào Kho tài liệu.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={reindexing}
              onClick={() => handleReindex(false)}
              className="inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-[#e3dfd7] bg-[#faf9f6] px-3 text-xs font-semibold text-[#222c3d] hover:bg-[#f8ecdc]"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${reindexing ? "animate-spin" : ""}`} />
              Chỉ lập chỉ mục phần thay đổi
            </button>
            <button
              type="button"
              disabled={reindexing}
              onClick={() => handleReindex(true)}
              className="inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-[#e6c099] bg-[#fff4e2] px-3 text-xs font-semibold text-[#843e20] hover:bg-[#fbedd6]"
            >
              Force Full Re-index
            </button>
          </div>
        </div>

        {/* Drag and Drop Area */}
        <label
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            const dropped = e.dataTransfer.files?.[0];
            if (dropped) setFile(dropped);
          }}
          className={`mb-4 flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-4 py-5 text-center transition ${
            dragOver
              ? "border-[#9a4524] bg-[#fff4e2]"
              : file
                ? "border-[#246447] bg-[#e8f3ec]/50"
                : "border-[#dfd9cf] bg-[#faf9f6] hover:border-[#d59e78] hover:bg-[#fffaf3]"
          }`}
        >
          <UploadCloud className={`h-6 w-6 ${file ? "text-[#246447]" : "text-[#9a4524]"}`} />
          <span className="mt-1.5 text-xs font-bold text-[#222c3d]">
            {file ? `Đã chọn tệp: ${file.name} (${(file.size / 1024).toFixed(1)} KB)` : "Kéo thả tệp vào đây hoặc bấm để chọn tệp văn bản"}
          </span>
          <span className="mt-0.5 text-[11px] text-[#596272]">
            PDF / PDF scan, ảnh (PNG, JPG, WEBP, TIFF), Word (.docx), Excel (.xlsx, .xls, .csv),
            PowerPoint (.pptx), HTML, JSON, XML, RTF, EPUB, Markdown, TXT...
          </span>
          <input
            type="file"
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null);
              e.target.value = "";
            }}
            className="hidden"
          />
        </label>

        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-bold text-[#222c3d]">
              Tiêu đề hiển thị (tùy chọn)
            </label>
            <input
              type="text"
              value={docTitle}
              onChange={(e) => setDocTitle(e.target.value)}
              placeholder="VD: Thông báo học phí HK2 2025-2026"
              className={inputCls}
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-bold text-[#222c3d]">Nhóm tài liệu</label>
            <select
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
              className={inputCls}
            >
              <option value="admission">Đề án &amp; Quy chế Tuyển sinh</option>
              <option value="curriculum">Chương trình Đào tạo &amp; Đề cương</option>
              <option value="handbook">Sổ tay SV &amp; Quy chế Đào tạo</option>
              <option value="faq">FAQ &amp; Thông báo Học vụ</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-bold text-[#222c3d]">Năm học</label>
            <input
              type="text"
              value={academicYear}
              onChange={(e) => setAcademicYear(e.target.value)}
              className={inputCls}
            />
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
          {uploading ? (
            <span className="text-xs text-[#596272]">
              Đang chuyển đổi tệp sang văn bản và lập chỉ mục (PDF scan / ảnh chạy OCR có thể mất
              30 giây – 2 phút)...
            </span>
          ) : (
            <span />
          )}
          <button
            type="submit"
            disabled={!file || uploading}
            className="inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-[#253248] px-4 text-xs font-bold text-white hover:bg-[#3a4b66] disabled:opacity-40"
          >
            {uploading ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <FileUp className="h-3.5 w-3.5" />
            )}
            {uploading ? "Đang xử lý & nhận dạng chữ..." : "Tải lên & Lập chỉ mục ngay"}
          </button>
        </div>

        {statusMsg && (
          <div className="mt-3 flex items-center gap-2 rounded-xl border border-[#c4e2d0] bg-[#e8f3ec] p-3 text-xs font-medium text-[#246447]">
            <CheckCircle2 className="h-4 w-4 shrink-0" /> {statusMsg}
          </div>
        )}
        {error && (
          <div className="mt-3 rounded-xl border border-[#edc1b1] bg-[#fff4ee] p-3 text-xs font-medium text-[#8c331f]">
            {error}
          </div>
        )}
      </form>

      {/* Indexed Document Registry with Search, Category Filters, Preview & Replace */}
      <div className="overflow-hidden rounded-[18px] border border-[#e6dfd3] bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#ede8e0] bg-[#faf8f4] px-5 py-3.5">
          <h3 className="flex items-center gap-2 text-sm font-bold text-[#222c3d]">
            <Database className="h-4 w-4 text-[#345990]" />
            Kho Văn bản &amp; Trạng thái Lập chỉ mục ({filteredDocs.length}/{docs.length})
          </h3>
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[#596272]" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Tìm mã hoặc tên văn bản..."
                className="min-h-9 rounded-lg border border-[#dfd9cf] bg-white pl-8 pr-3 text-xs text-[#222c3d]"
              />
            </div>
            {loading && <Loader2 className="h-4 w-4 animate-spin text-[#596272]" />}
          </div>
        </div>

        {/* Category Filter Pills */}
        <div className="flex flex-wrap gap-1.5 border-b border-[#efebe3] bg-white px-5 py-2.5">
          {DOC_TYPES.map((t) => (
            <button
              key={t.value}
              type="button"
              onClick={() => setTypeFilter(t.value)}
              className={`min-h-8 rounded-full border px-3 text-xs font-semibold transition ${
                typeFilter === t.value
                  ? "border-[#253248] bg-[#253248] text-white"
                  : "border-[#e3dfd7] bg-[#faf9f6] text-[#434e60] hover:bg-[#fff0dd]"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#faf8f4] text-[11px] font-bold uppercase text-[#596272]">
              <tr>
                <th className="px-4 py-2.5">Mã VB</th>
                <th className="px-4 py-2.5">Tên văn bản</th>
                <th className="px-4 py-2.5">Trạng thái</th>
                <th className="px-4 py-2.5">Trang / Chunks</th>
                <th className="px-4 py-2.5">Checksum / Cập nhật</th>
                <th className="px-4 py-2.5 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#efebe3]">
              {filteredDocs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-xs text-[#596272]">
                    Không tìm thấy văn bản nào khớp với bộ lọc hiện tại.
                  </td>
                </tr>
              ) : (
                filteredDocs.map((d) => (
                  <tr key={d.doc_id} className="hover:bg-[#fffaf3]">
                    <td className="px-4 py-3 font-mono font-bold text-[#8d3f1c]">{d.doc_id}</td>
                    <td className="max-w-sm px-4 py-3">
                      <div className="font-semibold text-[#222c3d]">{d.doc_title}</div>
                      <div className="mt-0.5 text-[11px] text-[#596272]">
                        {d.doc_type} · Năm học {d.academic_year}
                      </div>
                      {replacingId === d.doc_id && (
                        <div className="mt-2 flex flex-wrap items-center gap-2 rounded-xl border border-[#e6c099] bg-[#fff9ed] p-2">
                          <input
                            type="file"
                            onChange={(e) => setReplaceFile(e.target.files?.[0] ?? null)}
                            className="max-w-[200px] text-[11px]"
                          />
                          <button
                            type="button"
                            disabled={!replaceFile || replacingBusy}
                            onClick={() => void handleReplaceSubmit(d.doc_id)}
                            className="rounded-lg bg-[#253248] px-2.5 py-1 text-[11px] font-bold text-white disabled:opacity-40"
                          >
                            {replacingBusy ? "Đang thay..." : "Xác nhận thay thế"}
                          </button>
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {d.parent_chunk_count === 0 ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-[#fff4ee] px-2.5 py-0.5 text-[11px] font-semibold text-[#8c331f]">
                          <AlertTriangle className="h-3 w-3" />
                          Chưa có chữ (0 chunk)
                        </span>
                      ) : (
                        <span
                          className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                            (d.index_status ?? "indexed") === "indexed"
                              ? "bg-[#e8f3ec] text-[#246447]"
                              : "bg-[#fff4ee] text-[#8c331f]"
                          }`}
                        >
                          <CheckCircle2 className="h-3 w-3" />
                          {(d.index_status ?? "indexed") === "indexed"
                            ? "Đã lập chỉ mục"
                            : d.index_status}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 font-mono text-[#222c3d]">
                      {d.page_count} tr ·{" "}
                      <span className="font-semibold text-[#246447]">
                        {d.parent_chunk_count}P / {d.child_chunk_count}C
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-[11px] text-[#596272]">
                      <div className="font-mono text-[10px]">#{d.checksum.slice(0, 10)}</div>
                      <div>{new Date(d.indexed_at).toLocaleString("vi-VN")}</div>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => void handlePreviewChunks(d)}
                          className="inline-flex items-center gap-1 rounded-lg border border-[#e3dfd7] bg-white px-2 py-1 text-[11px] font-semibold text-[#345990] hover:bg-[#e7f0fe]"
                          title="Xem các phân đoạn đã lập chỉ mục"
                        >
                          <Eye className="h-3.5 w-3.5" /> Xem
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setReplacingId(replacingId === d.doc_id ? null : d.doc_id);
                            setReplaceFile(null);
                          }}
                          className="inline-flex items-center gap-1 rounded-lg border border-[#e3dfd7] bg-white px-2 py-1 text-[11px] font-semibold text-[#222c3d] hover:bg-[#fff0dd]"
                          title="Thay thế tài liệu cũ bằng bản mới"
                        >
                          <Replace className="h-3.5 w-3.5 text-[#9a4524]" /> Thay thế
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDelete(d.doc_id)}
                          className="rounded-lg p-1.5 text-[#596272] hover:bg-[#fff4ee] hover:text-[#8c331f]"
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

      {/* Document Parent Chunks Inspector Drawer */}
      {previewDoc && (
        <div
          className="fixed inset-0 z-50 flex justify-end bg-[#202a3a]/40 backdrop-blur-[1px]"
          onClick={() => setPreviewDoc(null)}
        >
          <div
            className="flex h-dvh w-full max-w-2xl flex-col bg-[#faf9f6] shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between gap-3 border-b border-[#e6dfd3] bg-white px-5 py-4">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="rounded bg-[#fff0dd] px-2 py-0.5 font-mono text-[11px] font-bold text-[#843e20]">
                    {previewDoc.doc_id}
                  </span>
                  <span className="text-xs text-[#596272]">
                    {previewDoc.parent_chunk_count} Parent Chunks · {previewDoc.page_count} trang
                  </span>
                </div>
                <h4 className="mt-1 truncate text-sm font-extrabold text-[#222c3d]">
                  {previewDoc.doc_title}
                </h4>
              </div>
              <button
                type="button"
                onClick={() => setPreviewDoc(null)}
                className="grid size-9 shrink-0 place-items-center rounded-lg border border-[#e3dfd7] bg-[#faf9f6] text-[#222c3d] hover:bg-[#fff0dd]"
                aria-label="Đóng xem trước"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 space-y-3 overflow-y-auto p-5">
              {previewLoading ? (
                <div className="flex items-center justify-center py-12 text-xs text-[#596272]">
                  <Loader2 className="mr-2 h-4 w-4 animate-spin text-[#9a4524]" /> Đang tải các phân
                  đoạn văn bản...
                </div>
              ) : (
                previewChunks.map((chunk, idx) => (
                  <article
                    key={chunk.parent_id}
                    className="rounded-2xl border border-[#e6dfd3] bg-white p-4 text-xs"
                  >
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 font-bold text-[#9a4524]">
                        <FileText className="h-3.5 w-3.5" />#{idx + 1} · {chunk.section_hierarchy}
                      </span>
                      <span className="rounded-full bg-[#e7f0fe] px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[#345990]">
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
