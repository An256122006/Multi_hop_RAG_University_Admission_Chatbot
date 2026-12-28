"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  Loader2,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  UserPlus,
  Users,
} from "lucide-react";
import { createAdminUser, deleteAdminUser, fetchAdminUsers, updateAdminUser } from "@/lib/api";
import { resolveAvatarUrl } from "@/lib/auth";
import type { UserProfile, UserRole } from "@/lib/types";

interface Props {
  token: string;
  currentUserId?: string;
  onChanged?: () => void;
}

const inputCls =
  "min-h-10 w-full rounded-xl border border-[#e3ddd3] bg-white px-3 text-[13px] text-[#222c3d] transition focus:border-[#9a4524] focus:outline-none";

const cardCls =
  "rounded-2xl border border-[#e8e2d8] bg-white shadow-[0_1px_4px_rgba(29,40,58,0.04)]";

export default function AdminUsersTab({ token, currentUserId, onChanged }: Props) {
  const [users, setUsers] = useState<UserProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<"all" | "admin" | "student" | "locked">("all");

  const [showCreate, setShowCreate] = useState(false);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<UserRole>("student");
  const [creating, setCreating] = useState(false);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setUsers(await fetchAdminUsers(token));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải danh sách tài khoản.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    loadUsers();
  }, [loadUsers]);

  const filteredUsers = useMemo(() => {
    const q = search.trim().toLowerCase();
    return users.filter((u) => {
      if (roleFilter === "admin" && u.role !== "admin") return false;
      if (roleFilter === "student" && u.role !== "student") return false;
      if (roleFilter === "locked" && u.is_active) return false;
      if (!q) return true;
      return (
        u.full_name.toLowerCase().includes(q) ||
        u.email.toLowerCase().includes(q) ||
        u.phone.toLowerCase().includes(q)
      );
    });
  }, [users, search, roleFilter]);

  const adminCount = users.filter((u) => u.role === "admin").length;
  const studentCount = users.filter((u) => u.role === "student").length;
  const lockedCount = users.filter((u) => !u.is_active).length;

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const created = await createAdminUser(token, {
        full_name: fullName.trim(),
        email: email.trim(),
        phone: phone.trim(),
        password,
        role,
      });
      setSuccessMsg(`Đã tạo tài khoản ${created.email}.`);
      setFullName("");
      setEmail("");
      setPhone("");
      setPassword("");
      setRole("student");
      setShowCreate(false);
      await loadUsers();
      onChanged?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tạo tài khoản mới.");
    } finally {
      setCreating(false);
    }
  };

  const handleChangeRole = async (u: UserProfile, nextRole: UserRole) => {
    setBusyId(u.id);
    setError(null);
    setSuccessMsg(null);
    try {
      await updateAdminUser(token, u.id, { role: nextRole });
      await loadUsers();
      onChanged?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Cập nhật quyền thất bại.");
    } finally {
      setBusyId(null);
    }
  };

  const handleToggleActive = async (u: UserProfile) => {
    setBusyId(u.id);
    setError(null);
    setSuccessMsg(null);
    try {
      await updateAdminUser(token, u.id, { is_active: !u.is_active });
      await loadUsers();
      onChanged?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Cập nhật trạng thái thất bại.");
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (u: UserProfile) => {
    if (!confirm(`Xóa vĩnh viễn tài khoản ${u.email}?`)) return;
    setBusyId(u.id);
    setError(null);
    setSuccessMsg(null);
    try {
      await deleteAdminUser(token, u.id);
      setSuccessMsg(`Đã xóa tài khoản ${u.email}.`);
      await loadUsers();
      onChanged?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Xóa tài khoản thất bại.");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Summary Strip */}
      <div className="grid gap-4 sm:grid-cols-3">
        <div className={`${cardCls} px-5 py-4`}>
          <div className="text-xs font-semibold text-[#667085]">Quản trị viên</div>
          <div className="mt-1 text-2xl font-extrabold tabular-nums text-[#1d283a]">{adminCount}</div>
        </div>
        <div className={`${cardCls} px-5 py-4`}>
          <div className="text-xs font-semibold text-[#667085]">Thí sinh / Sinh viên</div>
          <div className="mt-1 text-2xl font-extrabold tabular-nums text-[#345990]">{studentCount}</div>
        </div>
        <div className={`${cardCls} px-5 py-4`}>
          <div className="text-xs font-semibold text-[#667085]">Tài khoản bị khóa</div>
          <div className="mt-1 text-2xl font-extrabold tabular-nums text-[#8c331f]">{lockedCount}</div>
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-[#edc1b1] bg-[#fff4ee] px-3.5 py-2.5 text-[13px] font-medium text-[#8c331f]">
          <ShieldAlert className="h-4 w-4 shrink-0" /> {error}
        </div>
      )}
      {successMsg && (
        <div className="flex items-center gap-2 rounded-xl border border-[#c4e2d0] bg-[#edf7f1] px-3.5 py-2.5 text-[13px] font-medium text-[#246447]">
          <CheckCircle2 className="h-4 w-4 shrink-0" /> {successMsg}
        </div>
      )}

      {/* Create User Form */}
      {showCreate && (
        <form onSubmit={handleCreate} className={`${cardCls} border-[#e6c099] p-5 shadow-md`}>
          <h3 className="mb-4 flex items-center gap-2 text-sm font-bold text-[#1d283a]">
            <UserPlus className="h-4 w-4 text-[#9a4524]" />
            Tạo tài khoản mới
          </h3>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <div>
              <label className="mb-1 block text-xs font-semibold text-[#344054]">Họ và tên</label>
              <input
                type="text"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Nguyễn Văn A"
                className={inputCls}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-[#344054]">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="canbo@ptit.edu.vn"
                className={inputCls}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-[#344054]">Số điện thoại</label>
              <input
                type="tel"
                required
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="0912345678"
                className={inputCls}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-[#344054]">Mật khẩu</label>
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Tối thiểu 8 ký tự"
                className={inputCls}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-[#344054]">Phân quyền</label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as UserRole)}
                className={inputCls}
              >
                <option value="student">Student</option>
                <option value="admin">Admin</option>
              </select>
            </div>
          </div>
          <div className="mt-4 flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowCreate(false)}
              className="min-h-10 rounded-xl border border-[#e3ddd3] px-4 text-xs font-semibold text-[#596272] hover:bg-[#faf8f4]"
            >
              Hủy
            </button>
            <button
              type="submit"
              disabled={creating}
              className="inline-flex min-h-10 items-center gap-1.5 rounded-xl bg-[#1d283a] px-4 text-xs font-semibold text-white hover:bg-[#31415c] disabled:opacity-50"
            >
              {creating && <Loader2 className="h-3.5 w-3.5 animate-spin" />} Tạo tài khoản
            </button>
          </div>
        </form>
      )}

      {/* Users Table */}
      <div className={`overflow-hidden ${cardCls}`}>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#ece7de] bg-[#faf8f4] px-5 py-3.5">
          <h2 className="flex items-center gap-2 text-sm font-bold text-[#1d283a]">
            <Users className="h-4 w-4 text-[#9a4524]" />
            Danh sách tài khoản ({filteredUsers.length}/{users.length})
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setShowCreate((v) => !v)}
              className="inline-flex min-h-9 items-center gap-1.5 rounded-xl bg-[#1d283a] px-3.5 text-xs font-semibold text-white transition hover:bg-[#31415c]"
            >
              <UserPlus className="h-3.5 w-3.5" /> Tạo tài khoản
            </button>
            <button
              type="button"
              onClick={loadUsers}
              className="inline-flex min-h-9 items-center gap-1.5 rounded-xl border border-[#e3ddd3] bg-white px-3 text-xs font-semibold text-[#222c3d] transition hover:bg-[#fff0dd]"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Làm mới
            </button>
          </div>
        </div>

        {/* Search & Filter Row */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#f1ede6] bg-white px-5 py-2.5">
          <div className="flex flex-wrap gap-1.5">
            {(
              [
                { k: "all", label: "Tất cả" },
                { k: "admin", label: "Admin" },
                { k: "student", label: "Student" },
                { k: "locked", label: "Đã khóa" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.k}
                type="button"
                onClick={() => setRoleFilter(opt.k)}
                className={`min-h-8 rounded-full border px-3 text-xs font-semibold transition ${
                  roleFilter === opt.k
                    ? "border-[#1d283a] bg-[#1d283a] text-white"
                    : "border-[#e3ddd3] bg-[#faf9f6] text-[#434e60] hover:bg-[#fff0dd]"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-[#667085]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Tìm tên, email hoặc SĐT..."
              className="min-h-9 rounded-xl border border-[#e3ddd3] bg-[#faf9f6] pl-8 pr-3 text-[13px] text-[#222c3d] focus:border-[#9a4524] focus:bg-white focus:outline-none"
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left font-sans text-[13px] leading-5 text-[#222c3d]">
            <thead className="border-b border-[#ece7de] bg-[#faf8f4] text-[11px] font-semibold uppercase tracking-[0.06em] text-[#667085]">
              <tr>
                <th className="whitespace-nowrap px-5 py-3.5">Người dùng</th>
                <th className="whitespace-nowrap px-5 py-3.5">Email &amp; SĐT</th>
                <th className="whitespace-nowrap px-5 py-3.5">Phân quyền</th>
                <th className="whitespace-nowrap px-5 py-3.5">Trạng thái</th>
                <th className="whitespace-nowrap px-5 py-3.5 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#f1ede6]">
              {filteredUsers.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-5 py-10 text-center text-[13px] text-[#667085]">
                    Không có tài khoản nào.
                  </td>
                </tr>
              ) : (
                filteredUsers.map((u) => {
                  const avatar = resolveAvatarUrl(u.avatar_url);
                  const isSelf = currentUserId === u.id;
                  return (
                    <tr key={u.id} className="transition-colors hover:bg-[#fcf9f3]">
                      <td className="px-5 py-3.5 align-middle">
                        <div className="flex items-center gap-3">
                          <div className="grid size-9 shrink-0 place-items-center overflow-hidden rounded-full border border-[#e6c099] bg-[#fff0dd] text-xs font-bold text-[#843e20]">
                            {avatar ? (
                              // eslint-disable-next-line @next/next/no-img-element
                              <img
                                src={avatar}
                                alt={u.full_name}
                                className="h-full w-full object-cover"
                              />
                            ) : (
                              u.full_name.charAt(0).toUpperCase()
                            )}
                          </div>
                          <div>
                            <div className="flex items-center gap-1.5 font-semibold text-[#1d283a]">
                              <span>{u.full_name}</span>
                              {isSelf && (
                                <span className="rounded bg-[#f8ecd5] px-1.5 py-0.5 text-[11px] font-semibold text-[#7c431f]">
                                  Bạn
                                </span>
                              )}
                            </div>
                            <div className="text-xs tabular-nums text-[#667085]">
                              {new Date(u.created_at).toLocaleDateString("vi-VN")}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="px-5 py-3.5 align-middle">
                        <div className="font-medium text-[#1d283a]">{u.email}</div>
                        <div className="text-xs tabular-nums text-[#667085]">{u.phone}</div>
                      </td>
                      <td className="whitespace-nowrap px-5 py-3.5 align-middle">
                        <span
                          className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${
                            u.role === "admin"
                              ? "bg-[#1d283a] text-[#f4ad79]"
                              : "bg-[#e7f0fe] text-[#345990]"
                          }`}
                        >
                          {u.role === "admin" && <ShieldCheck className="h-3.5 w-3.5" />}
                          {u.role === "admin" ? "Admin" : "Student"}
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-5 py-3.5 align-middle">
                        <span
                          className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                            u.is_active
                              ? "bg-[#e8f3ec] text-[#246447]"
                              : "bg-[#fff4ee] text-[#8c331f]"
                          }`}
                        >
                          {u.is_active ? "Hoạt động" : "Đã khóa"}
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-5 py-3.5 align-middle text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            disabled={busyId === u.id}
                            onClick={() =>
                              void handleChangeRole(u, u.role === "admin" ? "student" : "admin")
                            }
                            className="min-h-8 rounded-lg border border-[#e3ddd3] bg-white px-2.5 text-xs font-semibold text-[#222c3d] transition hover:bg-[#fff0dd]"
                          >
                            {busyId === u.id ? (
                              <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            ) : u.role === "admin" ? (
                              "Về Student"
                            ) : (
                              "Lên Admin"
                            )}
                          </button>
                          <button
                            type="button"
                            disabled={busyId === u.id}
                            onClick={() => void handleToggleActive(u)}
                            className={`min-h-8 rounded-lg px-2.5 text-xs font-semibold transition ${
                              u.is_active
                                ? "border border-[#edc1b1] bg-[#fff4ee] text-[#8c331f] hover:bg-[#fde7dc]"
                                : "bg-[#246447] text-white"
                            }`}
                          >
                            {u.is_active ? "Khóa" : "Mở khóa"}
                          </button>
                          <button
                            type="button"
                            disabled={busyId === u.id || isSelf}
                            onClick={() => void handleDelete(u)}
                            className="rounded-lg p-1.5 text-[#667085] transition hover:bg-[#fff4ee] hover:text-[#8c331f] disabled:opacity-30"
                            title="Xóa tài khoản"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
