import React, { useState } from 'react';
import {
  X,
  Sparkles,
  Key,
  CheckCircle2,
  AlertCircle,
  ExternalLink,
  ShieldCheck,
  Zap,
  Server,
  Eye,
  EyeOff,
  Cpu,
  RefreshCw,
  Edit3,
  List,
} from 'lucide-react';
import { useAI } from '../../context/AIContext';
import { api } from '../../services/api';

const PROVIDER_INFO = {
  gemini: {
    name: 'Google Gemini',
    badge: 'Disarankan (Cepat, Akurat & Kuota Besar)',
    badgeColor: 'bg-tertiary-container text-tertiary border-tertiary/30',
    helpUrl: 'https://aistudio.google.com/app/apikey',
    helpText: 'Dapatkan API Key gratis di Google AI Studio',
    defaultModel: 'gemini-2.5-flash',
    models: [
      { id: 'gemini-2.5-flash', label: 'Gemini 2.5 Flash (Rekomendasi - Cepat, Akurat & Multimodal)', badge: 'Terkini' },
      { id: 'gemini-2.5-pro', label: 'Gemini 2.5 Pro (Flagship Reasoning & Analisis Kuantitatif)', badge: 'Terkini' },
      { id: 'gemini-2.0-flash', label: 'Gemini 2.0 Flash (Stabil & Cepat)', badge: 'Stabil' },
      { id: 'gemini-2.0-flash-lite', label: 'Gemini 2.0 Flash Lite (Ultra Ringan)', badge: 'Cepat' },
      { id: 'gemini-2.0-flash-thinking-exp-01-21', label: 'Gemini 2.0 Flash Thinking Exp (Deep Reasoning)', badge: 'Reasoning' },
      { id: 'gemini-2.0-pro-exp-02-05', label: 'Gemini 2.0 Pro Experimental', badge: 'Reasoning' },
      { id: 'gemini-1.5-flash', label: 'Gemini 1.5 Flash (Standar 1.5)', badge: 'Legacy' },
      { id: 'gemini-1.5-flash-8b', label: 'Gemini 1.5 Flash 8B', badge: 'Legacy' },
      { id: 'gemini-1.5-pro', label: 'Gemini 1.5 Pro (Long Context)', badge: 'Legacy' },
      { id: 'gemini-1.0-pro', label: 'Gemini 1.0 Pro', badge: 'Legacy' },
    ],
    placeholder: 'AIzaSy...',
  },
  openai: {
    name: 'OpenAI',
    badge: 'Industry Standard',
    badgeColor: 'bg-primary-fixed text-primary border-primary/30',
    helpUrl: 'https://platform.openai.com/api-keys',
    helpText: 'Buat Secret Key di OpenAI Platform',
    defaultModel: 'gpt-4o-mini',
    models: [
      { id: 'gpt-5', label: 'GPT-5 (Generasi Terbaru Flagship)', badge: 'Terkini' },
      { id: 'gpt-5-mini', label: 'GPT-5 Mini (Generasi Terbaru Ringan)', badge: 'Terkini' },
      { id: 'gpt-4.5-preview', label: 'GPT-4.5 Preview (Next-Gen Flagship OpenAI)', badge: 'Terkini' },
      { id: 'gpt-4o', label: 'GPT-4o (Flagship Multimodal Omnichannel)', badge: 'Flagship' },
      { id: 'gpt-4o-mini', label: 'GPT-4o Mini (Rekomendasi - Ringan & Hemat)', badge: 'Rekomendasi' },
      { id: 'o3-mini', label: 'o3-mini (High-Speed Reasoning Model)', badge: 'Reasoning' },
      { id: 'o1', label: 'o1 (Full Reasoning Penalaran Tingkat Tinggi)', badge: 'Reasoning' },
      { id: 'o1-mini', label: 'o1-mini (Reasoning Ringkas & Cepat)', badge: 'Reasoning' },
      { id: 'gpt-4-turbo', label: 'GPT-4 Turbo (High Context 128k)', badge: 'Standar' },
      { id: 'gpt-3.5-turbo', label: 'GPT-3.5 Turbo (Legacy)', badge: 'Legacy' },
    ],
    placeholder: 'sk-proj-...',
  },
  deepseek: {
    name: 'DeepSeek',
    badge: 'High Reasoning & Hemat',
    badgeColor: 'bg-[#1a2329] text-[#7be3b5] border-[#2e4444]',
    helpUrl: 'https://platform.deepseek.com',
    helpText: 'Dapatkan API Key di DeepSeek Open Platform',
    defaultModel: 'deepseek-chat',
    models: [
      { id: 'deepseek-chat', label: 'DeepSeek-V3 Chat (Cepat, Akurat & Super Hemat)', badge: 'Rekomendasi' },
      { id: 'deepseek-reasoner', label: 'DeepSeek-R1 (Penalaran Kuantitatif / Reasoning)', badge: 'Reasoning' },
    ],
    placeholder: 'sk-...',
  },
  groq: {
    name: 'Groq',
    badge: 'Ultra Fast Latency (<300ms)',
    badgeColor: 'bg-[#2a2112] text-[#e6b34b] border-[#523e1d]',
    helpUrl: 'https://console.groq.com/keys',
    helpText: 'Dapatkan API Key di Groq Console',
    defaultModel: 'llama-3.3-70b-versatile',
    models: [
      { id: 'llama-3.3-70b-versatile', label: 'Llama 3.3 70B Versatile (Rekomendasi Groq)', badge: 'Rekomendasi' },
      { id: 'deepseek-r1-distill-llama-70b', label: 'DeepSeek R1 Distill 70B (LPU Ultra-Fast Reasoning)', badge: 'Reasoning' },
      { id: 'llama-3.1-70b-versatile', label: 'Llama 3.1 70B Versatile', badge: 'Standar' },
      { id: 'llama-3.1-8b-instant', label: 'Llama 3.1 8B Instant (Ultra Cepat <150ms)', badge: 'Cepat' },
      { id: 'mixtral-8x7b-32768', label: 'Mixtral 8x7B (32k Context)', badge: 'Standar' },
      { id: 'gemma2-9b-it', label: 'Gemma 2 9B IT (Google on Groq)', badge: 'Standar' },
    ],
    placeholder: 'gsk_...',
  },
  custom: {
    name: 'Custom (Ollama / vLLM)',
    badge: 'Self-Hosted / Local',
    badgeColor: 'bg-[#1c221f] text-on-surface-variant border-white/10',
    helpUrl: 'https://ollama.com',
    helpText: 'Gunakan endpoint OpenAI-compatible lokal/remote',
    defaultModel: 'custom-model',
    models: [
      { id: 'custom-model', label: 'Custom Model (Ollama / vLLM / Local)', badge: 'Custom' }
    ],
    placeholder: 'Opsional jika tidak butuh token',
  },
};

export default function AISettingsModal() {
  const {
    isSettingsOpen,
    closeSettings,
    aiConfig,
    saveAiConfig,
    testConnection,
    testingConnection,
    testResult,
    setTestResult,
  } = useAI();

  const [provider, setProvider] = useState(aiConfig.provider || 'gemini');
  const [apiKey, setApiKey] = useState(aiConfig.apiKey || '');
  const [model, setModel] = useState(aiConfig.model || 'gemini-3.8-flash');
  const [baseUrl, setBaseUrl] = useState(aiConfig.baseUrl || '');
  const [showKey, setShowKey] = useState(false);
  const [savedAlert, setSavedAlert] = useState(false);

  // Live model fetching from remote API
  const [liveModels, setLiveModels] = useState({});
  const [fetchingLiveModels, setFetchingLiveModels] = useState(false);
  const [isCustomModelMode, setIsCustomModelMode] = useState(false);

  if (!isSettingsOpen) return null;

  const currentProviderInfo = PROVIDER_INFO[provider] || PROVIDER_INFO.gemini;
  const activeModelList = liveModels[provider] || currentProviderInfo.models;

  const handleProviderChange = (newProv) => {
    setProvider(newProv);
    const info = PROVIDER_INFO[newProv];
    if (info) {
      setModel(info.defaultModel);
    }
    setTestResult(null);
  };

  const handleSave = () => {
    saveAiConfig({
      provider,
      apiKey: apiKey.trim(),
      model: model.trim(),
      baseUrl: baseUrl.trim(),
    });
    setSavedAlert(true);
    setTimeout(() => setSavedAlert(false), 2500);
  };

  const handleTest = async () => {
    const res = await testConnection({
      provider,
      apiKey: apiKey.trim(),
      model: model.trim(),
      baseUrl: baseUrl.trim(),
    });
    if (res?.available_models && res.available_models.length > 0) {
      setLiveModels((prev) => ({ ...prev, [provider]: res.available_models }));
    }
  };

  const handleFetchLiveModels = async () => {
    if (!apiKey.trim()) {
      alert('Masukkan API Key terlebih dahulu untuk mengambil daftar model live.');
      return;
    }
    setFetchingLiveModels(true);
    try {
      const data = await api.getAIModels({
        provider,
        apiKey: apiKey.trim(),
        baseUrl: baseUrl.trim(),
      });
      if (data?.models && data.models.length > 0) {
        setLiveModels((prev) => ({ ...prev, [provider]: data.models }));
      }
    } catch (e) {
      console.warn('Gagal memuat model live dari API', e);
    } finally {
      setFetchingLiveModels(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-in fade-in duration-200">
      <div
        className="relative w-full max-w-2xl clay-card rounded-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-white/[0.08] bg-[#0b0e0d]/85">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 rounded-xl clay-btn-primary flex items-center justify-center">
              <Sparkles className="w-5 h-5 text-[#090c08]" />
            </div>
            <div>
              <h2 className="text-base font-headline font-bold text-on-surface flex items-center space-x-2">
                <span>Konfigurasi API AI Analyst</span>
                <span className="text-[10px] px-2.5 py-0.5 rounded-md bg-primary-fixed border border-primary/30 text-primary font-mono">
                  Multi-Provider & Model Terkini
                </span>
              </h2>
              <p className="text-xs text-on-surface-variant">
                Pilih provider dan model AI terbaru (Gemini 2.5 / 2.0, GPT-4o, DeepSeek, Groq)
              </p>
            </div>
          </div>
          <button
            onClick={closeSettings}
            className="p-2 rounded-lg neu-btn text-on-surface-variant hover:text-on-surface cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content */}
        <div className="p-6 space-y-6 max-h-[80vh] overflow-y-auto custom-scrollbar">
          {/* Fallback Notice Banner */}
          <div className="p-3.5 rounded-xl neu-inset flex items-start space-x-3 text-xs text-on-surface-variant">
            <ShieldCheck className="w-4 h-4 text-primary flex-shrink-0 mt-0.5" />
            <div className="leading-relaxed">
              <strong className="text-on-surface">Intelligent Heuristic Fallback:</strong> Sistem siap pakai secara
              instan. Saat Anda memasukkan API Key, sistem langsung beralih ke analisis penalaran neural real-time.
            </div>
          </div>

          {/* Provider Selection Tabs */}
          <div className="space-y-2">
            <label className="text-xs font-bold uppercase tracking-wider text-on-surface-variant flex items-center space-x-1.5">
              <Cpu className="w-3.5 h-3.5 text-primary" />
              <span>Pilih Penyedia AI (Provider)</span>
            </label>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
              {Object.entries(PROVIDER_INFO).map(([key, info]) => {
                const isSelected = provider === key;
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => handleProviderChange(key)}
                    className={`p-2.5 rounded-xl text-left transition-all relative cursor-pointer ${
                      isSelected
                        ? 'clay-btn-primary text-[#090c08]'
                        : 'neu-btn text-on-surface-variant hover:text-on-surface'
                    }`}
                  >
                    <div className="text-xs font-bold truncate">{info.name}</div>
                    <div className={`text-[10px] truncate mt-0.5 ${isSelected ? 'text-[#090c08]/75 font-semibold' : 'text-secondary'}`}>
                      {info.defaultModel}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Active Provider Badge & Link */}
          <div className="flex flex-wrap items-center justify-between gap-2 p-3.5 rounded-xl neu-inset text-xs">
            <div className="flex items-center space-x-2">
              <span className="text-on-surface-variant">Penyedia Terpilih:</span>
              <span className="font-bold text-on-surface">{currentProviderInfo.name}</span>
              <span className={`px-2.5 py-0.5 rounded-md text-[10px] border ${currentProviderInfo.badgeColor}`}>
                {currentProviderInfo.badge}
              </span>
            </div>
            <a
              href={currentProviderInfo.helpUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center space-x-1 text-primary hover:underline font-semibold text-xs"
            >
              <span>{currentProviderInfo.helpText}</span>
              <ExternalLink className="w-3 h-3" />
            </a>
          </div>

          {/* API Key Input */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-bold uppercase tracking-wider text-on-surface-variant flex items-center space-x-1.5">
                <Key className="w-3.5 h-3.5 text-primary" />
                <span>API Key {currentProviderInfo.name}</span>
              </label>
              <span className="text-[11px] text-secondary">Tersimpan aman di browser Anda</span>
            </div>
            <div className="relative">
              <input
                type={showKey ? 'text' : 'password'}
                value={apiKey}
                onChange={(e) => {
                  setApiKey(e.target.value);
                  setTestResult(null);
                }}
                placeholder={currentProviderInfo.placeholder}
                className="w-full px-4 py-2.5 pr-10 rounded-xl neu-inset text-on-surface font-mono text-xs focus:outline-none focus:border-primary/60 placeholder:text-secondary transition-all"
              />
              <button
                type="button"
                onClick={() => setShowKey(!showKey)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-on-surface-variant hover:text-on-surface cursor-pointer"
              >
                {showKey ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          {/* Model Selection Section */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-bold uppercase tracking-wider text-on-surface-variant flex items-center space-x-1.5">
                <Zap className="w-3.5 h-3.5 text-primary" />
                <span>Model AI ({activeModelList.length} Pilihan Tersedia)</span>
              </label>

              <div className="flex items-center space-x-2">
                <button
                  type="button"
                  onClick={handleFetchLiveModels}
                  disabled={fetchingLiveModels || !apiKey.trim()}
                  className="flex items-center space-x-1 text-[11px] text-primary hover:underline disabled:opacity-40 disabled:cursor-not-allowed font-medium transition-colors cursor-pointer"
                  title="Tarik daftar model live langsung dari Google / OpenAI API"
                >
                  <RefreshCw className={`w-3 h-3 ${fetchingLiveModels ? 'animate-spin' : ''}`} />
                  <span>{fetchingLiveModels ? 'Mengambil...' : 'Perbarui dari API'}</span>
                </button>

                <span className="text-outline">•</span>

                <button
                  type="button"
                  onClick={() => setIsCustomModelMode(!isCustomModelMode)}
                  className="flex items-center space-x-1 text-[11px] text-on-surface-variant hover:text-on-surface transition-colors cursor-pointer"
                >
                  {isCustomModelMode ? (
                    <>
                      <List className="w-3 h-3 text-primary" />
                      <span>Pilih dari List</span>
                    </>
                  ) : (
                    <>
                      <Edit3 className="w-3 h-3 text-primary" />
                      <span>Ketik Kustom</span>
                    </>
                  )}
                </button>
              </div>
            </div>

            {isCustomModelMode ? (
              <div className="space-y-1">
                <input
                  type="text"
                  value={model}
                  onChange={(e) => {
                    setModel(e.target.value);
                    setTestResult(null);
                  }}
                  placeholder="Contoh: gemini-2.5-flash atau gemini-2.0-flash-thinking-exp-01-21"
                  className="w-full px-4 py-2.5 rounded-xl neu-inset text-on-surface font-mono text-xs focus:outline-none focus:border-primary/60 placeholder:text-secondary"
                />
                <p className="text-[11px] text-secondary">
                  Anda dapat mengetik ID model baru apa pun yang dirilis oleh penyedia.
                </p>
              </div>
            ) : (
              <select
                value={model}
                onChange={(e) => {
                  setModel(e.target.value);
                  setTestResult(null);
                }}
                className="w-full px-3.5 py-2.5 rounded-xl neu-inset text-on-surface font-mono text-xs focus:outline-none focus:border-primary/60 cursor-pointer"
              >
                {activeModelList.map((m) => {
                  const mId = typeof m === 'string' ? m : m.id;
                  const mLabel = typeof m === 'string' ? m : m.label;
                  const mBadge = typeof m === 'object' && m.badge ? `[${m.badge}] ` : '';
                  const isRec = mId === currentProviderInfo.defaultModel;
                  return (
                    <option key={mId} value={mId} className="bg-[#131815] text-on-surface">
                      {mBadge}
                      {mLabel} {isRec ? '★ Rekomendasi' : ''}
                    </option>
                  );
                })}
              </select>
            )}
          </div>

          {/* Custom Base URL */}
          <div className="space-y-2">
            <label className="text-xs font-bold uppercase tracking-wider text-on-surface-variant flex items-center space-x-1.5">
              <Server className="w-3.5 h-3.5 text-primary" />
              <span>Custom Base URL (Opsional)</span>
            </label>
            <input
              type="text"
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              placeholder="https://generativelanguage.googleapis.com/v1beta atau https://api.openai.com/v1"
              className="w-full px-3.5 py-2.5 rounded-xl neu-inset text-on-surface font-mono text-xs focus:outline-none focus:border-primary/60 placeholder:text-secondary"
            />
          </div>

          {/* Test Connection Result Alert */}
          {testResult && (
            <div
              className={`p-3.5 rounded-xl border flex items-start space-x-3 text-xs animate-in fade-in duration-200 ${
                testResult.success
                  ? 'bg-tertiary-container border-tertiary/35 text-on-tertiary-container'
                  : 'bg-error-container border-error/35 text-on-error-container'
              }`}
            >
              {testResult.success ? (
                <CheckCircle2 className="w-4 h-4 text-tertiary flex-shrink-0 mt-0.5" />
              ) : (
                <AlertCircle className="w-4 h-4 text-error flex-shrink-0 mt-0.5" />
              )}
              <div className="space-y-1">
                <div className="font-semibold">{testResult.message}</div>
                {testResult.latency_ms > 0 && (
                  <div className="font-mono text-[11px] opacity-80">
                    Ping Latensi: {testResult.latency_ms} ms
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Success Save Feedback */}
          {savedAlert && (
            <div className="p-3 rounded-xl bg-tertiary-container border border-tertiary/35 text-on-tertiary-container text-xs flex items-center space-x-2">
              <CheckCircle2 className="w-4 h-4 text-tertiary" />
              <span>Pengaturan API AI berhasil disimpan!</span>
            </div>
          )}
        </div>

        {/* Footer Actions */}
        <div className="flex items-center justify-between px-6 py-4 border-t border-white/[0.08] bg-[#0b0e0d]/85">
          <button
            type="button"
            onClick={handleTest}
            disabled={testingConnection || !apiKey.trim()}
            className="flex items-center space-x-1.5 px-4 py-2 rounded-lg text-xs font-semibold neu-btn text-on-surface cursor-pointer"
          >
            {testingConnection ? (
              <>
                <div className="w-3.5 h-3.5 border-2 border-primary border-t-transparent rounded-full animate-spin"></div>
                <span>Menguji...</span>
              </>
            ) : (
              <>
                <Zap className="w-3.5 h-3.5 text-primary" />
                <span>Test Koneksi AI</span>
              </>
            )}
          </button>

          <div className="flex items-center space-x-2.5">
            <button
              type="button"
              onClick={closeSettings}
              className="px-4 py-2 rounded-lg text-xs font-semibold neu-btn text-on-surface-variant hover:text-on-surface cursor-pointer"
            >
              Tutup
            </button>
            <button
              type="button"
              onClick={handleSave}
              className="flex items-center space-x-1.5 px-5 py-2 rounded-lg text-xs font-bold clay-btn-primary cursor-pointer"
            >
              <CheckCircle2 className="w-4 h-4" />
              <span>Simpan Konfigurasi</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
