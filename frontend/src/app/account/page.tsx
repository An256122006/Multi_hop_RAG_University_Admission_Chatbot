"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Camera, CheckCircle2, Clock, Loader2, LogOut, ShieldCheck } from "lucide-react";
import {
  fetchCurrentUser,
  fetchMyChatHistory,
  logoutAccount,
  updateMyProfile,
  uploadMyAvatar,
} from "@/lib/api";
import { resolveAvatarUrl } from "@/lib/auth";
import type { UserProfile } from "@/lib/types";

export default function AccountPage() {
  const router = useRouter();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);

  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [saving, setSaving] = useState(false);
  const [uploadingAvatar, setUploadingAvatar] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [history, setHistory] = useState<
    Array<{ id: string; question: string; route: string; model_name: string; created_at: string }>
  >([]);

  useEffect(() => {
    fetchCurrentUser()
      .then((u) => {
        if (!u) {
          router.replace("/login");
          return;
        }
        setUser(u);
        setFullName(u.full_name);
        setPhone(u.phone);
        fetchMyChatHistory().then(setHistory).catch(() => {});
      })
      .finally(() => setLoading(false));
  }, [router]);

  const handleSaveProfile = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await updateMyProfile({ full_name: fullName.trim(), phone: phone.trim() });
      setUser(updated);
      setMessage("Đã cập nhật thông tin tài khoản thành công.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cập nhật thất bại.");
    } finally {
      setSaving(false);
    }
  };

  const handleAvatarUpload = async (file: File | null) => {
    if (!file) return;
    setUploadingAvatar(true);
    setError(null);
    setMessage(null);
    try {
      const res = await uploadMyAvatar(file);
      setUser(res.user);
      setMessage(
        res.storage_backend === "supabase_storage"
          ? "Đã tải ảnh đại diện lên Supabase Storage bucket `avatars` thành công!"
          : "Đã lưu ảnh đại diện thành công (bổ sung SUPABASE_SERVICE_ROLE_KEY vào .env để đẩy lên Supabase Storage Cloud)."
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Tải ảnh đại diện thất bại.");
    } finally {
      setUploadingAvatar(false);
    }
  };

  const handleSignOut = async () => {
    await logoutAccount();
    router.push("/login");
  };

  if (loading || !user) {
    return (
      <main className="flex min-h-dvh items-center justify-center bg-[#faf9f6] text-sm text-[#596272]">
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-[#9a4524]" /> Đang tải hồ sơ cá nhân...
      </main>
    );
  }

  const avatarSrc = resolveAvatarUrl(user.avatar_url);

  return (
    <main className="min-h-dvh bg-[#faf9f6] text-[#222c3d]">
      <header className="border-b border-[#e8e4de] bg-white">
        <div className="mx-auto flex min-h-[70px] max-w-4xl flex-wrap items-center justify-between gap-2 px-4 sm:px-8">
          <Link
            href="/"
            className="inline-flex min-h-11 items-center gap-0.5 rounded-lg text-xl font-extrabold tracking-tight"
          >
            EduGuide<span className="text-[#9a4524]">.</span>
          </Link>
          <div className="flex items-center gap-2">
            {user.role === "admin" && (
              <Link
                href="/admin"
                className="inline-flex min-h-11 items-center gap-1.5 rounded-lg bg-[#253248] px-3.5 text-sm font-bold text-white hover:bg-[#3a4b66]"
              >
                <ShieldCheck className="h-4 w-4 text-[#f4ad79]" /> Vào Quản trị
              </Link>
            )}
            <Link
              href="/"
              className="inline-flex min-h-11 items-center rounded-lg border border-[#e3dfd7] px-3.5 text-sm font-bold hover:bg-[#f9f4ea]"
            >
              Về trang tư vấn
            </Link>
          </div>
        </div>
      </header>

      <section className="mx-auto max-w-3xl space-y-5 px-4 py-8 sm:px-8 sm:py-12">
        {/* Exact Figma EduGuide Account Hero */}
        <div className="flex flex-wrap items-center gap-5 rounded-[22px] border border-[#efdfc4] bg-[#fbedd6] p-5 sm:p-8">
          <div className="relative">
            <div className="grid size-20 place-items-center overflow-hidden rounded-full border-2 border-[#d59e78] bg-[#fff4e2] text-2xl font-extrabold text-[#843e20] shadow-sm">
              {avatarSrc ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={avatarSrc} alt={user.full_name} className="h-full w-full object-cover" />
              ) : (
                user.full_name.charAt(0).toUpperCase()
              )}
            </div>
            <label
              title="Đổi ảnh đại diện (lưu trên Supabase Storage)"
              className="absolute -bottom-1 -right-1 grid size-8 cursor-pointer place-items-center rounded-full border border-white bg-[#253248] text-white shadow hover:bg-[#3a4b66]"
            >
              {uploadingAvatar ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Camera className="h-3.5 w-3.5" />
              )}
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp,image/gif"
                className="hidden"
                onChange={(e) => void handleAvatarUpload(e.target.files?.[0] ?? null)}
              />
            </label>
          </div>

          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-xs font-bold tracking-[.13em] text-[#843e20]">HỒ SƠ CÁ NHÂN</p>
              <span
                className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${
                  user.role === "admin"
                    ? "bg-[#253248] text-[#f4ad79]"
                    : "bg-[#e8f3ec] text-[#246447]"
                }`}
              >
                {user.role === "admin" ? "Quản trị viên (Admin)" : "Người dùng (Student)"}
              </span>
            </div>
            <h1 className="mt-2 break-words text-2xl font-extrabold tracking-tight sm:text-3xl">
              Xin chào, {user.full_name}!
            </h1>
            <p className="mt-1 text-sm text-[#4f4a43]">
              Phiên đăng nhập bảo vệ bởi JWT Access Token (30 phút) &amp; Refresh Token (7 ngày).
            </p>
          </div>
        </div>

        {/* Profile Edit Card */}
        <form
          onSubmit={handleSaveProfile}
          className="rounded-[18px] border border-[#e6dfd3] bg-white p-5 sm:p-7"
        >
          <h2 className="text-lg font-extrabold text-[#222c3d]">Thông tin tài khoản</h2>

          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-bold text-[#596272]">Email đăng nhập</label>
              <input
                type="email"
                disabled
                value={user.email}
                className="min-h-11 w-full rounded-xl border border-[#ede8e0] bg-[#faf8f4] px-3.5 text-sm font-semibold text-[#596272]"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold text-[#596272]">Phân quyền (RBAC)</label>
              <input
                type="text"
                disabled
                value={user.role.toUpperCase()}
                className="min-h-11 w-full rounded-xl border border-[#ede8e0] bg-[#faf8f4] px-3.5 font-mono text-sm font-bold text-[#253248]"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold text-[#222c3d]">Họ và tên</label>
              <input
                type="text"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="min-h-11 w-full rounded-xl border border-[#dfd9cf] bg-white px-3.5 text-sm text-[#222c3d]"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold text-[#222c3d]">Số điện thoại</label>
              <input
                type="tel"
                required
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                className="min-h-11 w-full rounded-xl border border-[#dfd9cf] bg-white px-3.5 text-sm text-[#222c3d]"
              />
            </div>
          </div>

          {message && (
            <div className="mt-4 flex items-center gap-2 rounded-xl border border-[#c4e2d0] bg-[#e8f3ec] p-3 text-xs font-semibold text-[#246447]">
              <CheckCircle2 className="h-4 w-4 shrink-0" /> {message}
            </div>
          )}
          {error && (
            <div className="mt-4 rounded-xl border border-[#edc1b1] bg-[#fff4ee] p-3 text-xs font-semibold text-[#8c331f]">
              {error}
            </div>
          )}

          <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-[#ede8e0] pt-4">
            <button
              type="button"
              onClick={handleSignOut}
              className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-[#edc1b1] bg-[#fff4ee] px-4 text-sm font-bold text-[#8c331f] hover:bg-[#fde7dc]"
            >
              <LogOut className="h-4 w-4" /> Đăng xuất
            </button>
            <button
              type="submit"
              disabled={saving}
              className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-[#253248] px-5 text-sm font-bold text-white hover:bg-[#3a4b66] disabled:opacity-50"
            >
              {saving && <Loader2 className="h-4 w-4 animate-spin" />} Lưu thay đổi
            </button>
          </div>
        </form>

        {/* Personal Q&A History */}
        <div className="rounded-[18px] border border-[#e6dfd3] bg-white p-5 sm:p-7">
          <h2 className="flex items-center gap-2 text-base font-extrabold text-[#222c3d]">
            <Clock className="h-4 w-4 text-[#9a4524]" /> Lịch sử câu hỏi của bạn ({history.length})
          </h2>
          {history.length === 0 ? (
            <p className="mt-3 text-sm text-[#596272]">
              Chưa có câu hỏi nào được lưu với tài khoản này.
            </p>
          ) : (
            <ul className="mt-3 divide-y divide-[#efebe3]">
              {history.slice(0, 12).map((h) => (
                <li key={h.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs">
                  <span className="max-w-lg truncate font-medium text-[#222c3d]">{h.question}</span>
                  <span className="font-mono text-[11px] text-[#596272]">
                    {h.route} · {new Date(h.created_at).toLocaleString("vi-VN")}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </main>
  );
}
