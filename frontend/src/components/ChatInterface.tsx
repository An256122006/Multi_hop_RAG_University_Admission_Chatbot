"use client";

import React, { useEffect, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  BookOpen,
  Calculator,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  Sparkles,
} from "lucide-react";
import {
  fetchCurrentUser,
  fetchPublicDocuments,
  fetchPublicModels,
  streamChat,
  submitFeedback,
  type PublicLibrarySource,
} from "@/lib/api";
import { getStoredUser, resolveAvatarUrl } from "@/lib/auth";
import type { ChatResponse, CitationItem, PipelineStepLog, RagMode, UserProfile } from "@/lib/types";
import AnswerMarkdown from "./AnswerMarkdown";
import { EDUGUIDE_TOPICS, EduIcon, OrbitArt } from "./EduGuideArt";
import PipelineStepper from "./PipelineStepper";
import SourceDrawer from "./SourceDrawer";

type Turn = {
  id: string;
  question: string;
  answer: string;
  isStreaming: boolean;
  response?: ChatResponse;
  liveSteps: PipelineStepLog[];
  liveModelInfo?: {
    provider_name: string;
    model_name: string;
    failover_triggered: boolean;
  };
  error?: string;
  rating?: 1 | -1;
};

type Thread = {
  id: string;
  sessionId: string;
  turns: Turn[];
};

const RAG_MODE_OPTIONS: Array<{ value: RagMode; label: string }> = [
  { value: "multihop_graph", label: "Multi-hop + GraphRAG" },
  { value: "hybrid_rerank", label: "Hybrid + Rerank" },
  { value: "naive_dense", label: "Naive Dense" },
];

function ExpandableCitation({
  source,
  number,
  onOpenDrawer,
}: {
  source: {
    title: string;
    academicYear?: string | null;
    section?: string | null;
    page?: number | null;
    excerpt: string;
    url?: string | null;
  };
  number?: number;
  onOpenDrawer?: () => void;
}) {
  const info = [source.academicYear, source.section, source.page ? `Trang ${source.page}` : null]
    .filter(Boolean)
    .join(" · ");
  const url =
    source.url && (/^https:\/\//i.test(source.url) || /^\/(?!\/)/.test(source.url))
      ? source.url
      : null;

  return (
    <details className="min-w-0 rounded-xl border border-[#dedfdc] bg-white">
      <summary className="flex min-h-12 cursor-pointer list-none items-center gap-3 px-3.5 py-2 text-sm font-semibold [&::-webkit-details-marker]:hidden">
        <span className="grid size-7 shrink-0 place-items-center rounded-md bg-[#fff0dd] text-[#8d3f1c]">
          {number ?? <EduIcon name="file" size={15} />}
        </span>
        <span className="min-w-0 flex-1 break-words text-[#222c3d]">
          {source.title}
          {info && <span className="mt-0.5 block text-xs font-normal text-[#596272]">{info}</span>}
        </span>
        <EduIcon name="chev" size={16} className="text-[#596272]" />
      </summary>
      <div className="border-t border-[#efebe3] px-4 py-3.5">
        <div className="rounded-xl border border-[#f0ebe2] bg-[#fcfbf8] p-3.5">
          <AnswerMarkdown content={source.excerpt} compact />
        </div>
        <div className="mt-2.5 flex flex-wrap items-center gap-4">
          {url && (
            <a
              href={url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex min-h-10 items-center gap-2 text-sm font-semibold text-[#8d3f1c] underline"
            >
              Mở tài liệu gốc <EduIcon name="external" size={15} />
            </a>
          )}
          {onOpenDrawer && (
            <button
              type="button"
              onClick={onOpenDrawer}
              className="inline-flex min-h-10 items-center gap-1.5 text-xs font-semibold text-[#253248] underline"
            >
              Xem trong khung đối chiếu
            </button>
          )}
        </div>
      </div>
    </details>
  );
}

export default function ChatInterface() {
  const [threads, setThreads] = useState<Thread[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [view, setView] = useState<"chat" | "library">("chat");
  const [menu, setMenu] = useState(false);
  const [prompt, setPrompt] = useState("");
  const [ragMode, setRagMode] = useState<RagMode>("multihop_graph");
  const [busy, setBusy] = useState(false);
  const [ratingBusy, setRatingBusy] = useState(false);
  const [notice, setNotice] = useState("");

  const [library, setLibrary] = useState<PublicLibrarySource[]>([]);
  const [libraryStatus, setLibraryStatus] = useState<"idle" | "loading" | "ready" | "error">("idle");
  const [category, setCategory] = useState("all");

  const [drawerCitation, setDrawerCitation] = useState<CitationItem | null>(null);
  const [drawerList, setDrawerList] = useState<CitationItem[]>([]);
  const [copiedTurnId, setCopiedTurnId] = useState<string | null>(null);
  const [expandedTraces, setExpandedTraces] = useState<Record<string, boolean>>({});
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(null);
  const [modelSummary, setModelSummary] = useState<{
    active_count: number;
    total_configured: number;
  } | null>(null);

  const inputRef = useRef<HTMLTextAreaElement>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const activeThread = threads.find((t) => t.id === activeId) ?? null;
  const turns = activeThread?.turns ?? [];

  useEffect(() => {
    setCurrentUser(getStoredUser());
    fetchCurrentUser().then((u) => setCurrentUser(u));
    fetchPublicModels()
      .then((res) =>
        setModelSummary({ active_count: res.active_count, total_configured: res.total_configured })
      )
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (view === "chat" && turns.length) {
      endRef.current?.scrollIntoView({ block: "nearest" });
    }
  }, [view, turns.length, busy]);

  function newChat() {
    setActiveId(null);
    setPrompt("");
    setNotice("");
    setView("chat");
    setMenu(false);
    window.scrollTo(0, 0);
    requestAnimationFrame(() => inputRef.current?.focus());
  }

  async function openLibrary() {
    setView("library");
    setMenu(false);
    setLibraryStatus("loading");
    window.scrollTo(0, 0);
    try {
      const sources = await fetchPublicDocuments("all");
      setLibrary(sources);
      setLibraryStatus("ready");
    } catch {
      setLibraryStatus("error");
    }
  }

  function patchTurn(threadId: string, turnId: string, updater: (t: Turn) => Turn) {
    setThreads((items) =>
      items.map((thread) =>
        thread.id === threadId
          ? { ...thread, turns: thread.turns.map((t) => (t.id === turnId ? updater(t) : t)) }
          : thread
      )
    );
  }

  async function ask(value: string, retryTurnId?: string) {
    const question = value.trim();
    if (!question || busy) return;

    const existingThread = threads.find((t) => t.id === activeId);
    const threadId = existingThread?.id ?? `thr_${Date.now()}`;
    const sessionId = existingThread?.sessionId ?? `sess_${Math.random().toString(36).slice(2, 10)}`;
    const turnId = retryTurnId ?? `turn_${Date.now()}`;

    const history = (existingThread?.turns ?? [])
      .filter((t) => t.id !== retryTurnId && t.answer)
      .slice(-4)
      .flatMap((t) => [
        { role: "user" as const, content: t.question },
        { role: "assistant" as const, content: t.answer },
      ]);

    if (retryTurnId && existingThread) {
      patchTurn(threadId, turnId, (t) => ({
        ...t,
        answer: "",
        error: undefined,
        isStreaming: true,
        liveSteps: [],
      }));
    } else {
      const newTurn: Turn = {
        id: turnId,
        question,
        answer: "",
        isStreaming: true,
        liveSteps: [],
      };
      setThreads((items) =>
        existingThread
          ? items.map((item) =>
              item.id === threadId ? { ...item, turns: [...item.turns, newTurn] } : item
            )
          : [{ id: threadId, sessionId, turns: [newTurn] }, ...items]
      );
    }

    setActiveId(threadId);
    setView("chat");
    setPrompt("");
    setBusy(true);
    setNotice("");

    try {
      await streamChat({
        question,
        session_id: sessionId,
        history,
        rag_mode: ragMode,
        onStep: (step) => {
          patchTurn(threadId, turnId, (t) => {
            const filtered = t.liveSteps.filter((s) => s.step !== step.step);
            return { ...t, liveSteps: [...filtered, step] };
          });
        },
        onModelInfo: (info) => {
          patchTurn(threadId, turnId, (t) => ({ ...t, liveModelInfo: info }));
        },
        onToken: (text) => {
          patchTurn(threadId, turnId, (t) => ({ ...t, answer: t.answer + text }));
        },
        onDone: (resp) => {
          patchTurn(threadId, turnId, (t) => ({
            ...t,
            answer: resp.answer,
            isStreaming: false,
            response: resp,
            liveSteps: resp.pipeline_steps,
          }));
        },
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Không thể kết nối máy chủ. Vui lòng thử lại.";
      patchTurn(threadId, turnId, (t) => ({
        ...t,
        isStreaming: false,
        error: msg,
      }));
    } finally {
      setBusy(false);
    }
  }

  async function rate(turn: Turn, rating: 1 | -1) {
    if (!activeThread || turn.rating || ratingBusy || !turn.response) return;
    setRatingBusy(true);
    setNotice("");
    try {
      await submitFeedback({
        chat_log_id: turn.response.chat_log_id,
        session_id: activeThread.sessionId,
        rating,
      });
      patchTurn(activeThread.id, turn.id, (t) => ({ ...t, rating }));
    } catch {
      setNotice("Chưa lưu được đánh giá. Bạn có thể thử lại.");
    } finally {
      setRatingBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void ask(prompt);
  }

  async function copyAnswer(turnId: string, text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedTurnId(turnId);
      window.setTimeout(() => {
        setCopiedTurnId((cur) => (cur === turnId ? null : cur));
      }, 2000);
    } catch {
      // Ignore clipboard permission errors
    }
  }

  const visibleSources = library.filter(
    (source) => category === "all" || source.category === category
  );
  const navClass =
    "flex min-h-11 w-full items-center gap-3 rounded-lg px-3 text-left text-sm font-medium transition hover:bg-[#293549]";

  return (
    <div className="min-h-dvh bg-[#faf9f6] text-[#222c3d] md:grid md:grid-cols-[248px_minmax(0,1fr)] xl:grid-cols-[272px_minmax(0,1fr)]">
      {/* Left Deep Navy EduGuide Sidebar */}
      <aside
        id="workspace-nav"
        className={`${menu ? "flex" : "hidden"} flex-col bg-[#1d283a] px-4 py-5 text-[#e5e9ef] md:sticky md:top-0 md:flex md:h-dvh md:px-5 md:py-7`}
      >
        <div className="mb-8 flex items-center gap-3 px-1">
          <span className="grid size-11 shrink-0 place-items-center rounded-[13px] bg-[#f4ad79] text-[#202a3a]">
            <EduIcon name="cap" size={25} />
          </span>
          <div>
            <div className="text-xl font-extrabold tracking-tight text-white">
              EduGuide<span className="text-[#f4ad79]">.</span>
            </div>
            <div className="mt-0.5 text-sm text-[#b9c5d4]">Trợ lý tuyển sinh</div>
          </div>
        </div>

        <button
          onClick={newChat}
          className="mb-8 flex min-h-12 items-center justify-center gap-2 rounded-xl bg-[#f4ad79] px-2 text-sm font-bold text-[#242c3a] transition hover:bg-[#ffc094]"
        >
          <EduIcon name="plus" size={19} /> Cuộc trò chuyện mới
        </button>

        <p className="mb-2 px-3 text-xs font-bold tracking-[.15em] text-[#b9c5d4]">KHÔNG GIAN</p>
        <nav aria-label="Không gian làm việc" className="space-y-1">
          <button
            aria-current={view === "chat" ? "page" : undefined}
            onClick={() => {
              setView("chat");
              setMenu(false);
            }}
            className={`${navClass} ${view === "chat" ? "bg-[#344158] text-[#ffcfad]" : ""}`}
          >
            <EduIcon name="chat" size={19} /> Trợ lý tư vấn
          </button>
          <button
            aria-current={view === "library" ? "page" : undefined}
            onClick={() => void openLibrary()}
            className={`${navClass} ${view === "library" ? "bg-[#344158] text-[#ffcfad]" : ""}`}
          >
            <EduIcon name="book" size={19} /> Kho tài liệu
          </button>
        </nav>

        <div className="my-6 border-t border-[#3b4659]" />

        <div className="mb-5 min-h-0 flex-1 overflow-y-auto">
          <p className="mb-2 px-3 text-xs font-bold tracking-[.15em] text-[#b9c5d4]">
            LỊCH SỬ PHIÊN NÀY
          </p>
          {threads.length === 0 ? (
            <p className="flex gap-2.5 px-3 py-2 text-sm leading-relaxed text-[#b9c5d4]">
              <EduIcon name="clock" size={17} /> Chưa có cuộc trò chuyện
            </p>
          ) : (
            threads.map((thread) => (
              <button
                key={thread.id}
                onClick={() => {
                  setActiveId(thread.id);
                  setView("chat");
                  setMenu(false);
                  setNotice("");
                  setPrompt("");
                }}
                aria-pressed={activeId === thread.id && view === "chat"}
                className={`${navClass} ${activeId === thread.id && view === "chat" ? "bg-[#344158]" : ""}`}
              >
                <EduIcon name="chat" size={17} />
                <span className="truncate">{thread.turns[0]?.question}</span>
              </button>
            ))
          )}
        </div>

        <div className="flex items-center gap-3 rounded-xl border border-[#455268] p-3">
          <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-[#344158] text-[#ffcfad]">
            <EduIcon name="star" size={17} />
          </span>
          <div className="min-w-0">
            <p className="text-sm font-semibold text-white">PTIT 2025–2026</p>
            <p className="truncate text-xs text-[#b9c5d4]">
              {modelSummary && modelSummary.active_count > 0
                ? "Trợ lý AI đang sẵn sàng"
                : "Tư vấn tuyển sinh & đào tạo"}
            </p>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-h-dvh min-w-0 flex-col">
        {/* Crisp White Header */}
        <header className="flex min-h-[70px] flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-[#e8e4de] bg-white px-4 py-2 sm:px-8 lg:px-10">
          <div className="flex min-w-0 items-center gap-2 text-sm sm:gap-3">
            <button
              className="grid size-11 shrink-0 place-items-center rounded-lg border border-[#e8e4de] md:hidden"
              onClick={() => setMenu(!menu)}
              aria-controls="workspace-nav"
              aria-expanded={menu}
              aria-label={menu ? "Đóng menu" : "Mở menu"}
            >
              <EduIcon name="menu" />
            </button>
            <span className="hidden text-[#596272] sm:inline">Không gian học tập</span>
            <span className="hidden text-[#677181] sm:inline">
              <EduIcon name="chev" size={13} />
            </span>
            <span className="font-bold text-[#222c3d]">
              {view === "chat" ? "Trợ lý tư vấn" : "Kho tài liệu"}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Discreet CLO1 RAG Architecture selector */}
            <select
              aria-label="Chế độ truy xuất RAG"
              value={ragMode}
              onChange={(e) => setRagMode(e.target.value as RagMode)}
              className="hidden min-h-11 rounded-lg border border-[#e3dfd7] bg-[#faf9f6] px-2.5 text-xs font-semibold text-[#222c3d] sm:inline-block"
            >
              {RAG_MODE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>

            {currentUser?.role === "admin" && (
              <Link
                href="/admin"
                className="inline-flex min-h-11 items-center gap-2 whitespace-nowrap rounded-lg border border-[#e3dfd7] px-3 text-sm font-semibold text-[#222c3d] transition hover:bg-[#f9f4ea]"
              >
                <EduIcon name="shield" size={17} /> Quản trị
                <span className="hidden sm:inline">
                  <EduIcon name="external" size={14} />
                </span>
              </Link>
            )}

            {currentUser ? (
              <Link
                href="/account"
                className="inline-flex min-h-11 items-center gap-2 whitespace-nowrap rounded-lg bg-[#253248] px-3 text-sm font-semibold text-white transition hover:bg-[#3a4b66]"
              >
                <span className="grid size-7 shrink-0 place-items-center overflow-hidden rounded-full bg-[#f4ad79] text-xs font-extrabold text-[#202a3a]">
                  {resolveAvatarUrl(currentUser.avatar_url) ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={resolveAvatarUrl(currentUser.avatar_url) ?? ""}
                      alt={currentUser.full_name}
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    currentUser.full_name.charAt(0).toUpperCase()
                  )}
                </span>
                <span className="max-w-[120px] truncate">{currentUser.full_name}</span>
              </Link>
            ) : (
              <>
                <Link
                  href="/register"
                  className="inline-flex min-h-11 items-center whitespace-nowrap rounded-lg border border-[#e3dfd7] px-3 text-sm font-semibold text-[#222c3d] transition hover:bg-[#f9f4ea]"
                >
                  Đăng ký
                </Link>
                <Link
                  href="/login"
                  className="inline-flex min-h-11 items-center whitespace-nowrap rounded-lg bg-[#253248] px-3.5 text-sm font-semibold text-white transition hover:bg-[#3a4b66]"
                >
                  Đăng nhập
                </Link>
              </>
            )}
          </div>
        </header>

        <main
          id="main-content"
          className="mx-auto flex w-full max-w-[1040px] flex-1 flex-col px-4 sm:px-8 lg:px-12"
        >
          {view === "library" ? (
            <section className="py-9 sm:py-12">
              <div className="inline-flex items-center gap-2 rounded-full bg-[#ffeddb] px-3 py-2 text-xs font-bold tracking-wider text-[#813c1c]">
                <EduIcon name="book" size={16} /> NGUỒN THAM KHẢO PTIT 2025–2026
              </div>
              <h1 className="mt-4 text-3xl font-extrabold tracking-tight sm:text-5xl">
                Kho tài liệu
              </h1>
              <p className="mt-3 text-sm leading-relaxed text-[#596272]">
                Đọc các đoạn trích tuyển sinh, chương trình đào tạo và quy chế học vụ chính thức của
                Học viện.
              </p>

              <div className="mt-6 flex flex-wrap gap-2" aria-label="Lọc theo chủ đề">
                {[{ value: "all", label: "Tất cả" }, ...EDUGUIDE_TOPICS].map((item) => (
                  <button
                    key={item.value}
                    onClick={() => setCategory(item.value)}
                    aria-pressed={category === item.value}
                    className={`min-h-11 rounded-lg border px-3.5 text-sm font-semibold transition ${
                      category === item.value
                        ? "border-[#253248] bg-[#253248] text-white"
                        : "border-[#e3dfd7] bg-white text-[#222c3d] hover:bg-[#f8ecdc]"
                    }`}
                  >
                    {item.label}
                  </button>
                ))}
              </div>

              <div className="mt-5 space-y-3">
                {libraryStatus === "loading" ? (
                  <p role="status" className="text-sm text-[#596272]">
                    Đang mở kho tài liệu…
                  </p>
                ) : libraryStatus === "error" ? (
                  <div
                    role="status"
                    className="rounded-xl border border-[#e3dfd7] bg-white p-5 text-sm"
                  >
                    Chưa thể mở kho tài liệu.{" "}
                    <button
                      onClick={() => void openLibrary()}
                      className="min-h-11 font-semibold text-[#8d3f1c] underline"
                    >
                      Thử lại
                    </button>
                  </div>
                ) : visibleSources.length ? (
                  visibleSources.map((source) => (
                    <ExpandableCitation key={source.id} source={source} />
                  ))
                ) : (
                  <div className="rounded-2xl border border-dashed border-[#cfc5b6] bg-white p-7 text-sm">
                    <p className="font-bold">
                      Chưa có tài liệu công khai
                      {category !== "all" ? " cho chủ đề này" : ""}.
                    </p>
                    <p className="mt-2 text-[#596272]">
                      Tài liệu sẽ xuất hiện tại đây sau khi quản trị viên tải lên và lập chỉ mục.
                    </p>
                  </div>
                )}
              </div>
            </section>
          ) : (
            <>
              {turns.length === 0 ? (
                <section className="pt-5 sm:pt-7">
                  {/* Warm Cream Hero Banner with OrbitArt */}
                  <div className="relative isolate overflow-hidden rounded-[24px] border border-[#efdfc4] bg-[#fbedd6] px-5 py-6 sm:px-9 sm:py-8 lg:px-11">
                    <OrbitArt />
                    <div className="relative sm:max-w-[64%]">
                      <span className="inline-flex items-center gap-2 rounded-full border border-[#e6c099] bg-[#fff4e2] px-3 py-1.5 text-xs font-bold tracking-[.1em] text-[#843e20]">
                        <EduIcon name="star" size={14} /> TRỢ LÝ TUYỂN SINH &amp; ĐÀO TẠO
                      </span>
                      <h1 className="mt-4 text-[clamp(1.8rem,3.7vw,3.25rem)] font-extrabold leading-[1.13] tracking-[-.055em] text-[#222c3d]">
                        Chào bạn!
                        <br />
                        Hôm nay bạn muốn <br className="hidden lg:block" />
                        <span className="text-[#9a4524]">tìm hiểu gì?</span>
                      </h1>
                      <p className="mt-3 max-w-sm text-sm leading-[1.65] text-[#4f4a43] sm:text-base">
                        Tra cứu thông tin tuyển sinh, học phí và quy chế đào tạo từ kho tài liệu
                        chính thức PTIT trên EduGuide.
                      </p>
                    </div>
                  </div>

                  {/* Topic Starter Grid */}
                  <div className="mt-5 flex items-center gap-2.5">
                    <span className="text-[#a54d24]">
                      <EduIcon name="star" size={18} />
                    </span>
                    <h2 className="text-base font-extrabold tracking-tight text-[#222c3d]">
                      Bắt đầu với một câu hỏi
                    </h2>
                  </div>

                  <div className="mt-3 grid gap-3 sm:grid-cols-2">
                    {EDUGUIDE_TOPICS.map((topic) => (
                      <button
                        key={topic.value}
                        disabled={busy}
                        onClick={() => void ask(topic.prompt)}
                        className="group flex min-h-[78px] items-center gap-3 rounded-[14px] border border-[#e6e2dc] bg-white px-3.5 py-3 text-left transition hover:border-[#d59e78] hover:bg-[#fffaf3] disabled:opacity-50 sm:gap-3.5"
                      >
                        <span
                          className={`grid size-11 shrink-0 place-items-center rounded-[11px] ${topic.color}`}
                        >
                          <EduIcon name={topic.icon} size={22} />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block text-sm font-bold text-[#222c3d]">
                            {topic.label}
                          </span>
                          <span className="mt-1 line-clamp-2 block text-xs leading-snug text-[#596272]">
                            {topic.prompt}
                          </span>
                        </span>
                        <span className="text-[#697385] transition group-hover:text-[#934421]">
                          <EduIcon name="external" size={16} />
                        </span>
                      </button>
                    ))}
                  </div>
                </section>
              ) : (
                <section aria-label="Cuộc trò chuyện" className="space-y-8 py-6 sm:py-9">
                  {turns.map((turn) => {
                    const resp = turn.response;
                    const citations = resp?.citations ?? [];
                    const traceOpen = Boolean(expandedTraces[turn.id]);
                    const hasTrace =
                      turn.liveSteps.length > 0 || (resp?.graph_paths?.length ?? 0) > 0;

                    return (
                      <article key={turn.id} className="space-y-4">
                        {/* User Question Bubble */}
                        <div className="ml-auto w-fit max-w-[85%] whitespace-pre-wrap break-words rounded-[20px] rounded-br-md border border-[#ebd7ba] bg-[#f7e7cf] px-5 py-3 text-[15px] font-medium leading-relaxed text-[#1d283a] shadow-[0_1px_3px_#32230a0a]">
                          <span className="sr-only">Bạn: </span>
                          {turn.question}
                        </div>

                        {/* EduGuide Editorial Answer Card */}
                        <div className="flex min-w-0 items-start gap-3 sm:gap-4">
                          <span className="mt-0.5 grid size-9 shrink-0 place-items-center rounded-xl bg-[#1d283a] text-[#f4ad79] shadow-sm">
                            <EduIcon name="star" size={17} />
                          </span>

                          <div className="min-w-0 flex-1 rounded-[22px] border border-[#e8e2d8] bg-white px-4 py-4 shadow-[0_4px_20px_#32230a07] sm:px-6 sm:py-5">
                            {/* Clean Editorial Header */}
                            <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-[#f3efe7] pb-2.5">
                              <div className="flex items-center gap-2">
                                <span className="text-sm font-extrabold tracking-tight text-[#1d283a]">
                                  EduGuide
                                </span>
                                {citations.length > 0 && !turn.isStreaming && (
                                  <span className="inline-flex items-center gap-1 rounded-full bg-[#e8f3ec] px-2.5 py-0.5 text-[11px] font-semibold text-[#246447]">
                                    <CheckCircle2 className="h-3 w-3" />
                                    Đối chiếu {citations.length} nguồn
                                  </span>
                                )}
                                {turn.isStreaming && (
                                  <span className="inline-flex items-center gap-1 rounded-full bg-[#fff0dd] px-2.5 py-0.5 text-[11px] font-semibold text-[#8d3f1c]">
                                    <Sparkles className="h-3 w-3 animate-pulse" />
                                    Đang tổng hợp
                                  </span>
                                )}
                              </div>

                              {turn.answer && !turn.isStreaming && (
                                <button
                                  type="button"
                                  onClick={() => void copyAnswer(turn.id, turn.answer)}
                                  className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-semibold text-[#596272] transition hover:bg-[#f7f3ec] hover:text-[#1d283a]"
                                >
                                  {copiedTurnId === turn.id ? (
                                    <>
                                      <Check className="h-3.5 w-3.5 text-[#246447]" />
                                      <span className="text-[#246447]">Đã sao chép</span>
                                    </>
                                  ) : (
                                    <>
                                      <Copy className="h-3.5 w-3.5" />
                                      <span>Sao chép</span>
                                    </>
                                  )}
                                </button>
                              )}
                            </div>

                            {/* Tuition Calculation Summary Highlight Card */}
                            {resp && resp.calculations.length > 0 && (
                              <div className="mb-4 overflow-hidden rounded-2xl border border-[#cce3d5] bg-gradient-to-br from-[#f1faf4] to-[#ffffff] p-4">
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <span className="inline-flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wider text-[#1e6042]">
                                    <Calculator className="h-3.5 w-3.5" />
                                    Ước tính học phí kiểm chứng
                                  </span>
                                  <span className="rounded-full border border-[#cce3d5] bg-white px-2.5 py-0.5 font-mono text-[11px] font-bold text-[#1e6042]">
                                    {resp.calculations[0].formula}
                                  </span>
                                </div>
                                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                                  <div className="rounded-xl border border-[#dcece2] bg-white px-3.5 py-2.5">
                                    <div className="text-[11px] font-semibold text-[#596272]">
                                      Học phí tín chỉ thực học HK1 ({resp.calculations[0].payable_credits_hk1} TC)
                                    </div>
                                    <div className="mt-0.5 text-lg font-extrabold tracking-tight text-[#1b573b]">
                                      {resp.calculations[0].tuition_only_formatted}
                                    </div>
                                  </div>
                                  {resp.calculations[0].exemption_fee_hk1_only_vnd > 0 && (
                                    <div className="rounded-xl border border-[#dcece2] bg-white px-3.5 py-2.5">
                                      <div className="text-[11px] font-semibold text-[#596272]">
                                        Tổng kèm lệ phí miễn tiếng Anh
                                      </div>
                                      <div className="mt-0.5 text-sm font-extrabold text-[#202a3a]">
                                        {resp.calculations[0].total_with_hk1_exemption_fee}{" "}
                                        <span className="text-xs font-medium text-[#596272]">
                                          (1 môn HK1)
                                        </span>
                                      </div>
                                      <div className="text-[11px] text-[#596272]">
                                        Cả {resp.calculations[0].exempt_courses.length} môn:{" "}
                                        <strong className="text-[#202a3a]">
                                          {resp.calculations[0].total_with_all_exemption_fees}
                                        </strong>
                                      </div>
                                    </div>
                                  )}
                                </div>
                              </div>
                            )}

                            {/* Error / Thinking / Rich Markdown Answer Body */}
                            {turn.error ? (
                              <div
                                role="status"
                                className="rounded-xl border border-[#edc1b1] bg-[#fff4ee] px-4 py-3 text-sm text-[#8c331f]"
                              >
                                {turn.error}{" "}
                                <button
                                  type="button"
                                  disabled={busy}
                                  onClick={() => void ask(turn.question, turn.id)}
                                  className="ml-1 font-bold text-[#8d3f1c] underline"
                                >
                                  Thử lại
                                </button>
                              </div>
                            ) : !turn.answer && turn.isStreaming ? (
                              <div role="status" className="flex items-center gap-3 py-3 text-sm text-[#596272]">
                                <span className="flex items-center gap-1">
                                  <span className="size-2 animate-bounce rounded-full bg-[#e8a679] [animation-delay:-0.25s]" />
                                  <span className="size-2 animate-bounce rounded-full bg-[#d9844e] [animation-delay:-0.12s]" />
                                  <span className="size-2 animate-bounce rounded-full bg-[#9a4524]" />
                                </span>
                                <span>Đang tra cứu tài liệu chính thức PTIT và tổng hợp câu trả lời…</span>
                              </div>
                            ) : (
                              <>
                                <AnswerMarkdown
                                  content={turn.answer}
                                  citations={citations}
                                  isStreaming={turn.isStreaming}
                                  onSelectCitation={(c) => {
                                    setDrawerCitation(c);
                                    setDrawerList(citations);
                                  }}
                                />

                                {/* Sleek Compact Source Cards Grid */}
                                {citations.length > 0 && !turn.isStreaming && (
                                  <div className="mt-5 border-t border-[#f0ebe2] pt-4">
                                    <div className="mb-2.5 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[#6a7280]">
                                      <BookOpen className="h-3.5 w-3.5 text-[#9a4524]" />
                                      Nguồn đối chiếu ({citations.length})
                                    </div>
                                    <div className="grid gap-2 sm:grid-cols-2">
                                      {citations.map((c, idx) => (
                                        <button
                                          key={c.citation_id}
                                          type="button"
                                          onClick={() => {
                                            setDrawerCitation(c);
                                            setDrawerList(citations);
                                          }}
                                          className="group flex items-start gap-2.5 rounded-xl border border-[#e9e3d9] bg-[#fcfbf8] p-3 text-left transition hover:border-[#d59e78] hover:bg-[#fff9f0]"
                                        >
                                          <span className="grid size-6 shrink-0 place-items-center rounded-lg bg-[#fff0dd] font-mono text-[11px] font-extrabold text-[#8d3f1c] transition group-hover:bg-[#253248] group-hover:text-white">
                                            {idx + 1}
                                          </span>
                                          <div className="min-w-0 flex-1">
                                            <div className="line-clamp-1 text-xs font-bold text-[#1d283a]">
                                              {c.doc_title}
                                            </div>
                                            <div className="mt-0.5 line-clamp-1 text-[11px] text-[#596272]">
                                              {c.section_hierarchy}
                                            </div>
                                            <div className="mt-1 inline-flex items-center gap-1.5 text-[10.5px] font-semibold text-[#8d3f1c]">
                                              <span>Trang {c.page_number}</span>
                                              <span className="text-[#c8bfb0]">·</span>
                                              <span className="group-hover:underline">
                                                Xem đoạn trích →
                                              </span>
                                            </div>
                                          </div>
                                        </button>
                                      ))}
                                    </div>
                                  </div>
                                )}

                                {/* Clean Footer Actions & Optional Trace Toggle */}
                                {resp && !turn.isStreaming && (
                                  <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-[#f3efe7] pt-3">
                                    <div className="flex items-center gap-1.5 text-xs text-[#596272]">
                                      {turn.rating ? (
                                        <span
                                          role="status"
                                          className="inline-flex items-center gap-1 rounded-full bg-[#e8f3ec] px-2.5 py-1 font-semibold text-[#246447]"
                                        >
                                          <CheckCircle2 className="h-3.5 w-3.5" />
                                          Cảm ơn đánh giá của bạn!
                                        </span>
                                      ) : (
                                        <>
                                          <span className="mr-1 font-medium">Hữu ích?</span>
                                          <button
                                            type="button"
                                            disabled={ratingBusy}
                                            onClick={() => void rate(turn, 1)}
                                            aria-label="Hữu ích"
                                            title="Câu trả lời hữu ích"
                                            className="grid size-8 place-items-center rounded-lg border border-[#e8e2d8] text-[#434e60] transition hover:border-[#c4e2d0] hover:bg-[#e8f3ec] hover:text-[#246447]"
                                          >
                                            <EduIcon name="up" size={15} />
                                          </button>
                                          <button
                                            type="button"
                                            disabled={ratingBusy}
                                            onClick={() => void rate(turn, -1)}
                                            aria-label="Chưa hữu ích"
                                            title="Câu trả lời chưa hữu ích"
                                            className="grid size-8 place-items-center rounded-lg border border-[#e8e2d8] text-[#434e60] transition hover:border-[#edc1b1] hover:bg-[#fff4ee] hover:text-[#8c331f]"
                                          >
                                            <EduIcon name="down" size={15} />
                                          </button>
                                        </>
                                      )}
                                    </div>

                                    {hasTrace && (
                                      <button
                                        type="button"
                                        onClick={() =>
                                          setExpandedTraces((prev) => ({
                                            ...prev,
                                            [turn.id]: !prev[turn.id],
                                          }))
                                        }
                                        className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-semibold text-[#606b7b] transition hover:bg-[#f7f3ec] hover:text-[#1d283a]"
                                      >
                                        <span>
                                          Chi tiết tra cứu ({turn.liveSteps.length} bước)
                                        </span>
                                        {traceOpen ? (
                                          <ChevronUp className="h-3.5 w-3.5" />
                                        ) : (
                                          <ChevronDown className="h-3.5 w-3.5" />
                                        )}
                                      </button>
                                    )}
                                  </div>
                                )}

                                {traceOpen && hasTrace && (
                                  <PipelineStepper
                                    steps={turn.liveSteps}
                                    graphPaths={resp?.graph_paths}
                                    isStreaming={turn.isStreaming}
                                  />
                                )}
                              </>
                            )}
                          </div>
                        </div>
                      </article>
                    );
                  })}
                  {notice && (
                    <p role="status" className="text-sm text-[#8d3f1c]">
                      {notice}
                    </p>
                  )}
                  <div ref={endRef} className="scroll-mb-32" />
                </section>
              )}

              {/* Sticky EduGuide Composer */}
              <div
                className={`${turns.length ? "sticky bottom-0" : ""} mt-auto bg-[#faf9f6] pb-3 pt-5 sm:pb-5`}
              >
                <form
                  onSubmit={submit}
                  className="flex min-h-[65px] items-end gap-2 rounded-[16px] border border-[#ded9d0] bg-white p-2 shadow-[0_3px_14px_#32230a0a] focus-within:border-[#ba754c]"
                >
                  <textarea
                    ref={inputRef}
                    value={prompt}
                    onChange={(event) => setPrompt(event.target.value)}
                    maxLength={1000}
                    rows={1}
                    id="question"
                    aria-label="Câu hỏi của bạn"
                    placeholder="Nhập câu hỏi của bạn về tuyển sinh, học phí, miễn IELTS, môn tiên quyết PTIT..."
                    className="min-h-11 min-w-0 flex-1 resize-y rounded-lg bg-transparent px-3 py-3 text-sm text-[#222c3d] placeholder:text-[#606b7b] focus:outline-none"
                    onKeyDown={(event) => {
                      if (
                        event.key === "Enter" &&
                        !event.shiftKey &&
                        !event.nativeEvent.isComposing
                      ) {
                        event.preventDefault();
                        void ask(prompt);
                      }
                    }}
                  />
                  <button
                    type="submit"
                    aria-label="Gửi câu hỏi"
                    disabled={busy || !prompt.trim()}
                    className="grid size-11 shrink-0 place-items-center rounded-[11px] bg-[#253248] text-white transition hover:bg-[#3a4b66] disabled:bg-[#ede6dd] disabled:text-[#6b5e50]"
                  >
                    <EduIcon name="send" size={21} />
                  </button>
                </form>
                <p className="mt-3 flex items-center justify-center gap-1.5 text-center text-sm leading-relaxed text-[#596272]">
                  <EduIcon name="shield" size={14} /> Đối chiếu thông tin quan trọng với văn bản
                  chính thức.
                </p>
              </div>
            </>
          )}
        </main>
      </div>

      <SourceDrawer
        citation={drawerCitation}
        allCitations={drawerList}
        onSelect={setDrawerCitation}
        onClose={() => setDrawerCitation(null)}
      />
    </div>
  );
}
