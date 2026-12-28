import React, { useEffect, useState } from 'react';
import { useParams, useNavigate, useSearchParams, useLocation, Link } from 'react-router-dom';
import { api } from '../services/api';
import { useMarket } from '../context/MarketContext';
import TradingViewChart from '../components/charts/TradingViewChart';
import TradingViewEmbedWidget from '../components/charts/TradingViewEmbedWidget';
import PatternMatchLargeChart from '../components/charts/PatternMatchLargeChart';
import IndicatorsPanel from '../components/analysis/IndicatorsPanel';
import SignalSummaryPanel from '../components/analysis/SignalSummaryPanel';
import DerivativesPanel from '../components/analysis/DerivativesPanel';
import DevActivityChart from '../components/analysis/DevActivityChart';
import AISummaryCard from '../components/analysis/AISummaryCard';
import SimilarityPanel from '../components/analysis/SimilarityPanel';
import { formatCurrency, formatPercent } from '../utils/formatters';

const POPULAR_ASSETS = [
  { symbol: 'BTC_USDT', label: '₿ BTC_USDT (Perp)' },
  { symbol: 'ETH_USDT', label: 'Ξ ETH_USDT (Perp)' },
  { symbol: 'SOL_USDT', label: '◎ SOL_USDT (Perp)' },
  { symbol: 'PEPE_USDT', label: '🐸 PEPE_USDT (Perp)' },
  { symbol: 'SUI_USDT', label: '💧 SUI_USDT (Perp)' },
  { symbol: 'WIF_USDT', label: '🐕 WIF_USDT (Perp)' },
  { symbol: 'DOGE_USDT', label: 'Ð DOGE_USDT (Perp)' },
  { symbol: 'XRP_USDT', label: '✕ XRP_USDT (Perp)' },
];

export default function AssetDetail() {
  const { symbol: routeSymbol } = useParams();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const location = useLocation();

  const queryTimeframe = searchParams.get('timeframe') || searchParams.get('period');
  const queryPattern = searchParams.get('pattern');

  // Ambil data formasi pencocokan pola dari location.state ATAU sessionStorage (fallback jika refresh halaman)
  const [patternMatchData, setPatternMatchData] = useState(() => {
    if (location.state?.patternResult) {
      return {
        patternResult: location.state.patternResult,
        probeValues: location.state.probeValues || [],
      };
    }
    try {
      const stored = sessionStorage.getItem('active_pattern_match');
      if (stored) {
        const parsed = JSON.parse(stored);
        if (parsed?.patternResult && (!routeSymbol || parsed.patternResult.symbol === routeSymbol || parsed.symbol === routeSymbol)) {
          return {
            patternResult: parsed.patternResult,
            probeValues: parsed.probeValues || [],
          };
        }
      }
    } catch (e) {
      console.warn('Gagal membaca cache active_pattern_match:', e);
    }
    return null;
  });

  const patternResult = patternMatchData?.patternResult;
  const probeValues = patternMatchData?.probeValues || patternResult?.probe_values || [];

  const rawSymbol = routeSymbol || 'BTC_USDT';
  const symbol = React.useMemo(() => {
    if (!rawSymbol) return 'BTC_USDT';
    let clean = rawSymbol.toUpperCase().trim().replace('/', '_').replace('-', '_').replace('.P', '');
    if (clean.endsWith('_USD')) {
      return `${clean.slice(0, -4)}_USDT`;
    }
    if (clean.endsWith('USDT') && !clean.includes('_')) {
      return `${clean.slice(0, -4)}_USDT`;
    }
    if (!clean.includes('_')) {
      return `${clean}_USDT`;
    }
    return clean;
  }, [rawSymbol]);
  const { liveTicks, setActiveAsset, marketType } = useMarket();
  const isSpot = marketType === 'spot';

  // Beritahu WebSocket simbol mana yang sedang dilihat user agar dikirim tick real-time setiap <1 detik
  useEffect(() => {
    if (symbol && setActiveAsset) {
      setActiveAsset(symbol);
    }
  }, [symbol, setActiveAsset]);

  // Terapkan timeframe scalping (default 15m)
  const [period, setPeriod] = useState(queryTimeframe || patternResult?.timeframe || '15m');
  // Jika ada pola yang dicocokkan, default ke tampilan 'pattern' agar langsung menampilkan formasi hasil pencocokan!
  const [chartView, setChartView] = useState(() => (patternResult ? 'pattern' : 'quant')); // 'pattern' | 'quant' | 'official'
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Sync jika location.state berubah
  useEffect(() => {
    if (location.state?.patternResult) {
      setPatternMatchData({
        patternResult: location.state.patternResult,
        probeValues: location.state.probeValues || [],
      });
      setChartView('pattern');
    }
  }, [location.state]);

  useEffect(() => {
    const tf = searchParams.get('timeframe') || searchParams.get('period');
    if (tf && tf !== period) {
      setPeriod(tf);
    }
  }, [searchParams, period]);

  useEffect(() => {
    let isMounted = true;
    async function loadAnalysis() {
      setLoading(true);
      setError(null);
      try {
        const res = await api.getDeepAnalysis(symbol, period, false, marketType);
        if (isMounted) {
          setData(res);
        }
      } catch {
        if (isMounted) {
          setError('Gagal memuat analisis detail dari Python backend engine.');
        }
      } finally {
        if (isMounted) setLoading(false);
      }
    }

    loadAnalysis();
    return () => {
      isMounted = false;
    };
  }, [symbol, period, marketType]);

  // Sinkronisasi Real-Time di Latar Belakang (Background Polling OHLCV & Sinyal Tanpa Reload Halaman)
  useEffect(() => {
    let isMounted = true;
    let isFetching = false;
    const pollIntervalMs = ['1s', '1m', '5m'].includes(period) ? 2500 : 4000;

    const timer = setInterval(async () => {
      if (!isMounted || isFetching || document.hidden) return;
      isFetching = true;
      try {
        const fresh = await api.getDeepAnalysis(symbol, period, true, marketType);
        if (isMounted && fresh && Array.isArray(fresh.ohlcv) && fresh.ohlcv.length > 0) {
          setData((prev) => {
            if (!prev) return fresh;
            return {
              ...prev,
              ohlcv: fresh.ohlcv,
              overview: fresh.overview || prev.overview,
              data_integrity: fresh.data_integrity || prev.data_integrity,
              data_status: fresh.data_status || prev.data_status,
              regime_context: fresh.regime_context || prev.regime_context,
              layer1_technical: fresh.layer1_technical || prev.layer1_technical,
              layer_1_technical: fresh.layer_1_technical || prev.layer_1_technical,
              layer2_mexc_derivatives: fresh.layer2_mexc_derivatives || prev.layer2_mexc_derivatives,
              layer_3_macro: fresh.layer_3_macro || prev.layer_3_macro,
              execution_plan: fresh.execution_plan || prev.execution_plan,
              forecast: fresh.forecast || prev.forecast,
              layer_2_dev_onchain: {
                ...(prev.layer_2_dev_onchain || {}),
                ...(fresh.layer_2_dev_onchain || {}),
                dev_metrics: prev.layer_2_dev_onchain?.dev_metrics || fresh.layer_2_dev_onchain?.dev_metrics,
              },
            };
          });
        }
      } catch {
        // Abaikan error sesaat pada polling latar belakang agar UI tetap mulus
      } finally {
        isFetching = false;
      }
    }, pollIntervalMs);

    return () => {
      isMounted = false;
      clearInterval(timer);
    };
  }, [symbol, period, marketType]);

  const overview = data?.overview || {};
  const dataIntegrity = data?.data_integrity || data?.data_status || overview?.data_status || {};
  const dataStatus = dataIntegrity;
  const layer1 = data?.layer1_technical || data?.layer_1_technical || {};
  const derivatives = data?.layer2_mexc_derivatives || {};
  const regimeContext = data?.regime_context || layer1?.market_regime || {};
  const executionPlan = data?.execution_plan || layer1?.tp_sl || {};
  const layer2 = data?.layer_2_dev_onchain || {};
  const macro = data?.layer_3_macro || {};
  const aiSummary = data?.ai_summary || {};
  const aiOptions = data?.ai_options || {};
  const ohlcv = data?.ohlcv || [];

  const liveTick = liveTicks[symbol] || liveTicks[symbol.replace('_', '-')];
  const currentPrice = liveTick ? liveTick.price : (overview.price || 0);
  const currentChangePct = liveTick ? liveTick.change_pct : (overview.change_pct || 0);
  const isPos = (currentChangePct || 0) >= 0;
  const rawFeedStatus = dataIntegrity?.status || dataIntegrity?.data_status || liveTick?.status || liveTick?.data_status;
  const feedStatus = typeof rawFeedStatus === 'string'
    ? rawFeedStatus
    : (typeof rawFeedStatus?.status === 'string'
        ? rawFeedStatus.status
        : (typeof rawFeedStatus?.data_status === 'string' ? rawFeedStatus.data_status : 'LIVE_OK'));
  const isTradable = dataIntegrity?.is_tradable !== false;
  const dataAgeMs = dataIntegrity?.data_age_ms ?? 120;
  const dataSource = (liveTick?.data_source || dataStatus.data_source || overview.data_source || 'live').toLowerCase();
  const rawVolume = overview.volume_24h ?? overview.volume ?? 0;

  // Pattern detection info
  const activePattern = queryPattern || patternResult?.pattern_name || layer1?.pattern;
  const resolvedDirection = String(
    executionPlan?.direction || layer1?.direction || layer1?.tp_sl?.direction || 'NEUTRAL'
  ).toUpperCase();
  const isNeutral = resolvedDirection === 'NEUTRAL' || Boolean(layer1?.is_neutral || executionPlan?.is_neutral);
  const isBearish = !isNeutral && Boolean(
    resolvedDirection === 'SHORT' ||
    layer1?.is_bearish ||
    layer1?.tp_sl?.is_bearish ||
    (layer1?.type && (layer1.type.toLowerCase().includes('bear') || layer1.type.toLowerCase().includes('short')))
  );

  return (
    <div className="max-w-[1720px] mx-auto space-y-6 font-body select-none">
      {/* 1. TOP CONTEXT / TICKER BAR */}
      <div className="w-full clay-card rounded-2xl p-5 flex flex-col xl:flex-row items-start xl:items-center justify-between gap-6">
        <div className="flex flex-wrap items-center gap-6">
          {/* Asset Identity */}
          <div className="flex items-center gap-3.5">
            <div className="w-12 h-12 rounded-xl neu-inset flex items-center justify-center p-2.5 text-primary font-mono font-bold text-base">
              {symbol.split('_')[0].slice(0, 4)}
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-xl font-headline font-bold tracking-tight text-on-surface">
                  {overview.name || symbol}
                </h1>
                <span className="text-xs font-mono font-semibold px-2.5 py-0.5 rounded-md neu-inset text-on-surface-variant">
                  {symbol}
                </span>
                <span
                  className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-md text-[10px] font-mono font-bold uppercase border ${
                    feedStatus === 'LIVE_OK'
                      ? 'bg-tertiary-container text-on-tertiary-container border-tertiary/30'
                      : feedStatus === 'SPOT_FALLBACK'
                      ? 'bg-[#2a2112] text-[#e6b34b] border-[#e6b34b]/30'
                      : 'bg-error-container text-on-error-container border-error/30'
                  }`}
                  title={`MEXC Data Integrity: ${feedStatus} (${dataAgeMs}ms)`}
                >
                  <span className={`w-1.5 h-1.5 rounded-full ${feedStatus === 'LIVE_OK' ? 'bg-primary animate-pulse' : feedStatus === 'STALE_HALTED' ? 'bg-error' : 'bg-[#e6b34b]'}`} />
                  {feedStatus}
                </span>
              </div>
              <div className="flex items-center gap-2 mt-1 text-xs font-mono text-on-surface-variant">
                <span>{isSpot ? 'MEXC Spot Market (USDT)' : 'MEXC USDT-M Perpetual Futures'}</span>
                <span className="text-outline">/</span>
                <span className="text-primary font-medium flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-primary animate-pulse" />
                  {isSpot ? `0% Maker Fee • Spot Orderbook (${dataAgeMs}ms)` : `0% Maker Fee • Fair Price SL Guard (${dataAgeMs}ms)`}
                </span>
              </div>
            </div>
          </div>

          {/* Price & Metrics Group */}
          <div className="flex items-baseline gap-3 pl-2 sm:pl-4">
            <span className="text-3xl font-mono font-bold tracking-tight text-on-surface">
              {formatCurrency(currentPrice, 'crypto', symbol)}
            </span>
            <div
              className={`flex items-center gap-1 text-sm font-mono font-semibold px-2.5 py-0.5 rounded-lg border ${
                isPos ? 'text-on-tertiary-container bg-tertiary-container border-tertiary/30' : 'text-on-error-container bg-error-container border-error/30'
              }`}
            >
              <span className="material-symbols-outlined text-sm font-bold">
                {isPos ? 'arrow_drop_up' : 'arrow_drop_down'}
              </span>
              <span>{formatPercent(currentChangePct)}</span>
            </div>
          </div>

          {/* Fast Stats Strip */}
          <div className="hidden md:flex items-center gap-6 pl-4 border-l border-white/[0.08] text-xs font-mono">
            <div>
              <div className="text-[10px] uppercase text-secondary font-semibold">24h Turnover</div>
              <div className="text-on-surface font-semibold mt-0.5">
                {rawVolume > 0 ? `$${(rawVolume / 1e6).toFixed(1)}M` : '-'}
              </div>
            </div>
            <div>
              <div className="text-[10px] uppercase text-secondary font-semibold">24h High / Low</div>
              <div className="text-on-surface font-semibold mt-0.5">
                {overview.high_24h ? formatCurrency(overview.high_24h, 'crypto', symbol) : '-'} <span className="text-secondary">/</span>{' '}
                {overview.low_24h ? formatCurrency(overview.low_24h, 'crypto', symbol) : '-'}
              </div>
            </div>
            <div>
              <div className="text-[10px] uppercase text-secondary font-semibold">Funding / 8h</div>
              <div className={`font-semibold mt-0.5 ${(derivatives?.funding_rate_pct || 0) < 0 ? 'text-tertiary' : 'text-[#e6b34b]'}`}>
                {derivatives?.funding_rate_pct !== undefined
                  ? `${derivatives.funding_rate_pct >= 0 ? '+' : ''}${Number(derivatives.funding_rate_pct).toFixed(4)}%`
                  : '+0.0100%'}
              </div>
            </div>
            <div>
              <div className="text-[10px] uppercase text-secondary font-semibold">ATR (14)</div>
              <div className="text-primary font-semibold mt-0.5">
                {layer1?.atr ?? '-'}
              </div>
            </div>
          </div>
        </div>

        {/* Action buttons */}
        <div className="flex items-center gap-2.5 w-full xl:w-auto justify-end shrink-0">
          <button
            onClick={() => navigate(-1)}
            className="px-4 py-2 rounded-lg neu-btn text-xs font-semibold text-on-surface flex items-center gap-1.5 font-mono cursor-pointer whitespace-nowrap shrink-0"
            title="Kembali ke Screener Pola"
          >
            <span className="material-symbols-outlined text-[16px]">arrow_back</span>
            <span>Kembali</span>
          </button>
          <Link
            to="/crypto"
            className="px-4 py-2 rounded-lg clay-btn-primary text-xs font-bold flex items-center gap-1.5 font-mono whitespace-nowrap shrink-0"
          >
            <span className="material-symbols-outlined text-[16px]">draw</span>
            <span>Draw Pattern</span>
          </Link>
        </div>
      </div>

      {/* 1B. MEXC DATA CIRCUIT BREAKER BANNER */}
      {(!isTradable || feedStatus === 'STALE_HALTED') && (
        <div className="w-full bg-error-container border border-error/35 rounded-xl px-4 py-3 flex items-center justify-between gap-3 text-xs font-mono text-on-error-container">
          <div className="flex items-center gap-2.5">
            <span className="material-symbols-outlined text-error text-[18px]">gpp_maybe</span>
            <span>
              <strong>MEXC Circuit Breaker Aktif (STALE_HALTED):</strong>{' '}
              {dataIntegrity?.halt_reason || 'Umur data melebihi batas 60 detik atau deviasi Fair Price vs Last Price melampaui 0.25%. Rekomendasi eksekusi ditangguhkan sementara.'}
            </span>
          </div>
          <span className="px-2.5 py-0.5 rounded-md bg-black/30 text-error font-bold uppercase shrink-0">
            TRADING HALTED
          </span>
        </div>
      )}

      {/* 2. PATTERN CONFIRMATION BANNER */}
      {activePattern && (
        <div className="w-full clay-card rounded-2xl p-5 relative overflow-hidden">
          <div className="absolute -right-12 -top-12 w-48 h-48 bg-[#bafa1e]/10 rounded-full blur-3xl pointer-events-none" />
          <div className="absolute -left-12 -bottom-12 w-48 h-48 bg-[#4ade80]/10 rounded-full blur-3xl pointer-events-none" />

          <div className="flex flex-col lg:flex-row items-start lg:items-center justify-between gap-5 relative z-10">
            <div className="space-y-2 max-w-4xl">
              <div className="flex flex-wrap items-center gap-2.5">
                <div className="flex items-center gap-2 bg-primary-fixed text-primary px-3 py-1 rounded-md text-xs font-mono font-semibold border border-primary/30">
                  <span className="material-symbols-outlined text-sm animate-pulse">auto_awesome</span>
                  <span>{queryPattern || patternResult ? `Pola Terkonfirmasi: ${activePattern}` : `Pola Algoritmik: ${activePattern}`}</span>
                </div>
                {layer1?.type && (
                  <span className={`px-2.5 py-0.5 rounded-md text-[11px] font-mono font-bold border ${
                    layer1.type.toLowerCase().includes('bull')
                      ? 'bg-tertiary-container text-on-tertiary-container border-tertiary/30'
                      : 'bg-error-container text-on-error-container border-error/30'
                  }`}>
                    {layer1.type}
                  </span>
                )}
                <span className={`px-3 py-0.5 rounded-md text-[11px] font-mono font-bold flex items-center gap-1 border ${
                  isNeutral
                    ? 'bg-[#241e11] text-[#e6b34b] border-[#e6b34b]/30'
                    : isBearish
                    ? 'bg-error-container text-on-error-container border-error/30'
                    : 'bg-tertiary-container text-on-tertiary-container border-tertiary/30'
                }`}>
                  <span className="material-symbols-outlined text-[14px]">
                    {isNeutral ? 'hourglass_top' : isBearish ? 'trending_down' : 'trending_up'}
                  </span>
                  <span>
                    {isNeutral
                      ? `POSISI: WAIT (${executionPlan?.trade_validity || 'NEUTRAL'})`
                      : isBearish
                      ? 'POSISI: SHORT / SELL'
                      : 'POSISI: LONG / BUY'}
                  </span>
                </span>
                <span className="px-2.5 py-0.5 rounded-md text-[11px] font-mono font-semibold neu-inset text-primary">
                  {patternResult?.match_score
                    ? `Kemiripan Vektor: ${Math.round(patternResult.match_score * 100)}%`
                    : layer1?.confidence
                    ? `Keyakinan Algoritma: ${layer1.confidence > 1 ? Math.round(layer1.confidence) : Math.round(layer1.confidence * 100)}%`
                    : 'Deteksi SciPy Teruji'}
                </span>
                <span className="px-2.5 py-0.5 rounded-md text-[11px] font-mono font-medium neu-inset text-on-surface-variant">
                  ATR: {layer1?.atr || '0.00'}
                </span>
              </div>

              <p className="text-xs font-mono text-on-surface-variant">
                TF {period.toUpperCase()} • Target {isBearish ? 'Breakdown' : 'Breakout'} &amp; Protected SL dinamis (ATR 14)
              </p>
            </div>

            {/* Breakout / Breakdown Levels Callout */}
            <div className="flex items-center gap-4 neu-inset p-4 rounded-xl w-full lg:w-auto justify-between lg:justify-start shrink-0 font-mono">
              <div>
                <div className="text-[10px] uppercase tracking-wider text-secondary">
                  {isBearish ? 'Target Breakdown (TP)' : 'Target Breakout (TP)'}
                </div>
                <div className="text-sm font-bold text-tertiary mt-0.5 flex items-center gap-1">
                  <span className="material-symbols-outlined text-[16px]">
                    {isBearish ? 'south_east' : 'arrow_outward'}
                  </span>
                  {layer1?.tp_sl?.tp
                    ? formatCurrency(layer1.tp_sl.tp, overview.type, symbol)
                    : formatCurrency(currentPrice * (isBearish ? 0.95 : 1.05), overview.type, symbol)}
                </div>
              </div>
              <div className="h-8 w-px bg-white/[0.08]" />
              <div>
                <div className="text-[10px] uppercase tracking-wider text-secondary">Stop Loss (ATR)</div>
                <div className="text-sm font-bold text-error mt-0.5 flex items-center gap-1">
                  <span className="material-symbols-outlined text-[16px]">
                    {isBearish ? 'arrow_outward' : 'south_east'}
                  </span>
                  {layer1?.tp_sl?.sl
                    ? formatCurrency(layer1.tp_sl.sl, overview.type, symbol)
                    : formatCurrency(currentPrice * (isBearish ? 1.03 : 0.97), overview.type, symbol)}
                </div>
              </div>
              <div className="h-8 w-px bg-white/[0.08] hidden sm:block" />
              <div className="hidden sm:block">
                <div className="text-[10px] uppercase tracking-wider text-secondary">Risk / Reward</div>
                <div className="text-sm font-bold text-primary mt-0.5">
                  1 : {layer1?.tp_sl?.risk_reward ? Number(layer1.tp_sl.risk_reward).toFixed(2) : '2.00'}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 3. DUAL CHART ENGINE & ANALYSIS PANELS */}
      {loading ? (
        <div className="py-24 text-center space-y-3 clay-card rounded-2xl">
          <div className="w-8 h-8 border-2 border-primary border-t-transparent rounded-full animate-spin mx-auto" />
          <p className="text-xs font-mono text-on-surface-variant">
            Memuat analisis kuantitatif multi-layer & live candlestick...
          </p>
        </div>
      ) : error ? (
        <div className="p-6 rounded-2xl bg-error-container text-on-error-container border border-error/35 text-center text-sm font-mono">
          {error}
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left 2 Cols: Dual Chart Engine */}
          <div className="lg:col-span-2 space-y-5">
            {/* Chart Engine Switcher & Timeframe Toolbar */}
            <div className="clay-card rounded-2xl p-3 flex flex-col lg:flex-row lg:items-center justify-between gap-3 font-mono">
              <div className="flex items-center gap-1.5 text-xs flex-wrap">
                <span className="text-on-surface-variant font-semibold uppercase text-[11px] mr-1 hidden sm:inline">
                  Engine:
                </span>
                {patternResult && (
                  <button
                    onClick={() => setChartView('pattern')}
                    className={`px-3 py-1.5 rounded-lg font-semibold transition-all flex items-center gap-1.5 cursor-pointer ${
                      chartView === 'pattern'
                        ? 'clay-btn-primary text-[#090c08] font-bold'
                        : 'neu-btn text-on-surface-variant hover:text-on-surface'
                    }`}
                    title="Tampilkan grafik formasi lilin candlestick dan kurva pola hasil pencocokan"
                  >
                    <span className={`material-symbols-outlined text-[16px] ${chartView === 'pattern' ? 'text-[#090c08]' : 'text-primary'}`}>auto_awesome</span>
                    <span>🎯 Formasi Pola Match ({patternResult.candle_count || patternResult.candles?.length || 60} Bar)</span>
                    <span className="w-1.5 h-1.5 rounded-full bg-tertiary animate-pulse" />
                  </button>
                )}
                <button
                  onClick={() => setChartView('quant')}
                  className={`px-3 py-1.5 rounded-lg font-semibold transition-all flex items-center gap-1.5 cursor-pointer ${
                    chartView === 'quant'
                      ? 'clay-btn-primary text-[#090c08]'
                      : 'neu-btn text-on-surface-variant hover:text-on-surface'
                  }`}
                >
                  <span className="material-symbols-outlined text-[15px]">candlestick_chart</span>
                  <span>ATRED Quant ({period.toUpperCase()})</span>
                </button>
                <button
                  onClick={() => setChartView('official')}
                  className={`px-3 py-1.5 rounded-lg font-semibold transition-all flex items-center gap-1.5 cursor-pointer ${
                    chartView === 'official'
                      ? 'clay-btn-primary text-[#090c08]'
                      : 'neu-btn text-on-surface-variant hover:text-on-surface'
                  }`}
                >
                  <span className="material-symbols-outlined text-[15px]">show_chart</span>
                  <span>TradingView</span>
                </button>
              </div>

              {/* Timeframe Selector */}
              <div className="flex items-center gap-2">
                <span className="text-[11px] text-on-surface-variant uppercase font-semibold hidden md:inline">
                  Timeframe:
                </span>
                <div className="flex items-center neu-inset p-1 rounded-xl overflow-x-auto">
                  {['1s', '1m', '5m', '15m', '30m', '1h', '4h', '1d'].map((tf) => {
                    const isActive = period === tf;
                    const isSecond = tf === '1s';
                    return (
                      <button
                        key={tf}
                        onClick={() => {
                          setPeriod(tf);
                          if (chartView === 'pattern' && patternResult?.timeframe && tf !== patternResult.timeframe) {
                            setChartView('quant');
                          }
                        }}
                        className={`px-2.5 py-1 rounded-lg text-xs font-mono transition-all flex items-center gap-1 cursor-pointer ${
                          isActive
                            ? 'clay-btn-primary text-[#090c08] font-bold'
                            : isSecond
                            ? 'text-[#e6b34b] hover:text-on-surface'
                            : 'text-on-surface-variant hover:text-on-surface'
                        }`}
                        title={isSecond ? 'Ultra High-Frequency 1 Detik Scalp' : `Scalping Timeframe ${tf.toUpperCase()}`}
                      >
                        {isSecond && <span>⚡</span>}
                        <span>{tf.toUpperCase()}</span>
                        {isActive && <span className="w-1.5 h-1.5 rounded-full bg-[#090c08] animate-pulse" />}
                      </button>
                    );
                  })}
                </div>
                <span className="text-[11px] text-primary font-semibold hidden xl:flex items-center gap-1 ml-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-primary animate-pulse" />
                  Synced
                </span>
              </div>
            </div>

            {/* Candlestick Chart Window */}
            <div className="clay-card rounded-2xl p-4">
              {chartView === 'pattern' && patternResult ? (
                <div className="space-y-3">
                  {/* Pattern Header Info Banner */}
                  <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 rounded-xl neu-inset text-xs font-mono">
                    <div className="flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-primary animate-ping" />
                      <span className="text-on-surface font-semibold">
                        Grafik Formasi Pola Terverifikasi: <span className="text-primary">{patternResult.pattern_name || activePattern || 'Pola Geometris'}</span>
                      </span>
                      <span className="px-2 py-0.5 rounded-md bg-surface-container-high text-[11px] text-on-surface-variant border border-white/10">
                        {patternResult.candle_count || patternResult.candles?.length || 60} Bar Candlestick
                      </span>
                    </div>
                    <div className="flex items-center gap-3 text-[11px]">
                      <span>Kemiripan: <strong className="text-tertiary">{Math.round((patternResult.match_score || 0.75) * 100)}%</strong></span>
                      <span>Timeframe: <strong className="text-primary">{(patternResult.timeframe || period).toUpperCase()}</strong></span>
                      <button
                        onClick={() => setChartView('quant')}
                        className="text-primary hover:underline flex items-center gap-0.5 font-semibold cursor-pointer"
                      >
                        <span>Lihat Konteks Historis Utuh</span>
                        <span className="material-symbols-outlined text-[14px]">arrow_forward</span>
                      </button>
                    </div>
                  </div>

                  <PatternMatchLargeChart
                    patternResult={patternResult}
                    probeValues={probeValues}
                    height={540}
                    showControls={true}
                  />
                </div>
              ) : chartView === 'quant' ? (
                <TradingViewChart
                  symbol={symbol}
                  period={period}
                  data={ohlcv}
                  ohlcvData={ohlcv}
                  trendlines={layer1?.trendlines}
                  tpSl={layer1?.tp_sl}
                  fibonacci={layer1?.fibonacci}
                  targets={layer1?.targets}
                  priceZones={layer1?.price_zones}
                  levels={layer1?.levels}
                  forecast={layer1?.forecast}
                  liveTick={liveTick}
                  height={540}
                  chartHeight={540}
                />
              ) : (
                <TradingViewEmbedWidget
                  symbol={symbol}
                  period={period}
                  height={540}
                  theme="dark"
                  interval={period === '15m' ? '15' : period === '1h' ? '60' : 'D'}
                />
              )}
            </div>

            <SignalSummaryPanel
              technicalData={layer1}
              currentPrice={currentPrice}
              timeframe={period}
            />

            <IndicatorsPanel technicalData={layer1} />

            <SimilarityPanel
              symbol={symbol}
              period={period}
              similarityData={data?.similarity}
            />
          </div>

          {/* Right Col */}
          <div className="space-y-5">
            <AISummaryCard
              symbol={symbol}
              aiSummary={aiSummary}
              aiOptions={aiOptions}
              macroData={macro}
              currentPrice={currentPrice}
              executionPlan={executionPlan}
            />

            <DerivativesPanel
              derivatives={derivatives}
              executionPlan={executionPlan}
              regimeContext={regimeContext}
              symbol={symbol}
            />

            <DevActivityChart
              devData={layer2?.dev_metrics}
              onChainData={layer2?.on_chain}
            />

            {/* Popular Asset Fast Switcher */}
            <div className="clay-card rounded-2xl p-5 space-y-3">
              <span className="text-xs font-mono font-semibold uppercase text-on-surface-variant block">
                Pindah Cepat Simbol Kuantitatif
              </span>
              <div className="grid grid-cols-2 gap-2.5 font-mono text-xs">
                {POPULAR_ASSETS.map((ast) => (
                  <button
                    key={ast.symbol}
                    onClick={() => navigate(`/analysis/${encodeURIComponent(ast.symbol)}?timeframe=${period}`)}
                    className={`px-3 py-2.5 rounded-xl text-left transition-all cursor-pointer ${
                      ast.symbol === symbol
                        ? 'clay-btn-primary text-[#090c08] font-bold'
                        : 'neu-btn text-on-surface-variant hover:text-on-surface'
                    }`}
                  >
                    {ast.label}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
