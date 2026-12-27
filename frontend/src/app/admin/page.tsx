"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  BarChart3,
  Database,
  GitBranch,
  KeyRound,
  LayoutDashboard,
  Loader2,
  LogOut,
  MessageSquareWarning,
  RefreshCw,
  ShieldAlert,
  Users,
} from "lucide-react";
import { fetchAnalyticsOverview, fetchCurrentUser, logoutAccount } from "@/lib/api";
import { getAccessToken, resolveAvatarUrl } from "@/lib/auth";
import type { AdminOverviewData, UserProfile } from "@/lib/types";
import AdminAnalyticsTab from "@/components/AdminAnalyticsTab";
import AdminDocumentsTab from "@/components/AdminDocumentsTab";
import AdminFeedbackUnansweredTab from "@/components/AdminFeedbackUnansweredTab";
import AdminGraphTab from "@/components/AdminGraphTab";
import AdminOverviewTab, { type AdminTabKey } from "@/components/AdminOverviewTab";
import AdminProvidersTab from "@/components/AdminProvidersTab";
import AdminUsersTab from "@/components/AdminUsersTab";
import AuthScreen from "@/components/AuthScreen";
import { EduIcon } from "@/components/EduGuideArt";

const VALID_TABS: AdminTabKey[] = [
  "overview",
  "documents",
  "providers",
  "feedback",
  "users",
  "graph",
  "analytics",
];

const TAB_LABELS: Record<AdminTabKey, string> = {
  overview: "Tổng quan hệ thống",
  documents: "Kho tài liệu & Lập chỉ mục",
  providers: "AI Models & API Keys",
  feedback: "Phản hồi & Câu hỏi chưa trả lời",
  users: "Tài khoản & Phân quyền",
  graph: "Đồ thị GraphRAG",
  analytics: "KPI, Phoenix & CLO1",
};

export default function AdminPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [token, setToken] = useState("");
  const [checking, setChecking] = useState(true);
  const [activeTab, setActiveTab] = useState<AdminTabKey>("overview");
  const [menuOpen, setMenuOpen] = useState(false);

  // Live overview state shared across Dashboard + Sidebar badges
  const [overview, setOverview] = useState<AdminOverviewData | null>(null);
  const [refreshingOverview, setRefreshingOverview] = useState(false);

  // Read initial ?tab= query on mount (client-safe without Suspense boundary issues)
  useEffect(() => {
    if (typeof window === "undefined") return;
    const tabParam = new URLSearchParams(window.location.search).get("tab") as AdminTabKey | null;
    if (tabParam && VALID_TABS.includes(tabParam)) {
      setActiveTab(tabParam);
    }
  }, []);

  const selectTab = useCallback((tab: AdminTabKey) => {
    setActiveTab(tab);
    setMenuOpen(false);
    if (typeof window !== "undefined") {
      const url = new URL(window.location.href);
      if (tab === "overview") url.searchParams.delete("tab");
      else url.searchParams.set("tab", tab);
      window.history.replaceState({}, "", url.toString());
    }
  }, []);

  const refreshOverview = useCallback(async (authToken?: string) => {
    setRefreshingOverview(true);
    try {
      const data = await fetchAnalyticsOverview(authToken);
      setOverview(data);
    } catch {
      // Non-blocking
    } finally {
      setRefreshingOverview(false);
    }
  }, []);

  useEffect(() => {
    fetchCurrentUser()
      .then((u) => {
        setUser(u);
        const tk = getAccessToken() ?? "";
        setToken(tk);
        if (u && u.role === "admin") {
          void refreshOverview(tk);
        }
      })
      .finally(() => setChecking(false));
  }, [refreshOverview]);

  const handleLogout = async () => {
    await logoutAccount();
    setUser(null);
    setToken("");
    setOverview(null);
    router.push("/login");
  };

  if (checking) {
    return (
      <main className="flex min-h-dvh items-center justify-center bg-[#faf9f6] text-sm text-[#596272]">
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-[#9a4524]" /> Đang kiểm tra phiên Quản
        trị (JWT RBAC)...
      </main>
    );
  }

  // Not signed in -> show EduGuide Email + Password Auth Screen
  if (!user) {
    return <AuthScreen mode="login" redirectTo="/admin" />;
  }

  // Signed in as Student -> Strict RBAC 403 screen!
  if (user.role !== "admin") {
    return (
      <main className="flex min-h-dvh items-center justify-center bg-[#faf9f6] p-4 text-[#222c3d]">
        <div className="w-full max-w-md rounded-[22px] border border-[#e6dfd3] bg-white p-7 text-center shadow-lg">
          <div className="mx-auto grid size-14 place-items-center rounded-2xl bg-[#fff4ee] text-[#8c331f]">
            <ShieldAlert className="h-7 w-7" />
          </div>
          <span className="mt-4 inline-block rounded-full bg-[#fff4ee] px-3 py-1 text-xs font-bold text-[#8c331f]">
            HTTP 403 · PHÂN QUYỀN RBAC
          </span>
          <h1 className="mt-3 text-2xl font-extrabold text-[#222c3d]">Không có quyền Quản trị</h1>
          <p className="mt-2 text-sm leading-relaxed text-[#596272]">
            Tài khoản <strong>{user.email}</strong> hiện mang vai trò{" "}
            <code className="rounded bg-[#e7f0fe] px-1.5 py-0.5 font-bold text-[#345990]">
              student
            </code>
            . Chỉ <strong>Quản trị viên (admin)</strong> mới được quản lý AI API Keys, kho tài liệu,
            phản hồi người dùng và tài khoản hệ thống.
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-2">
            <Link
              href="/"
              className="inline-flex min-h-11 items-center rounded-xl bg-[#253248] px-4 text-sm font-bold text-white hover:bg-[#3a4b66]"
            >
              Về trang tư vấn
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex min-h-11 items-center rounded-xl border border-[#e3dfd7] px-4 text-sm font-bold text-[#222c3d] hover:bg-[#f8ecdc]"
            >
              Đăng nhập tài khoản Admin khác
            </button>
          </div>
        </div>
      </main>
    );
  }

  const navClass =
    "flex min-h-11 w-full items-center justify-between gap-2 rounded-lg px-3 text-left text-sm font-medium transition hover:bg-[#293549]";

  const unresolvedCount = overview?.unanswered?.unresolved ?? 0;

  const navGroups: Array<{
    heading: string;
    items: Array<{
      key: AdminTabKey;
      label: string;
      icon: React.ReactNode;
      badge?: string | number | null;
      badgeAlert?: boolean;
    }>;
  }> = [
    {
      heading: "ĐIỀU HÀNH",
      items: [
        {
          key: "overview",
          label: "Tổng quan hệ thống",
          icon: <LayoutDashboard className="h-4 w-4 shrink-0" />,
        },
        {
          key: "documents",
          label: "Kho tài liệu",
          icon: <Database className="h-4 w-4 shrink-0" />,
          badge: overview ? overview.system.documents_indexed : null,
        },
        {
          key: "feedback",
          label: "Phản hồi & Chưa trả lời",
          icon: <MessageSquareWarning className="h-4 w-4 shrink-0" />,
          badge: unresolvedCount > 0 ? unresolvedCount : null,
          badgeAlert: unresolvedCount > 0,
        },
      ],
    },
    {
      heading: "BẢO MẬT & AI",
      items: [
        {
          key: "providers",
          label: "AI Models & API Keys",
          icon: <KeyRound className="h-4 w-4 shrink-0" />,
          badge: overview
            ? `${overview.system.providers_healthy}/${overview.system.providers_total}`
            : null,
        },
        {
          key: "users",
          label: "Tài khoản & Phân quyền",
          icon: <Users className="h-4 w-4 shrink-0" />,
          badge: overview ? overview.users.total : null,
        },
      ],
    },
    {
      heading: "PHÂN TÍCH & RAG",
      items: [
        {
          key: "graph",
          label: "Đồ thị GraphRAG",
          icon: <GitBranch className="h-4 w-4 shrink-0" />,
        },
        {
          key: "analytics",
          label: "KPI, Phoenix & CLO1",
          icon: <BarChart3 className="h-4 w-4 shrink-0" />,
        },
      ],
    },
  ];

  const avatarSrc = resolveAvatarUrl(user.avatar_url);

  return (
    <div className="min-h-dvh bg-[#faf9f6] text-[#222c3d] md:grid md:grid-cols-[264px_minmax(0,1fr)] xl:grid-cols-[284px_minmax(0,1fr)]">
      {/* Left Deep Navy EduGuide Admin Sidebar */}
      <aside
        id="admin-nav"
        className={`${menuOpen ? "flex" : "hidden"} flex-col overflow-y-auto bg-[#1d283a] px-4 py-5 text-[#e5e9ef] md:sticky md:top-0 md:flex md:h-dvh md:px-5 md:py-7`}
      >
        <div className="mb-7 flex items-center gap-3 px-1">
          <span className="grid size-11 shrink-0 place-items-center rounded-[13px] bg-[#f4ad79] text-[#202a3a]">
            <EduIcon name="cap" size={25} />
          </span>
          <div>
            <div className="text-xl font-extrabold tracking-tight text-white">
              EduGuide<span className="text-[#f4ad79]">.</span>
            </div>
            <div className="mt-0.5 text-sm text-[#b9c5d4]">Không gian quản trị</div>
          </div>
        </div>

        <button
          type="button"
          onClick={() => selectTab("documents")}
          className="mb-6 flex min-h-12 items-center justify-center gap-2 rounded-xl bg-[#f4ad79] px-2 text-sm font-bold text-[#242c3a] transition hover:bg-[#ffc094]"
        >
          <EduIcon name="plus" size={19} /> Thêm tài liệu mới
        </button>

        <nav aria-label="Điều hướng quản trị" className="flex-1 space-y-5">
          {navGroups.map((group) => (
            <div key={group.heading}>
              <p className="mb-1.5 px-3 text-[11px] font-bold tracking-[.15em] text-[#9eb0c7]">
                {group.heading}
              </p>
              <div className="space-y-1">
                {group.items.map((item) => (
                  <button
                    key={item.key}
                    type="button"
                    aria-current={activeTab === item.key ? "page" : undefined}
                    onClick={() => selectTab(item.key)}
                    className={`${navClass} ${
                      activeTab === item.key ? "bg-[#344158] text-[#ffcfad]" : ""
                    }`}
                  >
                    <span className="flex min-w-0 items-center gap-2.5">
                      {item.icon}
                      <span className="truncate">{item.label}</span>
                    </span>
                    {item.badge !== null && item.badge !== undefined && (
                      <span
                        className={`shrink-0 rounded-full px-2 py-0.5 font-mono text-[11px] font-bold ${
                          item.badgeAlert
                            ? "bg-[#e36446] text-white"
                            : activeTab === item.key
                              ? "bg-[#1d283a] text-[#ffcfad]"
                              : "bg-[#293549] text-[#cbd5e1]"
                        }`}
                      >
                        {item.badge}
                      </span>
                    )}
                  </button>
                ))}
              </div>
            </div>
          ))}

          <div className="border-t border-[#3b4659] pt-4">
            <p className="mb-1.5 px-3 text-[11px] font-bold tracking-[.15em] text-[#9eb0c7]">
              LIÊN KẾT NHANH
            </p>
            <Link href="/" className={navClass}>
              <span className="flex items-center gap-2.5">
                <EduIcon name="chat" size={18} />
                <span>Mở trang tư vấn ↗</span>
              </span>
            </Link>
          </div>
        </nav>

        <Link
          href="/account"
          className="mt-5 flex items-center gap-3 rounded-xl border border-[#455268] p-3 transition hover:bg-[#293549]"
        >
          <span className="grid size-9 shrink-0 place-items-center overflow-hidden rounded-full bg-[#f4ad79] text-xs font-extrabold text-[#202a3a]">
            {avatarSrc ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={avatarSrc} alt={user.full_name} className="h-full w-full object-cover" />
            ) : (
              user.full_name.charAt(0).toUpperCase()
            )}
          </span>
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold text-white">{user.full_name}</p>
            <p className="truncate text-xs text-[#b9c5d4]">Admin · {user.email}</p>
          </div>
        </Link>
      </aside>

      {/* Main Admin Workspace */}
      <div className="flex min-h-dvh min-w-0 flex-col">
        <header className="sticky top-0 z-20 flex min-h-[70px] flex-wrap items-center justify-between gap-x-4 border-b border-[#e8e4de] bg-white/95 px-4 py-2 backdrop-blur sm:px-8 lg:px-10">
          <div className="flex min-w-0 items-center gap-2 text-sm sm:gap-3">
            <button
              type="button"
              className="grid size-11 shrink-0 place-items-center rounded-lg border border-[#e8e4de] md:hidden"
              onClick={() => setMenuOpen(!menuOpen)}
              aria-controls="admin-nav"
              aria-expanded={menuOpen}
              aria-label="Menu quản trị"
            >
              <EduIcon name="menu" />
            </button>
            <button
              type="button"
              onClick={() => selectTab("overview")}
              className="hidden text-[#596272] hover:text-[#222c3d] sm:inline"
            >
              Không gian quản trị
            </button>
            <span className="hidden text-[#677181] sm:inline">
              <EduIcon name="chev" size={13} />
            </span>
            <span className="truncate font-bold text-[#222c3d]">{TAB_LABELS[activeTab]}</span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => void refreshOverview(token)}
              className="inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-[#e3dfd7] bg-[#faf9f6] px-3 text-xs font-semibold text-[#222c3d] transition hover:bg-[#f8ecdc]"
              title="Cập nhật dữ liệu mới nhất"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${refreshingOverview ? "animate-spin" : ""}`} />
              <span className="hidden sm:inline">Đồng bộ</span>
            </button>
            <Link
              href="/"
              className="inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-[#e3dfd7] px-3 text-xs font-semibold text-[#222c3d] transition hover:bg-[#f9f4ea] sm:text-sm"
            >
              Trang tư vấn <EduIcon name="external" size={14} />
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex min-h-10 items-center gap-1.5 rounded-lg bg-[#253248] px-3.5 text-xs font-semibold text-white transition hover:bg-[#3a4b66] sm:text-sm"
            >
              <LogOut className="h-4 w-4" /> Đăng xuất
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1180px] flex-1 px-4 py-6 sm:px-8 sm:py-8 lg:px-10">
          {/* Exact Figma Make `AdminWelcome` Hero Banner */}
          <section className="mb-7 rounded-[20px] border border-[#e9dac0] bg-[#f8ecd5] px-5 py-6 text-[#202a3a] sm:px-9 sm:py-8">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-extrabold tracking-[.12em] text-[#7c431f]">
                EDUGUIDE / KHÔNG GIAN QUẢN TRỊ
              </span>
              {overview && (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-[#dfd0b4] bg-[#fff9ed] px-3 py-1 text-[11px] font-bold text-[#246447]">
                  <span className="size-2 rounded-full bg-[#246447]" />
                  {overview.system.vector_store_mode === "supabase_pgvector"
                    ? "Supabase pgvector Online"
                    : "Hybrid RAG Online"}{" "}
                  · {overview.system.documents_indexed} văn bản
                </span>
              )}
            </div>
            <h1 className="mt-2.5 text-2xl font-extrabold leading-tight tracking-tight sm:text-4xl">
              Quản trị trợ lý tuyển sinh
            </h1>
            <p className="mt-1.5 max-w-3xl text-sm text-[#4f4a43] sm:text-[15px]">
              Cập nhật, thay thế văn bản chính thức và lập chỉ mục tăng dần, quản lý AI API Keys tự
              động failover, phân quyền Admin/Student và theo dõi phản hồi / câu hỏi chưa trả lời được.
            </p>
            <nav className="mt-5 flex flex-wrap gap-2" aria-label="Thao tác nhanh">
              <button
                type="button"
                onClick={() => selectTab("documents")}
                className="inline-flex min-h-11 items-center rounded-lg bg-[#202a3a] px-3.5 text-sm font-bold text-white transition hover:bg-[#344158]"
              >
                Thêm / Thay thế tài liệu
              </button>
              <button
                type="button"
                onClick={() => selectTab("feedback")}
                className="inline-flex min-h-11 items-center gap-1.5 rounded-lg bg-[#fff9ed] px-3.5 text-sm font-bold text-[#202a3a] transition hover:bg-[#fff0dd]"
              >
                Xem phản hồi &amp; Câu chưa trả lời
                {unresolvedCount > 0 && (
                  <span className="rounded-full bg-[#8c331f] px-1.5 py-0.5 text-[11px] text-white">
                    {unresolvedCount}
                  </span>
                )}
              </button>
              <button
                type="button"
                onClick={() => selectTab("providers")}
                className="inline-flex min-h-11 items-center rounded-lg bg-[#fff9ed] px-3.5 text-sm font-bold text-[#202a3a] transition hover:bg-[#fff0dd]"
              >
                Quản lý AI API Keys
              </button>
              <button
                type="button"
                onClick={() => selectTab("users")}
                className="inline-flex min-h-11 items-center rounded-lg bg-[#fff9ed] px-3.5 text-sm font-bold text-[#202a3a] transition hover:bg-[#fff0dd]"
              >
                Tài khoản &amp; Phân quyền
              </button>
              <Link
                href="/"
                className="inline-flex min-h-11 items-center rounded-lg bg-[#fff9ed] px-3.5 text-sm font-bold text-[#202a3a] transition hover:bg-[#fff0dd]"
              >
                Mở trang tư vấn ↗
              </Link>
            </nav>
          </section>

          {activeTab === "overview" && (
            <AdminOverviewTab overview={overview} onNavigate={selectTab} />
          )}
          {activeTab === "documents" && (
            <AdminDocumentsTab token={token} onChanged={() => void refreshOverview(token)} />
          )}
          {activeTab === "providers" && (
            <AdminProvidersTab token={token} onChanged={() => void refreshOverview(token)} />
          )}
          {activeTab === "feedback" && (
            <AdminFeedbackUnansweredTab
              token={token}
              onChanged={() => void refreshOverview(token)}
              onJumpToDocuments={() => selectTab("documents")}
            />
          )}
          {activeTab === "users" && (
            <AdminUsersTab
              token={token}
              currentUserId={user.id}
              onChanged={() => void refreshOverview(token)}
            />
          )}
          {activeTab === "graph" && <AdminGraphTab />}
          {activeTab === "analytics" && (
            <AdminAnalyticsTab token={token} initialOverview={overview} />
          )}
        </main>
      </div>
    </div>
  );
}
