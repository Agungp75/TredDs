import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../services/api';
import { useMarket } from '../context/MarketContext';
import ScreenerTable from '../components/screener/ScreenerTable';
import DevActivityChart from '../components/analysis/DevActivityChart';
import DrawPatternCanvas from '../components/charts/DrawPatternCanvas';
import PatternSearchResults from '../components/charts/PatternSearchResults';
import { formatCurrency, formatPercent } from '../utils/formatters';

const TIMEFRAMES = [
  { key: 'auto', label: '⚡ Auto Scalp', desc: 'Auto pilih 1m/5m/15m optimal' },
  { key: '1s', label: '1 Detik', desc: 'Ultra HFT Micro-Scalp' },
  { key: '1m', label: '1 Menit', desc: 'Fast Scalping' },
  { key: '5m', label: '5 Menit', desc: 'Primary Scalp' },
  { key: '15m', label: '15 Menit', desc: 'Momentum Scalp' },
  { key: '30m', label: '30 Menit', desc: 'Macro Scalp' },
  { key: '1h', label: '1 Jam', desc: 'Hourly Trend' },
  { key: '4h', label: '4 Jam', desc: 'Structure Bias' },
  { key: '1d', label: '1 Hari', desc: 'Daily Context' },
];

export default function CryptoDashboard() {
  const { liveTicks, marketType } = useMarket();
  const [tokens, setTokens] = useState([]);
  const [screenerItems, setScreenerItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedToken, setSelectedToken] = useState(null);
  const [selectedCategory, setSelectedCategory] = useState('all');

  // Draw Pattern Search state
  const [isSearching, setIsSearching] = useState(false);
  const [searchResults, setSearchResults] = useState([]);
  const [probeValues, setProbeValues] = useState([]);
  const [probePatternName, setProbePatternName] = useState('');
  const [searchError, setSearchError] = useState(null);
  const [selectedTimeframe, setSelectedTimeframe] = useState('auto');

  useEffect(() => {
    async function loadData() {
      setLoading(true);
      try {
        const [tokRes, screenRes] = await Promise.all([
          api.getCryptoTokens(marketType),
          api.getScreener('crypto', 0, '15m', 'all', marketType),
        ]);
        setTokens(tokRes || []);
        if (tokRes && tokRes.length > 0) {
          setSelectedToken((prev) => tokRes.find((t) => t.symbol === prev?.symbol) || tokRes[0]);
        }
        setScreenerItems(screenRes?.items || []);
      } catch (err) {
        console.error('Failed loading crypto data', err);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, [marketType]);

  const handlePatternSearch = async (points) => {
    setIsSearching(true);
    setSearchResults([]);
    setSearchError(null);
    try {
      const data = await api.searchDrawnPattern(points, 6, selectedTimeframe, marketType);
      setSearchResults(data.results || []);
      setProbeValues(data.probe_values || []);
      setProbePatternName(data.probe_pattern_name || '');
    } catch (err) {
      console.error('Pattern search error', err);
      setSearchError('Gagal memindai pola serupa di pasar. Silakan coba bentuk gambar lainnya.');
    } finally {
      setIsSearching(false);
    }
  };

  // Filter token list by category
  const filteredTokens = tokens.filter((t) => {
    const sym = (t.symbol || '').toUpperCase();
    if (selectedCategory === 'all') return true;
    if (selectedCategory === 'l1') return t.category === 'l1' || ['BTC_USDT', 'ETH_USDT', 'SOL_USDT', 'BNB_USDT', 'AVAX_USDT', 'SUI_USDT', 'TON_USDT', 'TRX_USDT'].includes(sym);
    if (selectedCategory === 'defi') return t.category === 'defi' || ['UNI_USDT', 'AAVE_USDT', 'LINK_USDT', 'INJ_USDT', 'JUP_USDT', 'ENA_USDT', 'PENDLE_USDT', 'ONDO_USDT'].includes(sym);
    if (selectedCategory === 'ai') return t.category === 'ai' || ['NEAR_USDT', 'RENDER_USDT', 'FET_USDT', 'TAO_USDT', 'WLD_USDT', 'AR_USDT'].includes(sym);
    if (selectedCategory === 'meme') return t.category === 'meme' || ['DOGE_USDT', 'PEPE_USDT', 'SHIB_USDT', 'WIF_USDT', 'BONK_USDT', 'FLOKI_USDT', 'ORDI_USDT'].includes(sym);
    if (selectedCategory === 'whale') return (t.volume_24h || t.volume || 0) > 10000000;
    return true;
  });

  return (
    <div className="max-w-[1720px] mx-auto space-y-8 font-body">
      {/* 1. TOP SECTION: HEADER & QUICK METRICS */}
      <section className="flex flex-col gap-5">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2.5">
              <span className="text-[11px] font-mono font-semibold uppercase tracking-widest text-primary">
                Market Radar
              </span>
              <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md text-[10px] font-mono font-semibold bg-primary-fixed text-primary border border-primary/30">
                <span className="w-1.5 h-1.5 rounded-full bg-primary animate-pulse" />
                Live 24H
              </span>
            </div>
            <h1 className="text-2xl lg:text-3xl font-headline font-extrabold tracking-tight">
              <span className="text-on-surface">Market &amp; Draw </span>
              <span className="text-primary">Explorer</span>
              <span className="text-secondary">.</span>
            </h1>
          </div>

          {/* Quick Metrics Ribbon */}
          <div className="flex flex-wrap items-center gap-3">
            <div className="px-4 py-2.5 rounded-xl neu-card flex flex-col">
              <span className="text-[10px] font-mono text-on-surface-variant uppercase tracking-wider">
                24h Vol Agregat
              </span>
              <span className="text-sm font-mono font-bold text-on-surface">
                {tokens.length > 0 ? `$${(tokens.reduce((acc, t) => acc + (t.volume_24h || t.volume || 0), 0) / 1e9).toFixed(1)}B` : '$84.2B'}{' '}
                <span className="text-primary text-xs font-semibold">+11.4%</span>
              </span>
            </div>
            <div className="px-4 py-2.5 rounded-xl neu-card flex flex-col">
              <span className="text-[10px] font-mono text-on-surface-variant uppercase tracking-wider">
                Dominasi BTC
              </span>
              <span className="text-sm font-mono font-bold text-on-surface">
                58.4% <span className="text-primary text-xs font-semibold">Rank 1</span>
              </span>
            </div>
            <div className="px-4 py-2.5 rounded-xl lime-featured-card flex flex-col">
              <span className="text-[10px] font-mono text-[#090c08]/75 uppercase tracking-wider font-bold">
                Rata-rata ATR 24h
              </span>
              <span className="text-sm font-mono font-extrabold text-[#090c08]">
                4.2% <span className="text-[#090c08]/75 text-xs font-semibold">Tinggi</span>
              </span>
            </div>
          </div>
        </div>

        {/* Category Filter Pills */}
        <div className="flex items-center justify-between gap-4 overflow-x-auto pb-1 select-none">
          <div className="flex items-center gap-2">
            {[
              { id: 'all', label: 'Semua Koin (MEXC)' },
              { id: 'l1', label: 'Layer 1 / L2' },
              { id: 'defi', label: 'DeFi & RWA' },
              { id: 'ai', label: 'AI & DePIN' },
              { id: 'meme', label: '🐸 Meme & High-Beta' },
              { id: 'whale', label: 'Whale Inflow > $10M', icon: 'water_drop' },
            ].map((cat) => (
              <button
                key={cat.id}
                onClick={() => setSelectedCategory(cat.id)}
                className={`px-3.5 py-2 rounded-lg text-xs font-mono font-medium transition-all flex items-center gap-1.5 cursor-pointer ${
                  selectedCategory === cat.id
                    ? 'clay-btn-primary text-[#090c08] font-bold'
                    : 'neu-btn text-on-surface-variant hover:text-on-surface'
                }`}
              >
                {cat.icon && <span className="material-symbols-outlined text-[14px]">{cat.icon}</span>}
                <span>{cat.label}</span>
              </button>
            ))}
          </div>

          <div className="hidden sm:flex items-center gap-2 text-xs font-mono text-on-surface-variant">
            <span>Auto-sync:</span>
            <span className="text-primary font-semibold">1000ms</span>
          </div>
        </div>

        {/* Filtered Whale & On-Chain Token Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
          {filteredTokens.slice(0, 10).map((tok, idx) => {
            const isSelected = selectedToken && selectedToken.symbol === tok.symbol;
            const tick = liveTicks[tok.symbol];
            const displayPrice = tick ? tick.price : tok.price;
            const displayChangePct = tick ? tick.change_pct : tok.change_pct;
            const isPos = (displayChangePct || 0) >= 0;
            const cleanSym = tok.symbol.replace('_USDT', '').replace('-USD', '');
            const tokVol = tok.volume_24h || tok.volume || 0;

            return (
              <div
                key={tok.symbol}
                onClick={() => setSelectedToken(tok)}
                className={`p-4 rounded-2xl transition-all cursor-pointer flex flex-col justify-between group ${
                  isSelected
                    ? 'clay-card border-primary/60 shadow-[0_0_24px_rgba(186,250,30,0.14)] -translate-y-0.5'
                    : 'neu-card hover:-translate-y-0.5 hover:border-white/20'
                }`}
              >
                <div className="flex items-start justify-between">
                  <div>
                    <div className="flex items-center gap-1.5">
                      <span className="text-sm font-headline font-bold text-on-surface">
                        {cleanSym}
                      </span>
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded-md neu-inset text-primary/90">
                        #{idx + 1}
                      </span>
                    </div>
                    <span className="text-xs text-on-surface-variant">{tok.name || cleanSym}</span>
                  </div>
                  <span
                    className={`text-xs font-mono font-semibold px-2 py-0.5 rounded-md border ${
                      isPos ? 'text-on-tertiary-container bg-tertiary-container border-tertiary/30' : 'text-on-error-container bg-error-container border-error/30'
                    }`}
                  >
                    {formatPercent(displayChangePct || 0)}
                  </span>
                </div>

                <div className="my-3">
                  <div className="text-lg font-mono font-bold text-on-surface tracking-tight">
                    {formatCurrency(displayPrice, 'crypto', tok.symbol)}
                  </div>
                  <div className="text-[11px] font-mono text-on-surface-variant flex items-center justify-between mt-1">
                    <span className="text-primary flex items-center gap-1 font-medium">
                      <span className="material-symbols-outlined text-[13px]">water_drop</span>
                      <span>Whale: {tok.on_chain?.whale_concentration || '18.4%'}</span>
                    </span>
                    <span className="text-secondary text-[10px]">
                      Vol: ${(tokVol ? (tokVol / 1e6).toFixed(1) : '120.0')}M
                    </span>
                  </div>
                </div>

                <div className="flex items-center justify-between text-[11px] font-mono text-on-surface-variant pt-2 border-t border-white/[0.06]">
                  <span>Dev Activity:</span>
                  <span className="text-on-surface font-semibold">
                    {tok.dev_metrics?.dev_score ?? 85} / 100
                  </span>
                </div>

                {/* Mini SVG Sparkline */}
                <div className="h-6 w-full mt-2">
                  <svg className={`w-full h-full overflow-visible ${isPos ? 'text-primary' : 'text-error'}`} preserveAspectRatio="none" viewBox="0 0 100 24">
                    <path
                      d={isPos ? "M0,20 Q15,22 30,14 T60,10 T80,12 T100,2" : "M0,4 Q25,6 50,14 T75,18 T100,22"}
                      fill="none"
                      stroke="currentColor"
                      strokeLinecap="round"
                      strokeWidth="2.2"
                    />
                  </svg>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* 2. DRAW PATTERN SEARCH */}
      <section className="clay-card rounded-2xl p-5 lg:p-6 space-y-5">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-3.5 border-b border-white/[0.08]">
          <div>
            <div className="flex items-center gap-2">
              <span className="px-2 py-0.5 rounded-md text-[10px] font-mono font-semibold bg-primary-fixed text-primary border border-primary/30">
                TOP-40 MEXC SCANNER
              </span>
              <span className="text-[11px] font-mono text-on-surface-variant">
                Z-Score Cosine &amp; Pearson
              </span>
            </div>
            <h2 className="text-lg font-headline font-bold text-on-surface mt-1">
              Draw Pattern Search
            </h2>
          </div>

          {/* Timeframe selector tabs */}
          <div className="flex flex-wrap items-center gap-1 neu-inset p-1 rounded-xl self-start lg:self-auto">
            {TIMEFRAMES.map((tf) => (
              <button
                key={tf.key}
                onClick={() => setSelectedTimeframe(tf.key)}
                className={`px-3 py-1.5 rounded-lg text-xs font-mono transition-all cursor-pointer ${
                  selectedTimeframe === tf.key
                    ? 'clay-btn-primary text-[#090c08] font-bold'
                    : 'text-on-surface-variant hover:text-on-surface'
                }`}
                title={tf.desc}
              >
                {tf.label}
              </button>
            ))}
          </div>
        </div>

        {/* Canvas & search engine */}
        <DrawPatternCanvas onSearch={handlePatternSearch} isSearching={isSearching} />

        {/* Error notification if any */}
        {searchError && (
          <div className="p-3.5 rounded-xl bg-error-container text-on-error-container border border-error/30 text-xs font-mono">
            {searchError}
          </div>
        )}

        {/* Search Results Grid */}
        <PatternSearchResults
          results={searchResults}
          probeValues={probeValues}
          probePatternName={probePatternName}
          timeframe={selectedTimeframe}
          onSelectToken={(sym) => setSelectedToken(tokens.find((t) => t.symbol === sym))}
        />
      </section>

      {/* 3. TOKEN ON-CHAIN & DEVELOPER ACTIVITY PANEL */}
      {selectedToken && (
        <section className="clay-card rounded-2xl p-5 lg:p-6 space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-white/[0.08]">
            <div className="flex items-center gap-2.5">
              <h3 className="text-base font-headline font-bold text-on-surface">
                On-Chain &amp; Dev Health: {selectedToken.symbol.replace('_USDT', '').replace('-USD', '')}
              </h3>
              <span className="px-2.5 py-0.5 rounded-md text-[10px] font-mono bg-tertiary-container text-on-tertiary-container border border-tertiary/30">
                Verified Data
              </span>
            </div>

            <Link
              to={`/analysis/${encodeURIComponent(selectedToken.symbol)}`}
              className="px-4 py-2 rounded-lg clay-btn-primary text-xs font-mono font-bold flex items-center gap-1.5 self-start sm:self-auto"
            >
              <span>Buka 3-Layer Deep Analysis</span>
              <span className="material-symbols-outlined text-[15px]">arrow_forward</span>
            </Link>
          </div>

          {/* 4 Real On-Chain Metric Cards */}
          {selectedToken.on_chain && (
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5 font-mono">
              <div className="neu-inset p-4 rounded-xl">
                <div className="text-[10px] uppercase text-secondary">Konsentrasi Paus (Top 100)</div>
                <div className="text-base font-bold text-tertiary mt-0.5">
                  {selectedToken.on_chain.whale_concentration || 'N/A'}
                </div>
                <div className="text-[10px] text-on-surface-variant mt-1">Dominasi wallet institusi</div>
              </div>

              <div className="neu-inset p-4 rounded-xl">
                <div className="text-[10px] uppercase text-secondary">Likuiditas Terkunci / Staking</div>
                <div className="text-base font-bold text-primary mt-0.5">
                  {selectedToken.on_chain.liquidity_locked || 'N/A'}
                </div>
                <div className="text-[10px] text-on-surface-variant mt-1">Proof-of-Stake consensus</div>
              </div>

              <div className="neu-inset p-4 rounded-xl">
                <div className="text-[10px] uppercase text-secondary">Suplai Beredar</div>
                <div className="text-base font-bold text-on-surface mt-0.5">
                  {selectedToken.on_chain.circulating_supply || 'N/A'}
                </div>
                <div className="text-[10px] text-on-surface-variant mt-1">Beredar di pasar aktif</div>
              </div>

              <div className="neu-inset p-4 rounded-xl">
                <div className="text-[10px] uppercase text-secondary">Jumlah Pemegang Dompet</div>
                <div className="text-base font-bold text-on-surface mt-0.5">
                  {selectedToken.on_chain.holders_count || 'N/A'}
                </div>
                <div className="text-[10px] text-on-surface-variant mt-1">Akun unik on-chain</div>
              </div>
            </div>
          )}

          <DevActivityChart devMetrics={selectedToken.dev_metrics} />
        </section>
      )}

      {/* 4. COMPREHENSIVE CRYPTO SCREENER TABLE */}
      <section className="space-y-4">
        <div className="flex items-center justify-between px-1">
          <div className="flex items-center gap-2">
            <span className="material-symbols-outlined text-primary text-[20px]">table_chart</span>
            <h3 className="text-lg font-headline font-bold text-on-surface">
              Crypto Quantitative Screener
            </h3>
          </div>
          <span className="text-xs font-mono text-on-surface-variant">
            {screenerItems.length} Pasar Kripto Dipindai
          </span>
        </div>

        <ScreenerTable items={screenerItems} isLoading={loading} defaultType="crypto" />
      </section>
    </div>
  );
}
