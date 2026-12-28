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
  overview: "Tổng quan",
  documents: "Kho tài liệu",
  providers: "AI Models & API Keys",
  feedback: "Phản hồi & Chưa trả lời",
  users: "Tài khoản & Phân quyền",
  graph: "Đồ thị tri thức",
  analytics: "Thống kê & Hiệu năng",
};

export default function AdminPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [token, setToken] = useState("");
  const [checking, setChecking] = useState(true);
  const [activeTab, setActiveTab] = useState<AdminTabKey>("overview");
  const [menuOpen, setMenuOpen] = useState(false);

  const [overview, setOverview] = useState<AdminOverviewData | null>(null);
  const [refreshingOverview, setRefreshingOverview] = useState(false);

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
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-[#9a4524]" /> Đang kiểm tra quyền truy
        cập...
      </main>
    );
  }

  if (!user) {
    return <AuthScreen mode="login" redirectTo="/admin" />;
  }

  if (user.role !== "admin") {
    return (
      <main className="flex min-h-dvh items-center justify-center bg-[#faf9f6] p-4 text-[#222c3d]">
        <div className="w-full max-w-md rounded-2xl border border-[#e8e2d8] bg-white p-7 text-center shadow-lg">
          <div className="mx-auto grid size-14 place-items-center rounded-2xl bg-[#fff4ee] text-[#8c331f]">
            <ShieldAlert className="h-7 w-7" />
          </div>
          <h1 className="mt-4 text-xl font-extrabold text-[#222c3d]">Không có quyền Quản trị</h1>
          <p className="mt-2 text-sm text-[#596272]">
            Tài khoản <strong>{user.email}</strong> không có quyền truy cập khu vực này.
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-2">
            <Link
              href="/"
              className="inline-flex min-h-10 items-center rounded-xl bg-[#253248] px-4 text-sm font-semibold text-white hover:bg-[#3a4b66]"
            >
              Về trang tư vấn
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex min-h-10 items-center rounded-xl border border-[#e3dfd7] px-4 text-sm font-semibold text-[#222c3d] hover:bg-[#f8ecdc]"
            >
              Đổi tài khoản
            </button>
          </div>
        </div>
      </main>
    );
  }

  const navClass =
    "flex min-h-10 w-full items-center justify-between gap-2 rounded-xl px-3 text-left text-[13px] font-medium transition";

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
          label: "Tổng quan",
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
      heading: "HỆ THỐNG",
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
      heading: "PHÂN TÍCH",
      items: [
        {
          key: "graph",
          label: "Đồ thị tri thức",
          icon: <GitBranch className="h-4 w-4 shrink-0" />,
        },
        {
          key: "analytics",
          label: "Thống kê & Hiệu năng",
          icon: <BarChart3 className="h-4 w-4 shrink-0" />,
        },
      ],
    },
  ];

  const avatarSrc = resolveAvatarUrl(user.avatar_url);

  return (
    <div className="min-h-dvh bg-[#f7f5f0] text-[#222c3d] md:grid md:grid-cols-[260px_minmax(0,1fr)] xl:grid-cols-[276px_minmax(0,1fr)]">
      {/* Left Deep Navy Admin Sidebar */}
      <aside
        id="admin-nav"
        className={`${menuOpen ? "flex" : "hidden"} flex-col overflow-y-auto bg-[#1b2638] px-4 py-5 text-[#e5e9ef] md:sticky md:top-0 md:flex md:h-dvh md:px-4 md:py-6`}
      >
        <div className="mb-6 flex items-center gap-3 px-2">
          <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-[#f4ad79] text-[#1b2638]">
            <EduIcon name="cap" size={22} />
          </span>
          <div>
            <div className="text-lg font-extrabold tracking-tight text-white">
              EduGuide<span className="text-[#f4ad79]">.</span>
            </div>
            <div className="text-xs text-[#9fb0c7]">Quản trị hệ thống</div>
          </div>
        </div>

        <button
          type="button"
          onClick={() => selectTab("documents")}
          className="mb-6 flex min-h-11 items-center justify-center gap-2 rounded-xl bg-[#f4ad79] px-3 text-[13px] font-bold text-[#1b2638] shadow-sm transition hover:bg-[#ffc094]"
        >
          <EduIcon name="plus" size={18} /> Thêm tài liệu mới
        </button>

        <nav aria-label="Điều hướng quản trị" className="flex-1 space-y-5">
          {navGroups.map((group) => (
            <div key={group.heading}>
              <p className="mb-1.5 px-3 text-[10px] font-bold tracking-[0.14em] text-[#7f93ae]">
                {group.heading}
              </p>
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const isActive = activeTab === item.key;
                  return (
                    <button
                      key={item.key}
                      type="button"
                      aria-current={isActive ? "page" : undefined}
                      onClick={() => selectTab(item.key)}
                      className={`${navClass} ${
                        isActive
                          ? "bg-[#2e3d54] text-[#ffcfad] shadow-[inset_3px_0_0_#f4ad79]"
                          : "text-[#d5dde8] hover:bg-[#253247] hover:text-white"
                      }`}
                    >
                      <span className="flex min-w-0 items-center gap-2.5">
                        {item.icon}
                        <span className="truncate">{item.label}</span>
                      </span>
                      {item.badge !== null && item.badge !== undefined && (
                        <span
                          className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums ${
                            item.badgeAlert
                              ? "bg-[#e36446] text-white"
                              : isActive
                                ? "bg-[#1b2638] text-[#ffcfad]"
                                : "bg-[#263348] text-[#b9c5d4]"
                          }`}
                        >
                          {item.badge}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}

          <div className="border-t border-[#2d3b52] pt-4">
            <Link
              href="/"
              className={`${navClass} text-[#c8d3e1] hover:bg-[#253247] hover:text-white`}
            >
              <span className="flex items-center gap-2.5">
                <EduIcon name="chat" size={16} />
                <span>Mở trang tư vấn ↗</span>
              </span>
            </Link>
          </div>
        </nav>

        <Link
          href="/account"
          className="mt-5 flex items-center gap-3 rounded-xl border border-[#2f3e56] bg-[#212e42]/60 p-2.5 transition hover:bg-[#29374f]"
        >
          <span className="grid size-9 shrink-0 place-items-center overflow-hidden rounded-full bg-[#f4ad79] text-xs font-extrabold text-[#1b2638]">
            {avatarSrc ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={avatarSrc} alt={user.full_name} className="h-full w-full object-cover" />
            ) : (
              user.full_name.charAt(0).toUpperCase()
            )}
          </span>
          <div className="min-w-0">
            <p className="truncate text-[13px] font-semibold text-white">{user.full_name}</p>
            <p className="truncate text-[11px] text-[#9fb0c7]">{user.email}</p>
          </div>
        </Link>
      </aside>

      {/* Main Workspace */}
      <div className="flex min-h-dvh min-w-0 flex-col">
        <header className="sticky top-0 z-20 flex min-h-[64px] flex-wrap items-center justify-between gap-3 border-b border-[#e8e2d8] bg-white/95 px-4 py-2 backdrop-blur sm:px-8 lg:px-10">
          <div className="flex min-w-0 items-center gap-2.5 text-sm">
            <button
              type="button"
              className="grid size-10 shrink-0 place-items-center rounded-xl border border-[#e8e2d8] md:hidden"
              onClick={() => setMenuOpen(!menuOpen)}
              aria-controls="admin-nav"
              aria-expanded={menuOpen}
              aria-label="Menu quản trị"
            >
              <EduIcon name="menu" />
            </button>
            <h1 className="truncate text-base font-extrabold tracking-tight text-[#1d283a] sm:text-lg">
              {TAB_LABELS[activeTab]}
            </h1>
            {overview && (
              <span className="hidden items-center gap-1.5 rounded-full border border-[#cde5d6] bg-[#edf7f1] px-2.5 py-0.5 text-[11px] font-semibold text-[#246447] tabular-nums lg:inline-flex">
                <span className="size-1.5 rounded-full bg-[#246447]" />
                {overview.system.documents_indexed} văn bản
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => void refreshOverview(token)}
              className="inline-flex min-h-9 items-center gap-1.5 rounded-xl border border-[#e3ddd3] bg-[#faf9f6] px-3 text-xs font-semibold text-[#222c3d] transition hover:bg-[#f5ede0]"
              title="Đồng bộ dữ liệu"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${refreshingOverview ? "animate-spin" : ""}`} />
              <span className="hidden sm:inline">Đồng bộ</span>
            </button>
            <Link
              href="/"
              className="inline-flex min-h-9 items-center gap-1.5 rounded-xl border border-[#e3ddd3] bg-white px-3 text-xs font-semibold text-[#222c3d] transition hover:bg-[#faf6ef]"
            >
              Trang tư vấn <EduIcon name="external" size={13} />
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex min-h-9 items-center gap-1.5 rounded-xl bg-[#1d283a] px-3.5 text-xs font-semibold text-white transition hover:bg-[#31415c]"
            >
              <LogOut className="h-3.5 w-3.5" /> Đăng xuất
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1220px] flex-1 px-4 py-6 sm:px-8 sm:py-7 lg:px-10">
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
