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
  healthy: { label: "Hoạt động tốt", cls: "bg-[#e8f3ec] text-[#246447] border-[#c4e2d0]" },
  cooldown: { label: "Cooldown (Tạm nghỉ)", cls: "bg-[#fff4e2] text-[#843e20] border-[#e6c099]" },
  invalid: { label: "Key lỗi (401/403)", cls: "bg-[#fff4ee] text-[#8c331f] border-[#edc1b1]" },
  disabled: { label: "Đã tắt", cls: "bg-[#f3f1ec] text-[#596272] border-[#ded9d0]" },
};

const inputCls =
  "min-h-11 w-full rounded-xl border border-[#dfd9cf] bg-white px-3 text-xs text-[#222c3d] placeholder:text-[#636b78]";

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
  const [modelName, setModelName] = useState("google/gemini-2.5-flash");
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
      setError(e instanceof Error ? e.message : "Test thất bại.");
    } finally {
      setTestingId(null);
    }
  };

  const handleReset = async (id: string) => {
    try {
      await resetProvider(token, id);
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Reset thất bại.");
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
      {/* Failover Architecture Summary Card */}
      <div className="rounded-[18px] border border-[#e6dfd3] bg-white p-5 shadow-[0_2px_10px_#32230a06]">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="flex items-center gap-2 text-base font-extrabold text-[#222c3d]">
              <ShieldCheck className="h-5 w-5 text-[#246447]" />
              Chuỗi Tự động Chuyển đổi Đa Mô hình (Zero-Downtime Failover Pool)
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-[#596272]">
              Khi 1 API Key hết quota (402/429), sai key (401/403) hoặc model lỗi/timeout (5xx), hệ
              thống tự ngắt mạch và đẩy yêu cầu sang model tiếp theo ngay lập tức. Toàn bộ API Key
              được mã hóa Fernet AES trong SQLite.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={loadAll}
              className="inline-flex min-h-11 items-center gap-1.5 rounded-xl border border-[#e3dfd7] bg-[#faf9f6] px-3.5 text-xs font-semibold text-[#222c3d] transition hover:bg-[#f8ecdc]"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Làm mới
            </button>
            <button
              onClick={() => setShowForm((v) => !v)}
              className="inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-[#253248] px-4 text-xs font-bold text-white transition hover:bg-[#3a4b66]"
            >
              <Plus className="h-4 w-4" /> Thêm AI Model / API Key
            </button>
          </div>
        </div>

        {/* Visual Failover Chain */}
        <div className="mt-4 flex flex-wrap items-center gap-2 rounded-xl border border-[#efebe3] bg-[#faf8f4] p-3">
          {activeChain.length === 0 ? (
            <span className="rounded-lg border border-[#e6c099] bg-[#fff4e2] px-3 py-1.5 text-xs font-medium text-[#843e20]">
              Chưa có AI Key hoạt động — hệ thống đang chạy dự phòng Extractive Grounded Fallback
            </span>
          ) : (
            <>
              {activeChain.map((p, idx) => (
                <div key={p.id} className="flex items-center gap-2">
                  <div
                    className={`rounded-lg border px-3 py-1.5 text-xs font-semibold ${
                      p.status === "healthy"
                        ? "border-[#c4e2d0] bg-[#e8f3ec] text-[#246447]"
                        : "border-[#e6c099] bg-[#fff4e2] text-[#843e20]"
                    }`}
                  >
                    <span className="font-mono font-bold">#{idx + 1}</span> {p.name}{" "}
                    <span className="font-normal opacity-80">({p.model_name})</span>
                  </div>
                  <ArrowRight className="h-3.5 w-3.5 text-[#8c857b]" />
                </div>
              ))}
              <div className="rounded-lg border border-[#c9dcf7] bg-[#e7f0fe] px-3 py-1.5 text-xs font-semibold text-[#345990]">
                Extractive Grounded Fallback (Không bao giờ sập)
              </div>
            </>
          )}
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-[#edc1b1] bg-[#fff4ee] p-3 text-xs font-medium text-[#8c331f]">
          <ShieldAlert className="h-4 w-4 shrink-0" /> {error}
        </div>
      )}

      {/* Add Provider Form */}
      {showForm && (
        <form
          onSubmit={handleCreate}
          className="rounded-[18px] border border-[#e6c099] bg-white p-5 shadow-md"
        >
          <h3 className="mb-4 flex items-center gap-2 text-sm font-extrabold text-[#222c3d]">
            <KeyRound className="h-4 w-4 text-[#9a4524]" />
            Thêm AI Provider / API Key mới vào Failover Pool
          </h3>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-bold text-[#222c3d]">Nhà cung cấp</label>
              <select
                value={providerType}
                onChange={(e) => handlePresetChange(e.target.value as ProviderType)}
                className={inputCls}
              >
                <option value="openrouter">OpenRouter (Gemini / GPT / Llama / Mistral)</option>
                <option value="groq">Groq (Llama 3.3 / 3.1 siêu nhanh)</option>
                <option value="gemini">Google Gemini Direct API</option>
                <option value="openai">OpenAI Direct API</option>
                <option value="ollama">Ollama Self-Hosted (VPS / Local)</option>
                <option value="custom">Custom OpenAI-Compatible</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-bold text-[#222c3d]">Tên hiển thị</label>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="VD: OpenRouter Key #1 (Gemini Flash)"
                className={inputCls}
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-bold text-[#222c3d]">Model ID</label>
              <input
                type="text"
                required
                value={modelName}
                onChange={(e) => setModelName(e.target.value)}
                placeholder="VD: google/gemini-2.5-flash"
                className={`${inputCls} font-mono`}
              />
              {currentPreset && currentPreset.recommended_models.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1">
                  {currentPreset.recommended_models.map((m) => (
                    <button
                      key={m}
                      type="button"
                      onClick={() => setModelName(m)}
                      className="rounded-md border border-[#e6dfd3] bg-[#faf8f4] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#596272] hover:border-[#d59e78] hover:bg-[#fff0dd] hover:text-[#843e20]"
                    >
                      {m}
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div>
              <label className="mb-1 block text-xs font-bold text-[#222c3d]">
                API Key (mã hóa AES trước khi lưu)
              </label>
              <input
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={
                  providerType === "ollama" ? "(Để trống cho Ollama)" : "sk-... / gsk_... / AIza..."
                }
                className={`${inputCls} font-mono`}
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-bold text-[#222c3d]">Base URL</label>
              <input
                type="text"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                className={`${inputCls} font-mono`}
              />
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="mb-1 block text-xs font-bold text-[#222c3d]">
                  Ưu tiên (1 = cao nhất)
                </label>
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
                <label className="mb-1 block text-xs font-bold text-[#222c3d]">Timeout (giây)</label>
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
              className="min-h-11 rounded-xl border border-[#e3dfd7] px-4 text-xs font-semibold text-[#596272] hover:bg-[#faf8f4]"
            >
              Hủy
            </button>
            <button
              type="submit"
              disabled={saving}
              className="inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-[#253248] px-4 text-xs font-bold text-white hover:bg-[#3a4b66] disabled:opacity-50"
            >
              {saving && <Loader2 className="h-3.5 w-3.5 animate-spin" />} Lưu vào Failover Pool
            </button>
          </div>
        </form>
      )}

      {/* Provider Pool List */}
      <div className="overflow-hidden rounded-[18px] border border-[#e6dfd3] bg-white">
        <div className="border-b border-[#ede8e0] bg-[#faf8f4] px-5 py-3.5">
          <h3 className="text-sm font-bold text-[#222c3d]">
            Danh sách AI Models &amp; API Keys ({providers.length})
          </h3>
        </div>

        {providers.length === 0 ? (
          <div className="p-8 text-center text-xs text-[#596272]">
            Chưa có API Key nào. Bấm <strong>“Thêm AI Model / API Key”</strong> để cấu hình nhiều
            key từ OpenRouter, Groq, Gemini hoặc OpenAI.
          </div>
        ) : (
          <div className="divide-y divide-[#efebe3]">
            {providers.map((p, idx) => {
              const badge = STATUS_BADGE[p.status] ?? STATUS_BADGE.disabled;
              const testRes = testResults[p.id];
              const successRate =
                p.total_requests > 0
                  ? Math.round((p.total_successes / p.total_requests) * 100)
                  : 100;

              return (
                <div key={p.id} className="p-4 transition hover:bg-[#fffaf3]">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <div className="flex flex-col items-center gap-0.5 rounded-lg border border-[#e6dfd3] bg-[#faf8f4] p-1">
                        <button
                          onClick={() => handleMove(idx, -1)}
                          disabled={idx === 0}
                          className="p-0.5 text-[#596272] hover:text-[#222c3d] disabled:opacity-30"
                          title="Tăng độ ưu tiên"
                        >
                          <ArrowUp className="h-3.5 w-3.5" />
                        </button>
                        <span className="font-mono text-[11px] font-bold text-[#9a4524]">
                          P{p.priority}
                        </span>
                        <button
                          onClick={() => handleMove(idx, 1)}
                          disabled={idx === providers.length - 1}
                          className="p-0.5 text-[#596272] hover:text-[#222c3d] disabled:opacity-30"
                          title="Giảm độ ưu tiên"
                        >
                          <ArrowDown className="h-3.5 w-3.5" />
                        </button>
                      </div>

                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-bold text-[#222c3d]">{p.name}</span>
                          <span className="rounded-md bg-[#e7f0fe] px-2 py-0.5 font-mono text-[11px] font-semibold text-[#345990]">
                            {p.provider_type}
                          </span>
                          <span
                            className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${badge.cls}`}
                          >
                            {badge.label}
                          </span>
                        </div>

                        <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-[#596272]">
                          <span>
                            Model: <code className="font-semibold text-[#222c3d]">{p.model_name}</code>
                          </span>
                          <span>
                            Key: <code className="text-[#434e60]">{p.api_key_masked}</code>
                          </span>
                          <span>
                            Requests: <strong className="text-[#222c3d]">{p.total_requests}</strong> ({successRate}% OK)
                          </span>
                          <span>Avg: {Math.round(p.avg_latency_ms)} ms</span>
                        </div>

                        {p.last_error && (
                          <p className="mt-1.5 flex items-center gap-1 text-[11px] font-medium text-[#8c331f]">
                            <AlertTriangle className="h-3 w-3 shrink-0" />
                            Lỗi gần nhất: {p.last_error}
                          </p>
                        )}
                        {testRes && (
                          <p
                            className={`mt-1.5 flex items-center gap-1 text-[11px] font-medium ${
                              testRes.ok ? "text-[#246447]" : "text-[#8c331f]"
                            }`}
                          >
                            {testRes.ok ? (
                              <>
                                <CheckCircle2 className="h-3.5 w-3.5" /> Ping OK ({testRes.latency_ms}ms):{" "}
                                {testRes.response_preview}
                              </>
                            ) : (
                              <>
                                <ShieldAlert className="h-3.5 w-3.5" /> Ping lỗi ({testRes.latency_ms}ms):{" "}
                                {testRes.error}
                              </>
                            )}
                          </p>
                        )}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        onClick={() => handleTest(p.id)}
                        disabled={testingId === p.id}
                        className="inline-flex min-h-9 items-center gap-1 rounded-lg border border-[#e3dfd7] bg-[#faf9f6] px-2.5 text-xs font-semibold text-[#222c3d] hover:border-[#d59e78] hover:bg-[#fff0dd]"
                      >
                        {testingId === p.id ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Zap className="h-3.5 w-3.5 text-[#b7602e]" />
                        )}
                        Test Key
                      </button>

                      <button
                        onClick={() => {
                          setEditingKeyId(editingKeyId === p.id ? null : p.id);
                          setNewKeyInput("");
                        }}
                        className="min-h-9 rounded-lg border border-[#e3dfd7] bg-white px-2.5 text-xs font-semibold text-[#434e60] hover:bg-[#faf8f4]"
                      >
                        Đổi Key
                      </button>

                      {(p.status === "cooldown" || p.status === "invalid") && (
                        <button
                          onClick={() => handleReset(p.id)}
                          className="inline-flex min-h-9 items-center gap-1 rounded-lg border border-[#c4e2d0] bg-[#e8f3ec] px-2.5 text-xs font-semibold text-[#246447] hover:bg-[#d5ebd9]"
                        >
                          <RotateCcw className="h-3.5 w-3.5" /> Khôi phục
                        </button>
                      )}

                      <button
                        onClick={() => handleToggle(p)}
                        className={`min-h-9 rounded-lg px-2.5 text-xs font-semibold ${
                          p.is_enabled
                            ? "border border-[#e3dfd7] bg-white text-[#596272] hover:bg-[#fff4e2] hover:text-[#843e20]"
                            : "bg-[#246447] text-white hover:bg-[#1c5038]"
                        }`}
                      >
                        {p.is_enabled ? "Tắt" : "Bật"}
                      </button>

                      <button
                        onClick={() => handleDelete(p.id)}
                        className="rounded-lg p-2 text-[#596272] hover:bg-[#fff4ee] hover:text-[#8c331f]"
                        title="Xóa provider"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>

                  {editingKeyId === p.id && (
                    <div className="mt-3 flex items-center gap-2 rounded-xl border border-[#dfd9cf] bg-[#faf8f4] p-2">
                      <input
                        type="password"
                        value={newKeyInput}
                        onChange={(e) => setNewKeyInput(e.target.value)}
                        placeholder="Nhập API Key mới (tự động reset trạng thái healthy)..."
                        className="min-h-10 flex-1 bg-transparent px-2 text-xs text-[#222c3d] focus:outline-none"
                      />
                      <button
                        onClick={() => handleUpdateKey(p.id)}
                        className="min-h-10 rounded-lg bg-[#253248] px-3.5 text-xs font-bold text-white hover:bg-[#3a4b66]"
                      >
                        Cập nhật Key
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
      <div className="overflow-hidden rounded-[18px] border border-[#e6dfd3] bg-white">
        <div className="flex items-center justify-between border-b border-[#ede8e0] bg-[#faf8f4] px-5 py-3.5">
          <h3 className="flex items-center gap-2 text-sm font-bold text-[#222c3d]">
            <Activity className="h-4 w-4 text-[#9a4524]" />
            Nhật ký Tự động Chuyển đổi Model (Failover Audit Log)
          </h3>
          <span className="text-xs text-[#596272]">{events.length} sự kiện gần nhất</span>
        </div>

        {events.length === 0 ? (
          <div className="p-6 text-center text-xs text-[#596272]">
            Chưa ghi nhận sự cố failover nào — toàn bộ yêu cầu đều thành công ở model ưu tiên cao nhất.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#faf8f4] text-[11px] font-bold uppercase text-[#596272]">
                <tr>
                  <th className="px-4 py-2.5">Thời gian</th>
                  <th className="px-4 py-2.5">Model lỗi</th>
                  <th className="px-4 py-2.5">Chuyển sang</th>
                  <th className="px-4 py-2.5">Loại lỗi</th>
                  <th className="px-4 py-2.5">Chi tiết</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#efebe3]">
                {events.map((ev) => (
                  <tr key={ev.id} className="hover:bg-[#fffaf3]">
                    <td className="whitespace-nowrap px-4 py-2.5 font-mono text-[11px] text-[#596272]">
                      {new Date(ev.created_at).toLocaleString("vi-VN")}
                    </td>
                    <td className="px-4 py-2.5 font-medium text-[#8c331f]">
                      {ev.from_provider_name}
                    </td>
                    <td className="px-4 py-2.5 font-semibold text-[#246447]">
                      {ev.to_provider_name}
                    </td>
                    <td className="px-4 py-2.5">
                      <span className="rounded-md bg-[#fff4e2] px-2 py-0.5 font-mono text-[11px] font-semibold text-[#843e20]">
                        {ev.error_type} {ev.http_status ? `(${ev.http_status})` : ""}
                      </span>
                    </td>
                    <td className="max-w-xs truncate px-4 py-2.5 text-[#596272]">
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
