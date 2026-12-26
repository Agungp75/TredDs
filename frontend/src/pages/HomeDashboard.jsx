import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Activity, Flame, Shield, Sparkles, ChevronRight, Zap } from 'lucide-react';
import { api } from '../services/api';
import { useMarket } from '../context/MarketContext';
import ScreenerTable from '../components/screener/ScreenerTable';
import CryptoCorrelationMatrix from '../components/widgets/CryptoCorrelationMatrix';
import CryptoCatalystCalendar from '../components/widgets/CryptoCatalystCalendar';

export default function HomeDashboard() {
  const { marketType } = useMarket();
  const [screenerData, setScreenerData] = useState({ total: 0, items: [] });
  const [timeframe, setTimeframe] = useState('15m');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadData() {
      setLoading(true);
      try {
        const res = await api.getScreener('crypto', 0, timeframe, 'all', marketType);
        setScreenerData(res || { total: 0, items: [] });
      } catch (err) {
        console.error('Failed fetching MEXC screener', err);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, [timeframe, marketType]);

  const sfpOrSurgeCount = screenerData.items.filter(
    (i) => i.sfp_detected !== 'NONE' || i.volume_anomaly
  ).length;
  const highEvCount = screenerData.items.filter(
    (i) => i.trade_validity === 'EXECUTABLE_HIGH_EDGE' || i.score >= 78
  ).length;
  const squeezeCount = screenerData.items.filter((i) => i.strategy_tags?.is_squeeze).length;

  return (
    <div className="space-y-6 max-w-[1720px] w-full mx-auto font-body">
      {/* 1. Compact Executive Screener Header */}
      <div className="rounded-2xl clay-card px-5 py-4 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-[11px] font-mono">
            <span className="px-2 py-0.5 rounded bg-primary-fixed border border-primary/30 text-primary font-semibold uppercase">
              MEXC {marketType === 'spot' ? 'SPOT (USDT)' : 'USDT-M PERP'}
            </span>
            <span className="text-on-surface-variant">Two-Stage Scanner • 0% Maker Fee</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-headline font-extrabold tracking-tight">
            <span className="text-on-surface">Opportunity </span>
            <span className="text-primary">Screener</span>
            <span className="text-secondary">.</span>
          </h1>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 font-mono text-xs">
          <Link
            to="/"
            className="inline-flex items-center space-x-1.5 px-3.5 py-2 rounded-lg neu-btn text-on-surface-variant hover:text-primary font-medium"
          >
            <Sparkles className="w-3.5 h-3.5 text-primary" />
            <span>Panduan Sistem</span>
          </Link>

          <Link
            to="/analysis/SOL_USDT"
            className="inline-flex items-center px-3 py-2 rounded-lg neu-btn text-tertiary font-semibold"
          >
            <span>⚡ SOL_USDT</span>
          </Link>

          <Link
            to="/analysis/PEPE_USDT"
            className="inline-flex items-center px-3 py-2 rounded-lg neu-btn text-[#e6b34b] font-semibold"
          >
            <span>🐸 PEPE_USDT</span>
          </Link>

          <Link
            to="/analysis/BTC_USDT"
            className="inline-flex items-center space-x-1.5 px-4 py-2 rounded-lg clay-btn-primary text-[#090c08] font-bold"
          >
            <span>Quant Terminal</span>
            <ChevronRight className="w-4 h-4" />
          </Link>
        </div>
      </div>

      {/* 2. 4 Telemetry Stat Cards (Numbered Showcase: 01, 02 Acid-Lime Featured, 03, 04) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 rounded-2xl neu-card flex items-start justify-between gap-3">
          <div className="space-y-1.5">
            <span className="text-xs font-mono font-bold text-primary/80">01.</span>
            <div className="text-xl font-headline font-bold font-mono text-on-surface">
              {screenerData.total} USDT-M Pairs
            </div>
            <div className="text-[11px] text-on-surface-variant font-mono">
              Stage-1 Funnel &rarr; Stage-2 Deep Scan
            </div>
          </div>
          <div className="p-2.5 rounded-xl bg-primary-fixed text-primary border border-primary/25">
            <Activity className="w-5 h-5" />
          </div>
        </div>

        <div className="p-5 rounded-2xl lime-featured-card flex items-start justify-between gap-3">
          <div className="space-y-1.5">
            <span className="text-xs font-mono font-extrabold text-[#090c08]/75">02.</span>
            <div className="text-xl font-headline font-extrabold font-mono text-[#090c08]">
              {squeezeCount} Squeeze Setups
            </div>
            <div className="text-[11px] text-[#090c08]/80 font-mono font-semibold">
              Funding &amp; OI Imbalance Fuel
            </div>
          </div>
          <div className="p-2.5 rounded-xl bg-[#090c08]/12 text-[#090c08]">
            <Zap className="w-5 h-5" />
          </div>
        </div>

        <div className="p-5 rounded-2xl neu-card flex items-start justify-between gap-3">
          <div className="space-y-1.5">
            <span className="text-xs font-mono font-bold text-[#e6b34b]">03.</span>
            <div className="text-xl font-headline font-bold font-mono text-on-surface">
              {sfpOrSurgeCount} SFP / Surges
            </div>
            <div className="text-[11px] text-on-surface-variant font-mono">
              Stop-Hunt Sweep &amp; Vol &gt; 1.5x SMA
            </div>
          </div>
          <div className="p-2.5 rounded-xl bg-[#2a2112] text-[#e6b34b] border border-[#e6b34b]/25">
            <Flame className="w-5 h-5" />
          </div>
        </div>

        <div className="p-5 rounded-2xl neu-card flex items-start justify-between gap-3">
          <div className="space-y-1.5">
            <span className="text-xs font-mono font-bold text-tertiary">04.</span>
            <div className="text-xl font-headline font-bold font-mono text-tertiary">
              {highEvCount} High Net-EV
            </div>
            <div className="text-[11px] text-on-surface-variant font-mono">
              EV Net &gt; +0.15% (0% Maker Fee)
            </div>
          </div>
          <div className="p-2.5 rounded-xl bg-tertiary-container text-tertiary border border-tertiary/25">
            <Shield className="w-5 h-5" />
          </div>
        </div>
      </div>

      {/* 3. Main Two-Stage MEXC Opportunity Screener Table */}
      <div className="space-y-3.5 pt-1">
        <div className="flex items-center justify-between px-1">
          <h2 className="text-base font-headline font-bold text-on-surface flex items-center space-x-2">
            <Activity className="w-4 h-4 text-primary" />
            <span>Two-Stage MEXC Opportunity Screener</span>
          </h2>
          <span className="text-xs font-mono text-on-surface-variant hidden sm:inline">
            0.30 Tech + 0.30 Orderflow/OI + 0.25 Stat EV + 0.15 BTC RS
          </span>
        </div>

        <ScreenerTable
          items={screenerData.items}
          isLoading={loading}
          timeframe={timeframe}
          onTimeframeChange={setTimeframe}
        />
      </div>

      {/* 4. Bottom Intelligence Widgets: BTC Correlation/RS Matrix & MEXC Funding Settlement Calendar */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 pt-2">
        <CryptoCorrelationMatrix />
        <CryptoCatalystCalendar />
      </div>
    </div>
  );
}
