import React, { useState, useEffect } from 'react';
import {
  Sparkles,
  CheckCircle2,
  ShieldCheck,
  Target,
  ArrowRight,
  Compass,
  RefreshCw,
  Zap,
  TrendingUp,
  BarChart3,
  Flame,
  Layers,
  Calculator,
  MessageSquare,
  Send,
  AlertTriangle,
  Info,
  DollarSign,
  Percent,
} from 'lucide-react';
import { useAI } from '../../context/AIContext';
import { api } from '../../services/api';
import { formatCurrency, formatPercent } from '../../utils/formatters';

// Safe inline markdown renderer (replaces dangerouslySetInnerHTML to prevent XSS)
function renderSafeInlineMarkdown(text) {
  if (!text) return null;
  const parts = String(text).split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code key={idx} className="px-1 py-0.5 rounded bg-white/[0.06] font-mono text-[11px] text-primary">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export default function AISummaryCard({
  aiSummary = {},
  aiOptions = {},
  symbol = '',
  currentPrice = 0,
  executionPlan = null,
}) {
  const { isConfigured, aiConfig, openSettings } = useAI();

  // Active Tab: 'overview' | 'scalping' | 'swing' | 'investing' | 'scenarios' | 'calculator' | 'chat'
  const [activeTab, setActiveTab] = useState('overview');
  const [entryMode, setEntryMode] = useState('maker'); // 'maker' (0% Fee) | 'taker' (0.02% Fee)

  // Option-specific data states
  const [optionsData, setOptionsData] = useState({
    overview: aiSummary,
    scalping: aiOptions.scalping || null,
    swing: aiOptions.swing || null,
    investing: aiOptions.investing || null,
    scenarios: aiOptions.scenarios || null,
  });

  const [loadingMode, setLoadingMode] = useState(false);
  const [chatPrompt, setChatPrompt] = useState('');
  const [chatHistory, setChatHistory] = useState([]);
  const [chatLoading, setChatLoading] = useState(false);

  // Position Sizing Calculator state
  const [accountCapital, setAccountCapital] = useState(10000);
  const [riskTolerancePct, setRiskTolerancePct] = useState(1.5);

  // Synchronize optionsData when props update
  useEffect(() => {
    setOptionsData((prev) => ({
      ...prev,
      overview: aiSummary,
      scalping: aiOptions.scalping || prev.scalping,
      swing: aiOptions.swing || prev.swing,
      investing: aiOptions.investing || prev.investing,
      scenarios: aiOptions.scenarios || prev.scenarios,
    }));
  }, [aiSummary, aiOptions]);

  // Request fresh analysis for a specific mode from backend / AI
  const fetchAnalysisForMode = async (mode, customPrompt = null) => {
    if (!symbol) return;
    setLoadingMode(true);
    try {
      const res = await api.queryAIAnalysis(symbol, {
        mode,
        customPrompt,
        provider: aiConfig.provider,
        apiKey: aiConfig.apiKey,
        model: aiConfig.model,
        baseUrl: aiConfig.baseUrl,
      });

      if (mode === 'chat') {
        setChatHistory((prev) => [
          ...prev,
          { role: 'user', content: customPrompt },
          { role: 'ai', content: res.answer, isLive: res.is_live_ai, model: res.model },
        ]);
      } else {
        setOptionsData((prev) => ({ ...prev, [mode]: res }));
      }
    } catch (err) {
      console.error(`Failed to fetch AI analysis for mode ${mode}`, err);
    } finally {
      setLoadingMode(false);
    }
  };

  const handleTabChange = (tabKey) => {
    setActiveTab(tabKey);
    // If data not yet cached for this tab, fetch it
    if (
      tabKey !== 'calculator' &&
      tabKey !== 'chat' &&
      !optionsData[tabKey] &&
      symbol
    ) {
      fetchAnalysisForMode(tabKey);
    }
  };

  const handleRefreshCurrent = () => {
    if (activeTab === 'calculator' || activeTab === 'chat') {
      fetchAnalysisForMode('overview');
    } else {
      fetchAnalysisForMode(activeTab);
    }
  };

  const handleSendChat = async (promptToSend) => {
    const text = promptToSend || chatPrompt;
    if (!text.trim()) return;
    setChatPrompt('');
    setChatLoading(true);
    try {
      const res = await api.queryAIAnalysis(symbol, {
        mode: 'chat',
        customPrompt: text,
        provider: aiConfig.provider,
        apiKey: aiConfig.apiKey,
        model: aiConfig.model,
        baseUrl: aiConfig.baseUrl,
      });
      setChatHistory((prev) => [
        ...prev,
        { role: 'user', content: text },
        { role: 'ai', content: res.answer, isLive: res.is_live_ai, model: res.model },
      ]);
    } catch (err) {
      setChatHistory((prev) => [
        ...prev,
        { role: 'user', content: text },
        { role: 'ai', content: 'Gagal memproses pertanyaan. Pastikan backend aktif.' },
      ]);
    } finally {
      setChatLoading(false);
    }
  };

  // Helper values for active data
  const currentOverview = optionsData.overview || {};
  const isBullish = currentOverview.verdict === 'BULLISH';
  const isBearish = currentOverview.verdict === 'BEARISH';
  const activeParams = currentOverview.parameters || {};
  const entryRef = activeParams.entry || currentPrice || 100;
  const tpRef = activeParams.tp || entryRef * 1.05;
  const slRef = activeParams.sl || entryRef * 0.95;

  // Position Sizing Calculation
  const riskDollar = accountCapital * (riskTolerancePct / 100);
  const slDistance = Math.abs(entryRef - slRef);
  const positionUnits = slDistance > 0 ? riskDollar / slDistance : 0;
  const positionValueDollar = positionUnits * entryRef;
  const tpDistance = Math.abs(tpRef - entryRef);
  const potentialProfitDollar = positionUnits * tpDistance;
  const effectiveRR = slDistance > 0 ? (tpDistance / slDistance).toFixed(2) : '2.0';

  const tabs = [
    { key: 'overview', label: 'Ikhtisar & Sinyal', icon: Zap },
    { key: 'scalping', label: 'Scalping (1m-15m)', icon: Flame },
    { key: 'swing', label: 'Swing Trade', icon: TrendingUp },
    { key: 'investing', label: 'Investasi & Makro', icon: Layers },
    { key: 'scenarios', label: 'Multi-Skenario', icon: BarChart3 },
    { key: 'calculator', label: 'Kalkulator Risiko', icon: Calculator },
    { key: 'chat', label: 'Tanya AI Analyst', icon: MessageSquare },
  ];

  return (
    <div
      className={`rounded-3xl clay-card space-y-5 transition-all overflow-hidden ${
        isBullish
          ? 'glow-bullish'
          : isBearish
          ? 'glow-bearish'
          : 'glow-primary'
      }`}
    >
      {/* Top Bar: Header, AI Status Badge & Actions */}
      <div className="p-5 pb-0 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-outline-variant/60 pb-4">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 rounded-2xl clay-btn-primary flex items-center justify-center">
              <Sparkles className="w-5 h-5 text-white" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <span className="text-xs font-bold text-primary uppercase tracking-widest">
                  AI Quantitative Command Center
                </span>
                <span className="text-xs text-outline">•</span>
                <span className="text-xs font-mono text-on-surface-variant">{symbol}</span>
              </div>
              <h3 className="text-base font-headline font-bold text-on-surface mt-0.5">
                {currentOverview.headline || 'Quantitative Multi-Asset Trading Intelligence'}
              </h3>
            </div>
          </div>

          {/* Right AI Status Pill & Config Actions */}
          <div className="flex flex-wrap items-center gap-2">
            {isConfigured ? (
              <button
                type="button"
                onClick={openSettings}
                className="flex items-center space-x-1.5 px-3 py-1 rounded-full bg-tertiary-container border border-tertiary/25 text-on-tertiary-container text-xs font-semibold clay-pill hover:opacity-90 transition-all cursor-pointer"
                title={`Model: ${aiConfig.model} (${aiConfig.provider.toUpperCase()}) — Klik untuk ubah`}
              >
                <span className="w-2 h-2 rounded-full bg-tertiary animate-pulse"></span>
                <span>
                  {aiConfig.provider.toUpperCase()} ({aiConfig.model})
                </span>
              </button>
            ) : (
              <button
                type="button"
                onClick={openSettings}
                className="flex items-center space-x-1.5 px-3 py-1 rounded-full bg-primary-fixed border border-primary/25 text-primary text-xs font-semibold clay-pill hover:opacity-90 transition-all cursor-pointer"
                title="Klik untuk menghubungkan API Key AI (Gemini, OpenAI, DeepSeek, Groq)"
              >
                <span className="w-2 h-2 rounded-full bg-primary"></span>
                <span>Engine Kuantitatif Lokal • Set AI Key</span>
              </button>
            )}

            <button
              type="button"
              onClick={handleRefreshCurrent}
              disabled={loadingMode}
              className="p-2 rounded-xl neu-btn text-on-surface-variant hover:text-on-surface disabled:opacity-50 cursor-pointer"
              title="Perbarui Analisis"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loadingMode ? 'animate-spin text-primary' : ''}`} />
            </button>
          </div>
        </div>

        {/* Tab Navigation Menu */}
        <div className="flex items-center space-x-2 overflow-x-auto no-scrollbar pb-1.5 pt-0.5 px-0.5">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const isTabActive = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                onClick={() => handleTabChange(tab.key)}
                className={`flex items-center space-x-1.5 px-3.5 py-2 rounded-2xl text-xs font-bold transition-all whitespace-nowrap cursor-pointer ${
                  isTabActive
                    ? 'clay-btn-primary text-on-primary'
                    : 'neu-btn text-on-surface-variant hover:text-on-surface'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Main Tab Content Area */}
      <div className="p-5 pt-0">
        {loadingMode ? (
          <div className="py-16 text-center space-y-3">
            <div className="w-7 h-7 border-2 border-primary border-t-transparent rounded-full animate-spin mx-auto"></div>
            <p className="text-xs text-on-surface-variant font-medium font-mono">
              AI Quantitative Engine sedang menghitung & menyintesis data pasar...
            </p>
          </div>
        ) : (
          <>
            {/* ==================== TAB 1: IKHTISAR & SINYAL ==================== */}
            {activeTab === 'overview' && (
              <div className="space-y-5">
                {/* Verdict Header */}
                <div className="flex items-center justify-between p-3.5 rounded-2xl neu-inset">
                  <div className="flex items-center space-x-2.5">
                    <span className="text-xs text-on-surface-variant">Keputusan Sinyal:</span>
                    <span
                      className={`px-3.5 py-1 rounded-full text-xs font-black tracking-widest uppercase border clay-pill ${
                        isBullish
                          ? 'bg-tertiary-container text-on-tertiary-container border-tertiary/25'
                          : isBearish
                          ? 'bg-error-container text-on-error-container border-error/25'
                          : 'bg-[#241e11] text-[#e6b34b] border-[#e6b34b]/25'
                      }`}
                    >
                      {currentOverview.verdict || 'NEUTRAL'} VERDICT
                    </span>
                  </div>
                  <div className="text-xs text-on-surface-variant">
                    Confidence: <strong className="text-primary font-mono">{currentOverview.confidence || 75}%</strong>
                  </div>
                </div>

                {/* Main Narrative */}
                <div className="text-sm text-on-surface leading-relaxed neu-inset p-4 rounded-2xl">
                  {currentOverview.summary_text}
                </div>

                {/* Key Findings */}
                {currentOverview.key_points && currentOverview.key_points.length > 0 && (
                  <div className="space-y-2">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-on-surface-variant">
                      Temuan Kunci Kuantitatif
                    </h4>
                    <div className="grid gap-2 text-xs">
                      {currentOverview.key_points.map((pt, i) => (
                        <div
                          key={i}
                          className="flex items-start space-x-2.5 p-3 rounded-2xl neu-inset text-on-surface"
                        >
                          <CheckCircle2 className="w-4 h-4 text-primary flex-shrink-0 mt-0.5" />
                          <span>{renderSafeInlineMarkdown(pt)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* MEXC Execution Plan & 0% Maker Fee Optimizer */}
                {activeParams && (
                  <div className="pt-3 border-t border-outline-variant/60 space-y-3">
                    {/* Entry Mode Toggle & Trade Validity */}
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 neu-inset p-1 rounded-2xl text-xs font-mono">
                        <button
                          type="button"
                          onClick={() => setEntryMode('maker')}
                          className={`px-3 py-1.5 rounded-xl font-bold transition-all cursor-pointer ${
                            entryMode === 'maker'
                              ? 'clay-btn-primary text-on-primary'
                              : 'text-on-surface-variant hover:text-on-surface'
                          }`}
                        >
                          Maker Limit (0.00% Fee)
                        </button>
                        <button
                          type="button"
                          onClick={() => setEntryMode('taker')}
                          className={`px-3 py-1.5 rounded-xl font-bold transition-all cursor-pointer ${
                            entryMode === 'taker'
                              ? 'bg-[#241e11] text-[#e6b34b] border border-[#e6b34b]/25 clay-pill'
                              : 'text-on-surface-variant hover:text-on-surface'
                          }`}
                        >
                          Taker Breakout (0.02% Fee)
                        </button>
                      </div>

                      {executionPlan && (
                        <div className="flex flex-wrap items-center gap-2 text-xs font-mono">
                          <span
                            className={`px-2.5 py-1 rounded-full font-bold border clay-pill ${
                              executionPlan.trade_validity === 'EXECUTABLE_HIGH_EDGE'
                                ? 'bg-tertiary-container text-on-tertiary-container border-tertiary/25'
                                : 'bg-[#241e11] text-[#e6b34b] border-[#e6b34b]/25'
                            }`}
                          >
                            {executionPlan.trade_validity || 'EXECUTABLE_HIGH_EDGE'} • Net EV:{' '}
                            {Number(executionPlan.net_expected_value_pct || 0) >= 0 ? '+' : ''}
                            {Number(executionPlan.net_expected_value_pct || 0).toFixed(2)}%
                          </span>
                          <span className="px-2.5 py-1 rounded-full neu-inset text-primary font-bold">
                            Safe Lev: {executionPlan.position_sizing?.safe_max_leverage || '5x'} • Half-Kelly:{' '}
                            {executionPlan.position_sizing?.half_kelly_capital_fraction_pct ?? 10}%
                          </span>
                        </div>
                      )}
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-center">
                      <div className="p-3.5 rounded-2xl bg-[#122026] border border-[#38bdf8]/25 clay-pill">
                        <div className="text-[11px] text-[#7dd3fc] font-semibold">
                          {entryMode === 'maker' ? 'Maker Limit (0% Fee)' : 'Taker Market (0.02%)'}
                        </div>
                        <div className="text-sm font-bold font-mono text-on-surface mt-1">
                          {formatCurrency(
                            entryMode === 'maker'
                              ? executionPlan?.maker_limit_entry || activeParams.entry
                              : executionPlan?.aggressive_market_entry || activeParams.entry,
                            'crypto',
                            symbol
                          )}
                        </div>
                      </div>

                      <div className="p-3.5 rounded-2xl bg-tertiary-container border border-tertiary/25 clay-pill">
                        <div className="text-[11px] text-on-tertiary-container font-semibold flex items-center justify-center space-x-1">
                          <Target className="w-3.5 h-3.5" />
                          <span>Split TP1 (50%) / TP2</span>
                        </div>
                        <div className="text-xs font-black font-mono text-tertiary mt-1">
                          {formatCurrency(executionPlan?.tp1 || activeParams.tp, 'crypto', symbol)} /{' '}
                          {formatCurrency(executionPlan?.tp2 || activeParams.tp, 'crypto', symbol)}
                        </div>
                      </div>

                      <div className="p-3.5 rounded-2xl bg-error-container border border-error/25 clay-pill">
                        <div className="text-[11px] text-on-error-container font-semibold flex items-center justify-center space-x-1">
                          <ShieldCheck className="w-3.5 h-3.5" />
                          <span>SL (MEXC Fair Price)</span>
                        </div>
                        <div className="text-sm font-black font-mono text-error mt-1">
                          {formatCurrency(executionPlan?.sl || activeParams.sl, 'crypto', symbol)}
                        </div>
                      </div>

                      <div className="p-3.5 rounded-2xl bg-primary-fixed border border-primary/25 clay-pill">
                        <div className="text-[11px] text-primary font-semibold flex items-center justify-center space-x-1">
                          <Compass className="w-3.5 h-3.5" />
                          <span>Net R:R (After Fee)</span>
                        </div>
                        <div className="text-sm font-black font-mono text-primary mt-1">
                          1:{executionPlan?.net_rr_after_mexc_fees || activeParams.risk_reward?.replace('1:', '') || '2.0'}
                        </div>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* ==================== TAB 2: SCALPING (1M-15M) ==================== */}
            {activeTab === 'scalping' && (
              <div className="space-y-4">
                {optionsData.scalping ? (
                  <>
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 rounded-2xl bg-[#241e11] border border-[#e6b34b]/25 clay-pill">
                      <div>
                        <span className="text-[10px] font-bold text-[#e6b34b] uppercase tracking-wider">
                          Intraday Scalp Momentum Setup
                        </span>
                        <h4 className="text-sm font-bold text-on-surface mt-0.5">
                          {optionsData.scalping.headline}
                        </h4>
                      </div>
                      <span className="px-3 py-1 rounded-full text-xs font-black uppercase tracking-wider bg-black/40 text-[#e6b34b] border border-[#e6b34b]/30 clay-pill self-start sm:self-auto">
                        BIAS: {optionsData.scalping.scalp_bias}
                      </span>
                    </div>

                    {/* Execution Trigger Box */}
                    <div className="p-3.5 rounded-2xl neu-inset text-xs space-y-1">
                      <div className="text-[#e6b34b] font-semibold flex items-center space-x-1.5">
                        <Flame className="w-3.5 h-3.5" />
                        <span>Kondisi Pemicu Eksekusi (Trigger)</span>
                      </div>
                      <p className="text-on-surface leading-relaxed font-medium">
                        {optionsData.scalping.execution_trigger}
                      </p>
                    </div>

                    {/* Quick Scalp Price Targets */}
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-center">
                      <div className="p-3 rounded-2xl neu-inset">
                        <div className="text-[11px] text-on-surface-variant">Rentang Entry</div>
                        <div className="text-xs font-bold font-mono text-on-surface mt-1">
                          ${optionsData.scalping.entry_zone?.min?.toLocaleString()} - $
                          {optionsData.scalping.entry_zone?.max?.toLocaleString()}
                        </div>
                      </div>

                      <div className="p-3 rounded-2xl bg-tertiary-container border border-tertiary/25 clay-pill">
                        <div className="text-[11px] text-on-tertiary-container font-semibold">Scalp TP1 (Cepat)</div>
                        <div className="text-sm font-black font-mono text-tertiary mt-1">
                          ${optionsData.scalping.take_profit_1?.toLocaleString()}
                        </div>
                      </div>

                      <div className="p-3 rounded-2xl bg-tertiary-container border border-tertiary/25 clay-pill">
                        <div className="text-[11px] text-on-tertiary-container font-semibold">Scalp TP2 (Runner)</div>
                        <div className="text-sm font-black font-mono text-tertiary mt-1">
                          ${optionsData.scalping.take_profit_2?.toLocaleString()}
                        </div>
                      </div>

                      <div className="p-3 rounded-2xl bg-error-container border border-error/25 clay-pill">
                        <div className="text-[11px] text-on-error-container font-semibold">Tight Stop Loss</div>
                        <div className="text-sm font-black font-mono text-error mt-1">
                          ${optionsData.scalping.stop_loss_tight?.toLocaleString()}
                        </div>
                      </div>
                    </div>

                    {/* Volume & Invalidation */}
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                      <div className="p-3.5 rounded-2xl neu-inset">
                        <span className="text-primary font-bold block mb-1">Analisis Volume & Orderflow</span>
                        <p className="text-on-surface">{optionsData.scalping.volume_verdict}</p>
                      </div>
                      <div className="p-3.5 rounded-2xl bg-error-container border border-error/25 clay-pill">
                        <span className="text-on-error-container font-bold block mb-1 flex items-center space-x-1">
                          <AlertTriangle className="w-3.5 h-3.5" />
                          <span>Aturan Pembatalan (Invalidation)</span>
                        </span>
                        <p className="text-on-surface">{optionsData.scalping.invalidation_condition}</p>
                      </div>
                    </div>

                    {/* Pro Tips */}
                    {optionsData.scalping.tips && (
                      <div className="p-3.5 rounded-2xl neu-inset text-xs space-y-1">
                        <span className="text-on-surface-variant font-semibold">Tips Eksekusi Cepat:</span>
                        <ul className="list-disc list-inside text-on-surface space-y-0.5">
                          {optionsData.scalping.tips.map((t, idx) => (
                            <li key={idx}>{t}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </>
                ) : (
                  <div className="text-center py-8 text-xs text-on-surface-variant">
                    Klik tab ini atau tombol refresh untuk memuat strategi scalping.
                  </div>
                )}
              </div>
            )}

            {/* ==================== TAB 3: SWING TRADING ==================== */}
            {activeTab === 'swing' && (
              <div className="space-y-4">
                {optionsData.swing ? (
                  <>
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 rounded-2xl bg-primary-fixed border border-primary/25 clay-pill">
                      <div>
                        <span className="text-[10px] font-bold text-primary uppercase tracking-wider">
                          Multi-Day / Weekly Swing Framework
                        </span>
                        <h4 className="text-sm font-bold text-on-surface mt-0.5">
                          {optionsData.swing.headline}
                        </h4>
                      </div>
                      <span className="px-3 py-1 rounded-full text-xs font-black uppercase tracking-wider clay-btn-primary self-start sm:self-auto">
                        BIAS: {optionsData.swing.swing_bias}
                      </span>
                    </div>

                    {/* Fibonacci Levels Card */}
                    {optionsData.swing.fibonacci_levels && (
                      <div className="p-4 rounded-2xl neu-inset space-y-2.5">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-bold text-on-surface">Level Fibonacci Retracement</span>
                          <span className="text-on-surface-variant text-[11px]">Berdasarkan Swing High & Low</span>
                        </div>
                        <div className="grid grid-cols-3 gap-2.5 text-center text-xs">
                          <div className="p-2.5 rounded-2xl neu-card">
                            <span className="text-on-surface-variant text-[10px] block">Fib 0.382</span>
                            <span className="font-mono font-bold text-on-surface">
                              ${optionsData.swing.fibonacci_levels.fib_0382?.toLocaleString()}
                            </span>
                          </div>
                          <div className="p-2.5 rounded-2xl neu-card">
                            <span className="text-on-surface-variant text-[10px] block">Fib 0.500 (Ekuilibrium)</span>
                            <span className="font-mono font-bold text-on-surface">
                              ${optionsData.swing.fibonacci_levels.fib_0500?.toLocaleString()}
                            </span>
                          </div>
                          <div className="p-2.5 rounded-2xl bg-[#241e11] border border-[#e6b34b]/25 clay-pill">
                            <span className="text-[#e6b34b] text-[10px] font-bold block">
                              Fib 0.618 (Golden Pocket)
                            </span>
                            <span className="font-mono font-bold text-[#e6b34b]">
                              ${optionsData.swing.fibonacci_levels.fib_0618?.toLocaleString()}
                            </span>
                          </div>
                        </div>
                      </div>
                    )}

                    {/* Key Zones & Strategy */}
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                      <div className="p-3.5 rounded-2xl neu-inset space-y-1">
                        <span className="font-bold text-tertiary block">Zona Support Kunci</span>
                        <div className="text-on-surface font-mono text-[11px]">
                          Level 1: ${optionsData.swing.key_support_zone?.level1?.toLocaleString()} | Level 2: $
                          {optionsData.swing.key_support_zone?.level2?.toLocaleString()}
                        </div>
                      </div>
                      <div className="p-3.5 rounded-2xl neu-inset space-y-1">
                        <span className="font-bold text-error block">Zona Resisten Kunci</span>
                        <div className="text-on-surface font-mono text-[11px]">
                          Level 1: ${optionsData.swing.key_resistance_zone?.level1?.toLocaleString()} | Level 2: $
                          {optionsData.swing.key_resistance_zone?.level2?.toLocaleString()}
                        </div>
                      </div>
                    </div>

                    <div className="p-3.5 rounded-2xl neu-inset text-xs space-y-1">
                      <span className="text-primary font-bold block">Strategi Entri & Akumulasi</span>
                      <p className="text-on-surface leading-relaxed">
                        {optionsData.swing.entry_strategy}
                      </p>
                    </div>

                    <div className="p-3.5 rounded-2xl neu-inset text-xs space-y-1">
                      <span className="text-[#e6b34b] font-bold block">Aturan Trailing Stop</span>
                      <p className="text-on-surface leading-relaxed">
                        {optionsData.swing.trailing_stop_rule}
                      </p>
                    </div>
                  </>
                ) : (
                  <div className="text-center py-8 text-xs text-on-surface-variant">
                    Memuat data swing trade...
                  </div>
                )}
              </div>
            )}

            {/* ==================== TAB 4: INVESTASI & MAKRO ==================== */}
            {activeTab === 'investing' && (
              <div className="space-y-4">
                {optionsData.investing ? (
                  <>
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 rounded-2xl bg-tertiary-container border border-tertiary/25 clay-pill">
                      <div>
                        <span className="text-[10px] font-bold text-on-tertiary-container uppercase tracking-wider">
                          Thesis Investasi Fundamental & Makro
                        </span>
                        <h4 className="text-sm font-bold text-on-surface mt-0.5">
                          {optionsData.investing.headline}
                        </h4>
                      </div>
                      <span className="px-3 py-1 rounded-full text-xs font-black uppercase tracking-wider bg-black/40 text-tertiary border border-tertiary/30 clay-pill self-start sm:self-auto">
                        {optionsData.investing.verdict}
                      </span>
                    </div>

                    <div className="p-4 rounded-2xl neu-inset text-xs space-y-2">
                      <span className="font-bold text-primary block">Struktur Likuiditas &amp; Derivatif MEXC</span>
                      <p className="text-on-surface leading-relaxed">
                        {optionsData.investing.macro_impact_analysis}
                      </p>
                    </div>

                    {/* DCA Accumulation Tiers */}
                    {optionsData.investing.dca_accumulation_tiers && (
                      <div className="space-y-2">
                        <span className="text-xs font-bold uppercase tracking-wider text-on-surface-variant">
                          Layer Akumulasi Dollar-Cost Averaging (DCA)
                        </span>
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
                          {optionsData.investing.dca_accumulation_tiers.map((tier, idx) => (
                            <div
                              key={idx}
                              className="p-3.5 rounded-2xl neu-inset space-y-1 text-center"
                            >
                              <div className="text-[11px] text-on-surface-variant">{tier.tier}</div>
                              <div className="text-sm font-black font-mono text-primary">
                                ${tier.price_target?.toLocaleString()}
                              </div>
                              <div className="text-[10px] text-secondary font-semibold">
                                Alokasi: {tier.allocation_pct}%
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    <div className="p-3.5 rounded-2xl neu-inset text-xs space-y-1">
                      <span className="font-bold text-on-surface">Kesehatan Ekosistem & Developer</span>
                      <p className="text-on-surface-variant">{optionsData.investing.dev_ecosystem_health}</p>
                    </div>
                  </>
                ) : (
                  <div className="text-center py-8 text-xs text-on-surface-variant">
                    Memuat analisis investasi...
                  </div>
                )}
              </div>
            )}

            {/* ==================== TAB 5: MULTI-SKENARIO ==================== */}
            {activeTab === 'scenarios' && (
              <div className="space-y-4">
                {optionsData.scenarios ? (
                  <>
                    <div className="p-3.5 rounded-2xl neu-inset text-xs flex items-center justify-between">
                      <span className="font-bold text-on-surface">Simulasi Probabilitas Pasar:</span>
                      <span className="text-on-surface-variant">{optionsData.scenarios.recommended_overall_posture}</span>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-3 gap-3.5">
                      {/* Bull Case */}
                      <div className="p-4 rounded-2xl bg-tertiary-container border border-tertiary/25 clay-pill space-y-2.5">
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-black text-on-tertiary-container uppercase tracking-wider">
                            Bullish Case
                          </span>
                          <span className="text-xs font-black font-mono px-2 py-0.5 rounded-full bg-black/40 text-tertiary border border-tertiary/25">
                            {optionsData.scenarios.bull_case?.probability_pct}%
                          </span>
                        </div>
                        <div className="text-base font-black font-mono text-on-surface">
                          Target: ${optionsData.scenarios.bull_case?.target_price?.toLocaleString()}
                        </div>
                        <p className="text-xs text-on-surface leading-relaxed">
                          <strong>Katalis:</strong> {optionsData.scenarios.bull_case?.catalyst}
                        </p>
                        <div className="text-[11px] text-on-tertiary-container font-medium pt-1 border-t border-white/10">
                          <strong>Aksi:</strong> {optionsData.scenarios.bull_case?.action}
                        </div>
                      </div>

                      {/* Base Case */}
                      <div className="p-4 rounded-2xl neu-inset space-y-2.5">
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-black text-on-surface uppercase tracking-wider">
                            Base Case (Konsolidasi)
                          </span>
                          <span className="text-xs font-black font-mono px-2 py-0.5 rounded-full bg-white/10 text-on-surface">
                            {optionsData.scenarios.base_case?.probability_pct}%
                          </span>
                        </div>
                        <div className="text-base font-black font-mono text-on-surface">
                          Range: {optionsData.scenarios.base_case?.target_range}
                        </div>
                        <p className="text-xs text-on-surface-variant leading-relaxed">
                          <strong>Katalis:</strong> {optionsData.scenarios.base_case?.catalyst}
                        </p>
                        <div className="text-[11px] text-on-surface font-medium pt-1 border-t border-outline-variant/60">
                          <strong>Aksi:</strong> {optionsData.scenarios.base_case?.action}
                        </div>
                      </div>

                      {/* Bear Case */}
                      <div className="p-4 rounded-2xl bg-error-container border border-error/25 clay-pill space-y-2.5">
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-black text-on-error-container uppercase tracking-wider">
                            Bearish Case
                          </span>
                          <span className="text-xs font-black font-mono px-2 py-0.5 rounded-full bg-black/40 text-error border border-error/25">
                            {optionsData.scenarios.bear_case?.probability_pct}%
                          </span>
                        </div>
                        <div className="text-base font-black font-mono text-on-surface">
                          Target: ${optionsData.scenarios.bear_case?.target_price?.toLocaleString()}
                        </div>
                        <p className="text-xs text-on-surface leading-relaxed">
                          <strong>Katalis:</strong> {optionsData.scenarios.bear_case?.catalyst}
                        </p>
                        <div className="text-[11px] text-on-error-container font-medium pt-1 border-t border-white/10">
                          <strong>Aksi:</strong> {optionsData.scenarios.bear_case?.action}
                        </div>
                      </div>
                    </div>
                  </>
                ) : (
                  <div className="text-center py-8 text-xs text-on-surface-variant">
                    Memuat simulasi skenario...
                  </div>
                )}
              </div>
            )}

            {/* ==================== TAB 6: KALKULATOR RISIKO & UKURAN POSISI ==================== */}
            {activeTab === 'calculator' && (
              <div className="space-y-4">
                <div className="p-4 rounded-2xl neu-inset space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-on-surface uppercase tracking-wider flex items-center space-x-1.5">
                      <Calculator className="w-3.5 h-3.5 text-primary" />
                      <span>Parameter Manajemen Risiko Akun</span>
                    </span>
                    <span className="text-[11px] text-on-surface-variant font-mono">
                      Entry: ${entryRef.toLocaleString()} | SL: ${slRef.toLocaleString()}
                    </span>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div className="space-y-1.5">
                      <label className="text-[11px] text-on-surface-variant font-medium flex items-center space-x-1">
                        <DollarSign className="w-3 h-3 text-primary" />
                        <span>Total Modal Akun Trading ($)</span>
                      </label>
                      <input
                        type="number"
                        value={accountCapital}
                        onChange={(e) => setAccountCapital(Number(e.target.value) || 0)}
                        className="w-full px-3.5 py-2 rounded-2xl neu-card text-sm font-mono font-bold text-on-surface focus:outline-none focus:ring-2 focus:ring-primary/40"
                      />
                    </div>

                    <div className="space-y-1.5">
                      <label className="text-[11px] text-on-surface-variant font-medium flex items-center space-x-1">
                        <Percent className="w-3 h-3 text-primary" />
                        <span>Toleransi Risiko per Posisi (%)</span>
                      </label>
                      <div className="flex items-center space-x-2">
                        <input
                          type="number"
                          step="0.5"
                          min="0.5"
                          max="10"
                          value={riskTolerancePct}
                          onChange={(e) => setRiskTolerancePct(Number(e.target.value) || 1)}
                          className="w-24 px-3.5 py-2 rounded-2xl neu-card text-sm font-mono font-bold text-on-surface focus:outline-none focus:ring-2 focus:ring-primary/40"
                        />
                        <div className="flex items-center space-x-1.5">
                          {[1.0, 1.5, 2.0].map((r) => (
                            <button
                              key={r}
                              type="button"
                              onClick={() => setRiskTolerancePct(r)}
                              className={`px-2.5 py-1.5 rounded-xl text-xs font-mono font-bold cursor-pointer ${
                                riskTolerancePct === r
                                  ? 'clay-btn-primary text-on-primary'
                                  : 'neu-btn text-on-surface-variant hover:text-on-surface'
                              }`}
                            >
                              {r}%
                            </button>
                          ))}
                        </div>
                      </div>
                    </div>
                  </div>
                </div>

                {/* Calculation Outputs */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-center">
                  <div className="p-3.5 rounded-2xl bg-error-container border border-error/25 clay-pill">
                    <div className="text-[11px] text-on-error-container font-medium">Maksimal Risiko Dollar</div>
                    <div className="text-base font-black font-mono text-error mt-1">
                      ${riskDollar.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                    </div>
                    <div className="text-[10px] text-on-surface-variant">Bila Stop Loss tersentuh</div>
                  </div>

                  <div className="p-3.5 rounded-2xl bg-[#122026] border border-[#38bdf8]/25 clay-pill">
                    <div className="text-[11px] text-[#7dd3fc] font-medium">Ukuran Posisi Ideal</div>
                    <div className="text-base font-black font-mono text-on-surface mt-1">
                      {positionUnits.toFixed(positionUnits > 10 ? 2 : 4)} Unit
                    </div>
                    <div className="text-[10px] text-on-surface-variant">
                      Nilai: ${positionValueDollar.toLocaleString(undefined, { maximumFractionDigits: 0 })}
                    </div>
                  </div>

                  <div className="p-3.5 rounded-2xl bg-tertiary-container border border-tertiary/25 clay-pill">
                    <div className="text-[11px] text-on-tertiary-container font-medium">Proyeksi Profit TP</div>
                    <div className="text-base font-black font-mono text-tertiary mt-1">
                      +${potentialProfitDollar.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                    </div>
                    <div className="text-[10px] text-on-tertiary-container/80">
                      ROI: +{((potentialProfitDollar / (positionValueDollar || 1)) * 100).toFixed(1)}%
                    </div>
                  </div>

                  <div className="p-3.5 rounded-2xl neu-inset">
                    <div className="text-[11px] text-on-surface-variant font-medium">Rasio Risk / Reward</div>
                    <div className="text-base font-black font-mono text-on-surface mt-1">
                      1 : {effectiveRR}
                    </div>
                    <div className="text-[10px] text-tertiary font-semibold">
                      {Number(effectiveRR) >= 1.5 ? '✓ Memenuhi Standar' : '⚠ R:R Rendah'}
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* ==================== TAB 7: TANYA AI CO-PILOT ==================== */}
            {activeTab === 'chat' && (
              <div className="space-y-4">
                {/* Chat History Container */}
                <div className="min-h-[220px] max-h-[340px] overflow-y-auto space-y-3 p-3.5 rounded-2xl neu-inset text-xs custom-scrollbar">
                  {chatHistory.length === 0 ? (
                    <div className="py-8 text-center space-y-2 text-on-surface-variant">
                      <MessageSquare className="w-8 h-8 text-secondary mx-auto" />
                      <p className="font-semibold text-on-surface">Tanya AI Analyst mengenai {symbol}</p>
                      <p className="text-[11px] text-secondary max-w-sm mx-auto">
                        AI membaca seluruh indikator teknikal, pola chart, dev metrics, dan data makro secara real-time.
                      </p>
                    </div>
                  ) : (
                    chatHistory.map((msg, idx) => (
                      <div
                        key={idx}
                        className={`p-3.5 rounded-2xl ${
                          msg.role === 'user'
                            ? 'bg-primary-fixed border border-primary/25 text-on-surface ml-8 clay-pill'
                            : 'neu-card text-on-surface mr-4'
                        }`}
                      >
                        <div className="flex items-center justify-between mb-1 text-[10px] text-on-surface-variant">
                          <span className="font-bold uppercase tracking-wider">
                            {msg.role === 'user' ? 'Anda' : `AI Analyst (${msg.model || 'Quantitative'})`}
                          </span>
                        </div>
                        <div className="leading-relaxed whitespace-pre-wrap">
                          {renderSafeInlineMarkdown(msg.content)}
                        </div>
                      </div>
                    ))
                  )}

                  {chatLoading && (
                    <div className="p-3 rounded-2xl neu-card text-on-surface-variant flex items-center space-x-2">
                      <div className="w-3.5 h-3.5 border-2 border-primary border-t-transparent rounded-full animate-spin"></div>
                      <span>AI sedang menyusun analisis...</span>
                    </div>
                  )}
                </div>

                {/* Quick Prompt Chips */}
                <div className="space-y-1.5">
                  <span className="text-[10px] text-secondary font-bold uppercase tracking-wider">
                    Pertanyaan Cepat:
                  </span>
                  <div className="flex flex-wrap gap-2">
                    {[
                      'Apakah sekarang waktu yang tepat untuk entry?',
                      'Di mana level breakout terkuat?',
                      'Bagaimana konfirmasi pola chart saat ini?',
                      'Hitung rasio Risk / Reward optimal',
                      'Bagaimana dampak sentimen makro ke aset ini?',
                    ].map((chip) => (
                      <button
                        key={chip}
                        onClick={() => handleSendChat(chip)}
                        disabled={chatLoading}
                        className="px-3 py-1.5 rounded-xl text-[11px] neu-btn text-on-surface-variant hover:text-primary text-left cursor-pointer"
                      >
                        {chip}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Chat Input Bar */}
                <div className="flex items-center space-x-2">
                  <input
                    type="text"
                    value={chatPrompt}
                    onChange={(e) => setChatPrompt(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' && !e.shiftKey) {
                        e.preventDefault();
                        handleSendChat(chatPrompt);
                      }
                    }}
                    placeholder={`Tanyakan strategi spesifik untuk ${symbol}...`}
                    className="flex-1 px-4 py-2.5 rounded-2xl neu-inset text-xs text-on-surface focus:outline-none focus:ring-2 focus:ring-primary/40 placeholder:text-secondary"
                  />
                  <button
                    onClick={() => handleSendChat(chatPrompt)}
                    disabled={chatLoading || !chatPrompt.trim()}
                    className="p-2.5 rounded-2xl clay-btn-primary disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
                  >
                    <Send className="w-4 h-4" />
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
