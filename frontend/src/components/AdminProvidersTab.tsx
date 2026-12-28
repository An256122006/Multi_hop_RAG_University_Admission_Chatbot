"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowDown,
  ArrowRight,
  ArrowUp,
  CheckCircle2,
  KeyRound,
  Loader2,
  Plus,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Zap,
} from "lucide-react";
import {
  createProvider,
  deleteProvider,
  fetchFailoverEvents,
  fetchProviderPresets,
  fetchProviders,
  reorderProviders,
  resetProvider,
  testProvider,
  updateProvider,
} from "@/lib/api";
import type {
  FailoverEvent,
  LLMProvider,
  ProviderPreset,
  ProviderTestResult,
  ProviderType,
} from "@/lib/types";

interface Props {
  token: string;
  onChanged?: () => void;
}

const STATUS_BADGE: Record<string, { label: string; cls: string }> = {
  healthy: { label: "Hoạt động", cls: "bg-[#e8f3ec] text-[#246447] border-[#c4e2d0]" },
  cooldown: { label: "Tạm nghỉ", cls: "bg-[#fff4e2] text-[#843e20] border-[#e6c099]" },
  invalid: { label: "Key lỗi", cls: "bg-[#fff4ee] text-[#8c331f] border-[#edc1b1]" },
  disabled: { label: "Đã tắt", cls: "bg-[#f3f1ec] text-[#596272] border-[#ded9d0]" },
};

const inputCls =
  "min-h-10 w-full rounded-xl border border-[#e3ddd3] bg-white px-3 text-[13px] text-[#222c3d] placeholder:text-[#8c94a3] transition focus:border-[#9a4524] focus:outline-none";

const cardCls =
  "rounded-2xl border border-[#e8e2d8] bg-white shadow-[0_1px_4px_rgba(29,40,58,0.04)]";

export default function AdminProvidersTab({ token, onChanged }: Props) {
  const [providers, setProviders] = useState<LLMProvider[]>([]);
  const [presets, setPresets] = useState<ProviderPreset[]>([]);
  const [events, setEvents] = useState<FailoverEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [testingId, setTestingId] = useState<string | null>(null);
  const [testResults, setTestResults] = useState<Record<string, ProviderTestResult>>({});

  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState("");
  const [providerType, setProviderType] = useState<ProviderType>("openrouter");
  const [baseUrl, setBaseUrl] = useState("https://openrouter.ai/api/v1");
  const [modelName, setModelName] = useState("openai/gpt-4o-mini");
  const [apiKey, setApiKey] = useState("");
  const [priority, setPriority] = useState(1);
  const [timeoutSec, setTimeoutSec] = useState(25);
  const [saving, setSaving] = useState(false);

  const [editingKeyId, setEditingKeyId] = useState<string | null>(null);
  const [newKeyInput, setNewKeyInput] = useState("");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [provs, pres, evs] = await Promise.all([
        fetchProviders(token),
        fetchProviderPresets(token),
        fetchFailoverEvents(token),
      ]);
      setProviders(provs);
      setPresets(pres);
      setEvents(evs);
      setPriority(provs.length + 1);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải danh sách API Key.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handlePresetChange = (pt: ProviderType) => {
    setProviderType(pt);
    const preset = presets.find((p) => p.provider_type === pt);
    if (preset) {
      setBaseUrl(preset.base_url);
      if (preset.recommended_models.length > 0) {
        setModelName(preset.recommended_models[0]);
      }
      if (!name) {
        setName(`${pt.toUpperCase()} — ${preset.recommended_models[0] ?? "Custom"}`);
      }
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await createProvider(token, {
        name: name.trim() || `${providerType.toUpperCase()} (${modelName})`,
        provider_type: providerType,
        base_url: baseUrl.trim() || undefined,
        model_name: modelName.trim(),
        api_key: apiKey.trim(),
        priority,
        is_enabled: true,
        timeout_seconds: timeoutSec,
      });
      setApiKey("");
      setName("");
      setShowForm(false);
      await loadAll();
      onChanged?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Thêm API Key thất bại.");
    } finally {
      setSaving(false);
    }
  };

  const handleMove = async (index: number, direction: -1 | 1) => {
    const target = index + direction;
    if (target < 0 || target >= providers.length) return;
    const copy = [...providers];
    const [moved] = copy.splice(index, 1);
    copy.splice(target, 0, moved);
    const items = copy.map((p, idx) => ({ id: p.id, priority: idx + 1 }));
    try {
      const updated = await reorderProviders(token, items);
      setProviders(updated);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể đổi thứ tự ưu tiên.");
    }
  };

  const handleToggle = async (p: LLMProvider) => {
    try {
      await updateProvider(token, p.id, { is_enabled: !p.is_enabled });
      await loadAll();
      onChanged?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Cập nhật thất bại.");
    }
  };

  const handleTest = async (id: string) => {
    setTestingId(id);
    try {
      const res = await testProvider(token, id);
      setTestResults((prev) => ({ ...prev, [id]: res }));
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Kiểm tra thất bại.");
    } finally {
      setTestingId(null);
    }
  };

  const handleReset = async (id: string) => {
    try {
      await resetProvider(token, id);
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Khôi phục thất bại.");
    }
  };

  const handleUpdateKey = async (id: string) => {
    if (!newKeyInput.trim()) return;
    try {
      await updateProvider(token, id, { api_key: newKeyInput.trim() });
      setEditingKeyId(null);
      setNewKeyInput("");
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Cập nhật API Key thất bại.");
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm("Xóa cấu hình AI Provider này?")) return;
    try {
      await deleteProvider(token, id);
      await loadAll();
      onChanged?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Xóa thất bại.");
    }
  };

  const activeChain = providers.filter((p) => p.is_enabled && p.status !== "invalid");
  const currentPreset = presets.find((p) => p.provider_type === providerType);

  return (
    <div className="space-y-6">
      {/* Failover Chain Header */}
      <div className={`${cardCls} p-5`}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="flex items-center gap-2 text-sm font-bold text-[#1d283a]">
            <ShieldCheck className="h-4 w-4 text-[#246447]" />
            Chuỗi ưu tiên AI Models
          </h2>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={loadAll}
              className="inline-flex min-h-9 items-center gap-1.5 rounded-xl border border-[#e3ddd3] bg-[#faf9f6] px-3 text-xs font-semibold text-[#222c3d] transition hover:bg-[#f5ede0]"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Làm mới
            </button>
            <button
              type="button"
              onClick={() => setShowForm((v) => !v)}
              className="inline-flex min-h-9 items-center gap-1.5 rounded-xl bg-[#1d283a] px-3.5 text-xs font-semibold text-white transition hover:bg-[#31415c]"
            >
              <Plus className="h-4 w-4" /> Thêm Model
            </button>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2 rounded-xl border border-[#ece7de] bg-[#faf8f4] p-3">
          {activeChain.length === 0 ? (
            <span className="text-[13px] font-medium text-[#843e20]">
              Chưa có AI Key nào đang hoạt động.
            </span>
          ) : (
            activeChain.map((p, idx) => (
              <div key={p.id} className="flex items-center gap-2">
                <div
                  className={`rounded-lg border px-3 py-1.5 text-xs font-semibold tabular-nums ${
                    p.status === "healthy"
                      ? "border-[#c4e2d0] bg-[#e8f3ec] text-[#246447]"
                      : "border-[#e6c099] bg-[#fff4e2] text-[#843e20]"
                  }`}
                >
                  #{idx + 1} {p.name}
                  <span className="ml-1 font-normal opacity-80">({p.model_name})</span>
                </div>
                {idx < activeChain.length - 1 && (
                  <ArrowRight className="h-3.5 w-3.5 text-[#8c857b]" />
                )}
              </div>
            ))
          )}
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-[#edc1b1] bg-[#fff4ee] px-3.5 py-2.5 text-[13px] font-medium text-[#8c331f]">
          <ShieldAlert className="h-4 w-4 shrink-0" /> {error}
        </div>
      )}

      {/* Add Provider Form */}
      {showForm && (
        <form onSubmit={handleCreate} className={`${cardCls} border-[#e6c099] p-5 shadow-md`}>
          <h3 className="mb-4 flex items-center gap-2 text-sm font-bold text-[#1d283a]">
            <KeyRound className="h-4 w-4 text-[#9a4524]" />
            Thêm AI Model / API Key
          </h3>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-[#344054]">Nhà cung cấp</label>
              <select
                value={providerType}
                onChange={(e) => handlePresetChange(e.target.value as ProviderType)}
                className={inputCls}
              >
                <option value="openrouter">OpenRouter</option>
                <option value="groq">Groq</option>
                <option value="gemini">Google Gemini</option>
                <option value="openai">OpenAI</option>
                <option value="ollama">Ollama</option>
                <option value="custom">Custom OpenAI-Compatible</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-[#344054]">Tên hiển thị</label>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="VD: OpenRouter Primary"
                className={inputCls}
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-[#344054]">Model ID</label>
              <input
                type="text"
                required
                value={modelName}
                onChange={(e) => setModelName(e.target.value)}
                placeholder="VD: openai/gpt-4o-mini"
                className={inputCls}
              />
              {currentPreset && currentPreset.recommended_models.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1">
                  {currentPreset.recommended_models.map((m) => (
                    <button
                      key={m}
                      type="button"
                      onClick={() => setModelName(m)}
                      className="rounded-md border border-[#e6dfd3] bg-[#faf8f4] px-2 py-0.5 text-[11px] font-medium text-[#596272] transition hover:border-[#d59e78] hover:bg-[#fff0dd] hover:text-[#843e20]"
                    >
                      {m}
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-[#344054]">API Key</label>
              <input
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={providerType === "ollama" ? "Không bắt buộc" : "Nhập API Key"}
                className={inputCls}
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-[#344054]">Base URL</label>
              <input
                type="text"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                className={inputCls}
              />
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="mb-1 block text-xs font-semibold text-[#344054]">Ưu tiên</label>
                <input
                  type="number"
                  min={1}
                  max={999}
                  value={priority}
                  onChange={(e) => setPriority(Number(e.target.value))}
                  className={inputCls}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-[#344054]">Timeout (s)</label>
                <input
                  type="number"
                  min={5}
                  max={120}
                  value={timeoutSec}
                  onChange={(e) => setTimeoutSec(Number(e.target.value))}
                  className={inputCls}
                />
              </div>
            </div>
          </div>

          <div className="mt-4 flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="min-h-10 rounded-xl border border-[#e3ddd3] px-4 text-xs font-semibold text-[#596272] hover:bg-[#faf8f4]"
            >
              Hủy
            </button>
            <button
              type="submit"
              disabled={saving}
              className="inline-flex min-h-10 items-center gap-1.5 rounded-xl bg-[#1d283a] px-4 text-xs font-semibold text-white hover:bg-[#31415c] disabled:opacity-50"
            >
              {saving && <Loader2 className="h-3.5 w-3.5 animate-spin" />} Lưu cấu hình
            </button>
          </div>
        </form>
      )}

      {/* Provider Pool List */}
      <div className={`overflow-hidden ${cardCls}`}>
        <div className="border-b border-[#ece7de] bg-[#faf8f4] px-5 py-3.5">
          <h3 className="text-sm font-bold text-[#1d283a]">
            Danh sách AI Models &amp; API Keys ({providers.length})
          </h3>
        </div>

        {providers.length === 0 ? (
          <div className="p-8 text-center text-[13px] text-[#667085]">Chưa có API Key nào.</div>
        ) : (
          <div className="divide-y divide-[#f1ede6]">
            {providers.map((p, idx) => {
              const badge = STATUS_BADGE[p.status] ?? STATUS_BADGE.disabled;
              const testRes = testResults[p.id];
              const successRate =
                p.total_requests > 0
                  ? Math.round((p.total_successes / p.total_requests) * 100)
                  : 100;

              return (
                <div key={p.id} className="p-4 transition-colors hover:bg-[#fcf9f3]">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <div className="flex flex-col items-center gap-0.5 rounded-xl border border-[#e8e2d8] bg-[#faf8f4] p-1">
                        <button
                          type="button"
                          onClick={() => handleMove(idx, -1)}
                          disabled={idx === 0}
                          className="p-0.5 text-[#667085] hover:text-[#1d283a] disabled:opacity-30"
                          title="Tăng ưu tiên"
                        >
                          <ArrowUp className="h-3.5 w-3.5" />
                        </button>
                        <span className="text-xs font-bold tabular-nums text-[#9a4524]">
                          P{p.priority}
                        </span>
                        <button
                          type="button"
                          onClick={() => handleMove(idx, 1)}
                          disabled={idx === providers.length - 1}
                          className="p-0.5 text-[#667085] hover:text-[#1d283a] disabled:opacity-30"
                          title="Giảm ưu tiên"
                        >
                          <ArrowDown className="h-3.5 w-3.5" />
                        </button>
                      </div>

                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-[14px] font-bold text-[#1d283a]">{p.name}</span>
                          <span className="rounded-md bg-[#e7f0fe] px-2 py-0.5 text-xs font-semibold text-[#345990]">
                            {p.provider_type}
                          </span>
                          <span
                            className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${badge.cls}`}
                          >
                            {badge.label}
                          </span>
                        </div>

                        <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs tabular-nums text-[#667085]">
                          <span>
                            Model: <strong className="text-[#1d283a]">{p.model_name}</strong>
                          </span>
                          <span>Key: {p.api_key_masked}</span>
                          <span>
                            Requests: <strong className="text-[#1d283a]">{p.total_requests}</strong>{" "}
                            ({successRate}%)
                          </span>
                          <span>TB: {Math.round(p.avg_latency_ms)} ms</span>
                        </div>

                        {p.last_error && (
                          <p className="mt-1.5 flex items-center gap-1.5 text-xs font-medium text-[#8c331f]">
                            <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                            {p.last_error}
                          </p>
                        )}
                        {testRes && (
                          <p
                            className={`mt-1.5 flex items-center gap-1.5 text-xs font-medium tabular-nums ${
                              testRes.ok ? "text-[#246447]" : "text-[#8c331f]"
                            }`}
                          >
                            {testRes.ok ? (
                              <>
                                <CheckCircle2 className="h-3.5 w-3.5" /> Kết nối tốt ({testRes.latency_ms} ms):{" "}
                                {testRes.response_preview}
                              </>
                            ) : (
                              <>
                                <ShieldAlert className="h-3.5 w-3.5" /> Lỗi ({testRes.latency_ms} ms):{" "}
                                {testRes.error}
                              </>
                            )}
                          </p>
                        )}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => handleTest(p.id)}
                        disabled={testingId === p.id}
                        className="inline-flex min-h-8 items-center gap-1 rounded-lg border border-[#e3ddd3] bg-[#faf9f6] px-2.5 text-xs font-semibold text-[#222c3d] transition hover:border-[#d59e78] hover:bg-[#fff0dd]"
                      >
                        {testingId === p.id ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Zap className="h-3.5 w-3.5 text-[#b7602e]" />
                        )}
                        Kiểm tra
                      </button>

                      <button
                        type="button"
                        onClick={() => {
                          setEditingKeyId(editingKeyId === p.id ? null : p.id);
                          setNewKeyInput("");
                        }}
                        className="min-h-8 rounded-lg border border-[#e3ddd3] bg-white px-2.5 text-xs font-semibold text-[#434e60] transition hover:bg-[#faf8f4]"
                      >
                        Đổi Key
                      </button>

                      {(p.status === "cooldown" || p.status === "invalid") && (
                        <button
                          type="button"
                          onClick={() => handleReset(p.id)}
                          className="inline-flex min-h-8 items-center gap-1 rounded-lg border border-[#c4e2d0] bg-[#e8f3ec] px-2.5 text-xs font-semibold text-[#246447] transition hover:bg-[#d5ebd9]"
                        >
                          <RotateCcw className="h-3.5 w-3.5" /> Khôi phục
                        </button>
                      )}

                      <button
                        type="button"
                        onClick={() => handleToggle(p)}
                        className={`min-h-8 rounded-lg px-2.5 text-xs font-semibold transition ${
                          p.is_enabled
                            ? "border border-[#e3ddd3] bg-white text-[#596272] hover:bg-[#fff4e2] hover:text-[#843e20]"
                            : "bg-[#246447] text-white hover:bg-[#1c5038]"
                        }`}
                      >
                        {p.is_enabled ? "Tắt" : "Bật"}
                      </button>

                      <button
                        type="button"
                        onClick={() => handleDelete(p.id)}
                        className="rounded-lg p-1.5 text-[#667085] transition hover:bg-[#fff4ee] hover:text-[#8c331f]"
                        title="Xóa"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>

                  {editingKeyId === p.id && (
                    <div className="mt-3 flex items-center gap-2 rounded-xl border border-[#e3ddd3] bg-[#faf8f4] p-2">
                      <input
                        type="password"
                        value={newKeyInput}
                        onChange={(e) => setNewKeyInput(e.target.value)}
                        placeholder="Nhập API Key mới..."
                        className="min-h-9 flex-1 bg-transparent px-2 text-[13px] text-[#222c3d] focus:outline-none"
                      />
                      <button
                        type="button"
                        onClick={() => handleUpdateKey(p.id)}
                        className="min-h-9 rounded-lg bg-[#1d283a] px-3.5 text-xs font-semibold text-white hover:bg-[#31415c]"
                      >
                        Cập nhật
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Failover Audit Log */}
      <div className={`overflow-hidden ${cardCls}`}>
        <div className="flex items-center justify-between border-b border-[#ece7de] bg-[#faf8f4] px-5 py-3.5">
          <h3 className="flex items-center gap-2 text-sm font-bold text-[#1d283a]">
            <Activity className="h-4 w-4 text-[#9a4524]" />
            Nhật ký chuyển đổi Model
          </h3>
          <span className="text-xs font-medium tabular-nums text-[#667085]">
            {events.length} sự kiện
          </span>
        </div>

        {events.length === 0 ? (
          <div className="p-8 text-center text-[13px] text-[#667085]">
            Chưa ghi nhận sự cố chuyển đổi nào.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left font-sans text-[13px] leading-5 text-[#222c3d]">
              <thead className="border-b border-[#ece7de] bg-[#faf8f4] text-[11px] font-semibold uppercase tracking-[0.06em] text-[#667085]">
                <tr>
                  <th className="whitespace-nowrap px-5 py-3.5">Thời gian</th>
                  <th className="whitespace-nowrap px-5 py-3.5">Model lỗi</th>
                  <th className="whitespace-nowrap px-5 py-3.5">Chuyển sang</th>
                  <th className="whitespace-nowrap px-5 py-3.5">Loại lỗi</th>
                  <th className="px-5 py-3.5">Chi tiết</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#f1ede6]">
                {events.map((ev) => (
                  <tr key={ev.id} className="transition-colors hover:bg-[#fcf9f3]">
                    <td className="whitespace-nowrap px-5 py-3.5 align-middle tabular-nums text-[#596272]">
                      {new Date(ev.created_at).toLocaleString("vi-VN")}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5 align-middle font-medium text-[#8c331f]">
                      {ev.from_provider_name}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5 align-middle font-semibold text-[#246447]">
                      {ev.to_provider_name}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5 align-middle">
                      <span className="rounded-md bg-[#fff4e2] px-2.5 py-1 text-xs font-semibold tabular-nums text-[#843e20]">
                        {ev.error_type} {ev.http_status ? `(${ev.http_status})` : ""}
                      </span>
                    </td>
                    <td className="max-w-xs truncate px-5 py-3.5 align-middle text-[#596272]">
                      {ev.error_message}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
