import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Search, Home } from 'lucide-react';
import { useMarket } from '../../context/MarketContext';
import { useAI } from '../../context/AIContext';
import { formatCurrency, formatPercent } from '../../utils/formatters';
import AtredLogo from './AtredLogo';

export default function Navbar() {
  const location = useLocation();
  const navigate = useNavigate();
  const { wsConnected, liveTicks, alerts, marketType, setMarketType } = useMarket();
  const { openSettings, isConfigured, aiConfig } = useAI();
  const [notifOpen, setNotifOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');

  const isSpot = marketType === 'spot';
  const isHomeActive = location.pathname === '/';

  const marketModes = [
    { id: 'spot', label: 'Spot' },
    { id: 'future', label: 'Future' },
  ];

  const handleSelectMarket = (modeId) => {
    setMarketType(modeId);
    if (isHomeActive) {
      navigate('/screener');
    }
  };

  const navLinks = [
    { path: '/screener', label: 'Opportunity Screener' },
    { path: '/crypto', label: 'Market & Draw Explorer' },
    { path: '/analysis/BTC_USDT', label: 'Quant Terminal', matchPrefix: '/analysis' },
    { path: '/spot-scanner', label: 'Spot Drawdown 50–90%' },
    { path: '/chart-image-search', label: 'Visual Chart Search' },
  ];

  const ribbonTickers = [
    { sym: 'BTC_USDT', label: isSpot ? 'BTC/USDT' : 'BTC/USDT.P', type: 'crypto' },
    { sym: 'ETH_USDT', label: isSpot ? 'ETH/USDT' : 'ETH/USDT.P', type: 'crypto' },
    { sym: 'SOL_USDT', label: isSpot ? 'SOL/USDT' : 'SOL/USDT.P', type: 'crypto' },
    { sym: 'BNB_USDT', label: isSpot ? 'BNB/USDT' : 'BNB/USDT.P', type: 'crypto' },
    { sym: 'XRP_USDT', label: isSpot ? 'XRP/USDT' : 'XRP/USDT.P', type: 'crypto' },
    { sym: 'DOGE_USDT', label: isSpot ? 'DOGE/USDT' : 'DOGE/USDT.P', type: 'crypto' },
    { sym: 'SUI_USDT', label: isSpot ? 'SUI/USDT' : 'SUI/USDT.P', type: 'crypto' },
    { sym: 'PEPE_USDT', label: isSpot ? 'PEPE/USDT' : 'PEPE/USDT.P', type: 'crypto' },
  ];

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    if (searchQuery.trim()) {
      let q = searchQuery.trim().toUpperCase().replace('/', '_').replace('-', '_').replace('.P', '');
      if (q.endsWith('USDT') && !q.endsWith('_USDT')) {
        q = `${q.slice(0, -4)}_USDT`;
      } else if (!q.includes('_')) {
        q = `${q}_USDT`;
      }
      navigate(`/analysis/${encodeURIComponent(q)}`);
      setSearchQuery('');
    }
  };

  return (
    <header className="fixed top-0 w-full z-50 bg-[#0b0e0d]/90 backdrop-blur-xl border-b border-white/[0.08] font-body shadow-[0_10px_30px_rgba(0,0,0,0.65)]">
      {/* 1. Live Continuous MEXC USDT-M Marquee Ticker Tape */}
      <div className="w-full h-8 bg-[#070908] border-b border-white/[0.06] overflow-hidden flex items-center select-none">
        <div className="animate-marquee flex items-center gap-8 text-[11px] font-mono tracking-tight text-on-surface-variant">
          {[1, 2].map((loopIdx) => (
            <div key={loopIdx} className="flex items-center gap-8">
              {ribbonTickers.map((t) => {
                const tick = liveTicks[t.sym];
                const price = tick ? formatCurrency(tick.price, t.type, t.sym) : '...';
                const change = tick ? tick.change_pct : 0.0;
                const funding = tick && tick.fundingRate !== undefined ? `${(tick.fundingRate * 100).toFixed(3)}%` : null;
                const isPos = change >= 0;
                return (
                  <Link
                    key={`marq-${loopIdx}-${t.sym}`}
                    to={`/analysis/${encodeURIComponent(t.sym)}`}
                    className="flex items-center gap-1.5 hover:text-primary transition-colors"
                  >
                    <span className="text-on-surface font-semibold">{t.label}</span>
                    <span>{price}</span>
                    <span className={`font-semibold ${isPos ? 'text-tertiary' : 'text-error'}`}>
                      {formatPercent(change)}
                    </span>
                    {!isSpot && funding && (
                      <span className="text-[10px] text-primary/80">F:{funding}</span>
                    )}
                    <span className="text-outline mx-1">•</span>
                  </Link>
                );
              })}
            </div>
          ))}
        </div>
      </div>

      {/* 2. Main Navigation Bar (Left Logo | Center 3 Buttons: Home, Spot, Future | Right Controls) */}
      <div className="h-15 max-w-[1720px] mx-auto px-4 sm:px-6 xl:px-10 flex items-center justify-between lg:grid lg:grid-cols-[1fr_auto_1fr] gap-4 border-b border-white/[0.06]">
        {/* Left: Brand Logo */}
        <div className="flex items-center gap-3">
          <Link to="/" className="flex items-center gap-2.5 group shrink-0">
            <AtredLogo size={32} className="h-8 w-auto object-contain transition-transform group-hover:scale-105" />
            <div className="flex items-center gap-2">
              <span className="text-lg font-headline font-extrabold tracking-tight text-on-surface">
                ATRED<span className="text-primary">.</span>
              </span>
              <span className="hidden xl:inline-flex px-2 py-0.5 text-[10px] font-mono font-semibold tracking-wider uppercase rounded-md bg-primary-fixed text-primary border border-primary/25">
                MEXC QUANT v3.0
              </span>
            </div>
          </Link>
        </div>

        {/* Center Top: 3 Tombol (Home | Spot | Future) */}
        <div
          className="flex items-center justify-center gap-1 p-1 rounded-xl neu-inset shrink-0"
          role="group"
          aria-label="Navigasi Utama Home, Spot, dan Future"
        >
          {/* Tombol 1: Home */}
          <button
            type="button"
            onClick={() => navigate('/')}
            className={`px-3.5 sm:px-4 py-1.5 rounded-lg text-xs sm:text-sm font-semibold transition-all duration-200 flex items-center gap-1.5 cursor-pointer ${
              isHomeActive
                ? 'clay-btn-primary text-[#090c08] font-bold'
                : 'text-on-surface-variant hover:text-on-surface border border-transparent'
            }`}
          >
            <Home className="w-3.5 h-3.5" />
            <span>Home</span>
          </button>

          <span className="w-px h-4 bg-white/10 mx-0.5" aria-hidden="true" />

          {/* Tombol 2 & 3: Spot & Future */}
          {marketModes.map((mode) => {
            const isModeSelected = marketType === mode.id;
            const isModeHighlighted = !isHomeActive && isModeSelected;
            return (
              <button
                key={mode.id}
                type="button"
                onClick={() => handleSelectMarket(mode.id)}
                className={`px-3.5 sm:px-4 py-1.5 rounded-lg text-xs sm:text-sm font-semibold transition-all duration-200 flex items-center gap-1.5 cursor-pointer ${
                  isModeHighlighted
                    ? 'clay-btn-primary text-[#090c08] font-bold'
                    : isModeSelected
                    ? 'bg-[#19201c] text-primary border border-primary/25'
                    : 'text-on-surface-variant hover:text-on-surface border border-transparent'
                }`}
              >
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    isModeHighlighted
                      ? 'bg-[#090c08] animate-pulse'
                      : isModeSelected
                      ? 'bg-primary'
                      : 'bg-secondary/60'
                  }`}
                />
                <span>{mode.label}</span>
              </button>
            );
          })}
        </div>

        {/* Right: Status Telemetry & Controls */}
        <div className="flex items-center justify-end gap-2.5">
          {/* MEXC WebSocket Edge & 0% Maker Fee Badge */}
          <div className="hidden 2xl:flex items-center gap-2 px-2.5 py-1.5 rounded-lg neu-inset text-[11px] font-mono shrink-0">
            <span
              className={`h-2 w-2 rounded-full ${
                wsConnected ? 'bg-primary animate-pulse' : 'bg-[#e6b34b]'
              }`}
            ></span>
            <span className="text-primary font-semibold uppercase tracking-wider">
              {wsConnected
                ? isSpot
                  ? 'MEXC SPOT • 0% MAKER'
                  : 'MEXC FUTURES • 0% MAKER'
                : 'SYNCING MEXC'}
            </span>
          </div>

          {/* Quick Search */}
          <form onSubmit={handleSearchSubmit} className="relative hidden md:flex items-center">
            <Search className="w-3.5 h-3.5 text-on-surface-variant absolute left-3 pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="⌘K Cari koin..."
              className="w-40 xl:w-52 pl-8 pr-3 py-1.5 text-xs font-mono rounded-lg neu-inset text-on-surface focus:outline-none focus:border-primary/60 placeholder:text-secondary transition-all"
            />
          </form>

          {/* AI Engine Configuration Button */}
          <button
            type="button"
            onClick={openSettings}
            className={`px-2.5 py-1.5 rounded-lg text-xs font-mono font-semibold flex items-center gap-1.5 cursor-pointer shrink-0 ${
              isConfigured
                ? 'bg-primary-fixed text-primary border border-primary/35 hover:bg-primary/20 transition-all'
                : 'neu-btn text-on-surface-variant hover:text-on-surface'
            }`}
            title="Konfigurasi AI Provider & API Key (Gemini, OpenAI, DeepSeek, Groq)"
          >
            <span className="material-symbols-outlined text-[16px] text-primary">auto_awesome</span>
            <span className="hidden xl:inline">
              {isConfigured ? aiConfig.provider.toUpperCase() : 'AI Setup'}
            </span>
          </button>

          {/* Quick Notifications Dropdown */}
          <div className="relative shrink-0">
            <button
              type="button"
              onClick={() => setNotifOpen((prev) => !prev)}
              aria-label="Notifications"
              className="relative p-2 rounded-lg neu-btn text-on-surface-variant hover:text-on-surface cursor-pointer"
            >
              <span className="material-symbols-outlined text-[18px]">notifications</span>
              {alerts.length > 0 && (
                <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-primary animate-pulse"></span>
              )}
            </button>

            {notifOpen && (
              <div className="absolute right-0 mt-3 w-80 rounded-2xl clay-card p-3.5 z-50 font-mono text-xs space-y-2.5">
                <div className="flex items-center justify-between border-b border-white/[0.08] pb-2">
                  <span className="font-bold text-on-surface">MEXC Volatility & Squeeze Alerts</span>
                  <button
                    type="button"
                    onClick={() => setNotifOpen(false)}
                    className="text-on-surface-variant hover:text-primary text-[11px] cursor-pointer"
                  >
                    Tutup
                  </button>
                </div>
                {alerts.length === 0 ? (
                  <div className="py-4 text-center text-on-surface-variant text-[11px]">
                    Belum ada lonjakan volatilitas ekstrem (&ge; 4% 24h) pada sesi ini.
                  </div>
                ) : (
                  <div className="max-h-60 overflow-y-auto space-y-2">
                    {alerts.map((al, i) => (
                      <Link
                        key={i}
                        to={`/analysis/${encodeURIComponent(al.symbol)}`}
                        onClick={() => setNotifOpen(false)}
                        className="block p-2.5 rounded-xl neu-btn transition-all"
                      >
                        <div className="flex items-center justify-between text-[11px]">
                          <strong className="text-primary">{al.symbol}</strong>
                          <span className="text-tertiary font-semibold">Score {al.score}</span>
                        </div>
                        <div className="text-[11px] text-on-surface mt-0.5">{al.message}</div>
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>

          <Link
            to="/analysis/BTC_USDT"
            className="px-3 py-1.5 rounded-lg clay-btn-primary text-xs font-mono flex items-center gap-1.5 shrink-0"
            title="Terminal Kuantitatif BTC_USDT"
          >
            <span className="material-symbols-outlined text-[16px]">candlestick_chart</span>
            <span className="hidden sm:inline">Terminal</span>
          </Link>
        </div>
      </div>

      {/* 3. Sub-Navigation Bar */}
      <div className="w-full bg-[#0a0d0c]/90 backdrop-blur-md">
        <div className="max-w-[1720px] mx-auto px-4 sm:px-6 xl:px-10 py-2 flex items-center justify-between gap-3 overflow-x-auto no-scrollbar">
          <nav className="flex items-center gap-2 shrink-0">
            {navLinks.map((link) => {
              const isActive = link.matchPrefix
                ? location.pathname.startsWith(link.matchPrefix)
                : location.pathname === link.path;
              return (
                <Link
                  key={link.path}
                  to={link.path}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all duration-200 flex items-center whitespace-nowrap ${
                    isActive
                      ? 'clay-btn-primary text-[#090c08] font-bold'
                      : 'text-on-surface-variant hover:text-on-surface hover:bg-white/[0.04] border border-transparent hover:border-white/[0.08]'
                  }`}
                >
                  {link.label}
                </Link>
              );
            })}
          </nav>

          <div className="hidden 2xl:flex items-center gap-2 text-[11px] font-mono text-on-surface-variant shrink-0">
            <span>Feed:</span>
            <span
              className={`px-2.5 py-0.5 rounded-md font-semibold uppercase border ${
                isSpot
                  ? 'bg-tertiary-container text-tertiary border-tertiary/30'
                  : 'bg-primary-fixed text-primary border-primary/30'
              }`}
            >
              {isSpot ? 'MEXC SPOT (USDT)' : 'MEXC FUTURE (USDT-M)'}
            </span>
          </div>
        </div>
      </div>
    </header>
  );
}
