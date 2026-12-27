"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Camera, Eye, EyeOff } from "lucide-react";
import { loginAccount, registerAccount, uploadMyAvatar } from "@/lib/api";
import { CompassArt, EduIcon } from "./EduGuideArt";

const inputClass =
  "min-h-12 w-full rounded-xl border border-[#dfd9cf] bg-white px-3.5 text-sm text-[#222c3d] placeholder:text-[#636b78]";

export default function AuthScreen({
  mode,
  redirectTo,
}: {
  mode: "login" | "register";
  redirectTo?: string;
}) {
  const router = useRouter();
  const isRegister = mode === "register";

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [avatarFile, setAvatarFile] = useState<File | null>(null);
  const [avatarPreview, setAvatarPreview] = useState<string | null>(null);

  const [showPass, setShowPass] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const handleAvatarPick = (file: File | null) => {
    setAvatarFile(file);
    if (!file) {
      setAvatarPreview(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setAvatarPreview(url);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setError("");

    if (isRegister && password !== confirmPassword) {
      setError("Mật khẩu xác nhận không khớp.");
      return;
    }

    setBusy(true);
    try {
      if (isRegister) {
        const res = await registerAccount({
          full_name: fullName.trim(),
          email: email.trim(),
          phone: phone.trim(),
          password,
        });
        if (avatarFile) {
          try {
            await uploadMyAvatar(avatarFile);
          } catch {
            // Account created; user can retry avatar in /account
          }
        }
        router.push(redirectTo || (res.user.role === "admin" ? "/admin" : "/"));
      } else {
        const res = await loginAccount({
          email: email.trim(),
          password,
        });
        router.push(redirectTo || (res.user.role === "admin" ? "/admin" : "/"));
      }
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Đã có lỗi xảy ra. Vui lòng thử lại.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="grid min-h-dvh bg-[#faf9f6] text-[#222c3d] lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
      {/* Left Deep Navy EduGuide Panel with CompassArt */}
      <aside className="flex flex-col justify-between bg-[#1d283a] px-6 py-6 text-white sm:px-10 lg:px-12 lg:py-10">
        <Link href="/" className="inline-flex items-center gap-3">
          <span className="grid size-11 shrink-0 place-items-center rounded-[13px] bg-[#f4ad79] text-[#202a3a]">
            <EduIcon name="cap" size={25} />
          </span>
          <span className="text-xl font-extrabold tracking-tight">
            EduGuide<span className="text-[#f4ad79]">.</span>
          </span>
        </Link>

        <div className="hidden max-w-[470px] py-8 lg:block">
          <CompassArt />
          <p className="text-sm font-bold tracking-[.13em] text-[#f4ad79]">
            TRỢ LÝ TUYỂN SINH &amp; ĐÀO TẠO PTIT
          </p>
          <p className="mt-3 text-4xl font-extrabold leading-[1.18] tracking-tight xl:text-5xl">
            Tìm hiểu trước,
            <br />
            chọn hướng đi sau.
          </p>
          <p className="mt-4 max-w-sm text-base leading-relaxed text-[#ccd5e2]">
            Đăng nhập bằng Email để lưu lịch sử tư vấn, đồng bộ ảnh đại diện trên Supabase Storage
            và truy cập đúng quyền hạn (Student / Admin).
          </p>
        </div>

        <p className="hidden text-sm text-[#b9c5d4] lg:block">
          JWT Access 30 phút · Refresh 7 ngày · RBAC Admin | Student
        </p>
      </aside>

      {/* Right Warm Ivory Form Panel */}
      <section className="flex items-center justify-center px-4 py-6 sm:px-8 sm:py-10">
        <div className="w-full max-w-[460px]">
          <Link
            href="/"
            className="mb-3 inline-flex min-h-11 items-center gap-2 rounded-lg text-sm font-semibold text-[#596272] transition hover:text-[#983f20]"
          >
            <span aria-hidden="true">←</span> Về trang tư vấn
          </Link>

          <div className="rounded-[22px] border border-[#e6dfd3] bg-white p-5 shadow-[0_8px_30px_#32230a08] sm:p-8">
            <span className="inline-flex rounded-full bg-[#ffeddb] px-3 py-1.5 text-xs font-bold tracking-[.12em] text-[#843e20]">
              TÀI KHOẢN EDUGUIDE
            </span>
            <h1 className="mt-3 text-3xl font-extrabold tracking-tight text-[#222c3d]">
              {isRegister ? "Tạo tài khoản" : "Đăng nhập"}
            </h1>
            <p className="mt-2 text-sm leading-relaxed text-[#596272]">
              {isRegister
                ? "Đăng ký tài khoản Sinh viên/Thí sinh bằng Email, Số điện thoại và Mật khẩu."
                : "Đăng nhập bằng Email và Mật khẩu (phân quyền tự động Student hoặc Admin)."}
            </p>

            <form onSubmit={handleSubmit} className="mt-5 space-y-4">
              {isRegister && (
                <>
                  {/* Optional Avatar Picker stored in Supabase Storage */}
                  <div className="flex items-center gap-3 rounded-xl border border-[#ede8e0] bg-[#faf8f4] p-3">
                    <div className="relative grid size-14 shrink-0 place-items-center overflow-hidden rounded-full border border-[#e6c099] bg-[#fff0dd] text-[#843e20]">
                      {avatarPreview ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img
                          src={avatarPreview}
                          alt="Xem trước avatar"
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <Camera className="h-5 w-5" />
                      )}
                    </div>
                    <div className="min-w-0 flex-1">
                      <label className="block text-xs font-bold text-[#222c3d]">
                        Ảnh đại diện (lưu trên Supabase Storage)
                      </label>
                      <input
                        type="file"
                        accept="image/jpeg,image/png,image/webp,image/gif"
                        onChange={(e) => handleAvatarPick(e.target.files?.[0] ?? null)}
                        className="mt-1 block w-full text-xs text-[#596272] file:mr-2 file:rounded-lg file:border-0 file:bg-[#fff0dd] file:px-2.5 file:py-1 file:text-xs file:font-semibold file:text-[#843e20]"
                      />
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <label htmlFor="fullName" className="text-sm font-bold">
                      Họ và tên
                    </label>
                    <input
                      id="fullName"
                      required
                      minLength={2}
                      maxLength={100}
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="Nguyễn Minh Anh"
                      className={inputClass}
                    />
                  </div>
                </>
              )}

              <div className="space-y-1.5">
                <label htmlFor="email" className="text-sm font-bold">
                  Email
                </label>
                <input
                  id="email"
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="sinhvien@ptit.edu.vn"
                  className={inputClass}
                />
              </div>

              {isRegister && (
                <div className="space-y-1.5">
                  <label htmlFor="phone" className="text-sm font-bold">
                    Số điện thoại
                  </label>
                  <input
                    id="phone"
                    type="tel"
                    required
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="0912345678"
                    className={inputClass}
                  />
                </div>
              )}

              <div className="space-y-1.5">
                <label htmlFor="password" className="text-sm font-bold">
                  Mật khẩu
                </label>
                <div className="relative">
                  <input
                    id="password"
                    type={showPass ? "text" : "password"}
                    required
                    minLength={isRegister ? 8 : 1}
                    maxLength={128}
                    autoComplete={isRegister ? "new-password" : "current-password"}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Nhập mật khẩu"
                    className={`${inputClass} pr-12`}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPass((v) => !v)}
                    aria-label={showPass ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                    className="absolute inset-y-0 right-1 grid w-10 place-items-center rounded-lg text-[#596272] hover:text-[#222c3d]"
                  >
                    {showPass ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
                {isRegister && (
                  <p className="text-xs text-[#596272]">Tối thiểu 8 ký tự để bảo mật tài khoản.</p>
                )}
              </div>

              {isRegister && (
                <div className="space-y-1.5">
                  <label htmlFor="confirmPassword" className="text-sm font-bold">
                    Xác nhận mật khẩu
                  </label>
                  <div className="relative">
                    <input
                      id="confirmPassword"
                      type={showConfirm ? "text" : "password"}
                      required
                      minLength={8}
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      placeholder="Nhập lại mật khẩu"
                      className={`${inputClass} pr-12`}
                    />
                    <button
                      type="button"
                      onClick={() => setShowConfirm((v) => !v)}
                      aria-label={showConfirm ? "Ẩn mật khẩu xác nhận" : "Hiện mật khẩu xác nhận"}
                      className="absolute inset-y-0 right-1 grid w-10 place-items-center rounded-lg text-[#596272] hover:text-[#222c3d]"
                    >
                      {showConfirm ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                </div>
              )}

              {error && (
                <div
                  role="alert"
                  className="rounded-xl border border-[#edc1b1] bg-[#fff4ee] px-3 py-2.5 text-sm leading-relaxed text-[#8c331f]"
                >
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={busy}
                className="flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-[#253248] px-4 text-sm font-bold text-white transition hover:bg-[#3a4b66] disabled:cursor-wait disabled:bg-[#556177]"
              >
                {busy ? "Đang xử lý…" : isRegister ? "Đăng ký tài khoản" : "Đăng nhập"}{" "}
                {!busy && <span aria-hidden="true">→</span>}
              </button>
            </form>

            {!isRegister && (
              <div className="mt-4 rounded-xl border border-[#efdfc4] bg-[#fff9ed] px-3.5 py-2.5 text-xs text-[#596272]">
                <strong className="text-[#843e20]">Tài khoản Admin mặc định (Demo):</strong>{" "}
                <code className="font-semibold text-[#222c3d]">admin@ptit.edu.vn</code> ·{" "}
                <code className="font-semibold text-[#222c3d]">Admin@PTIT2026</code>
              </div>
            )}

            <p className="mt-4 flex flex-wrap items-center justify-center gap-x-2 text-center text-sm text-[#596272]">
              {isRegister ? "Đã có tài khoản?" : "Chưa có tài khoản?"}{" "}
              <Link
                href={isRegister ? "/login" : "/register"}
                className="inline-flex min-h-10 items-center rounded-lg px-1 font-bold text-[#8d3f1c] underline underline-offset-2"
              >
                {isRegister ? "Đăng nhập" : "Đăng ký ngay"}
              </Link>
            </p>
          </div>
        </div>
      </section>
    </main>
  );
}
