import React, { useEffect, useState, useCallback } from 'react';
import { Link } from 'react-router-dom';
import {
  Search,
  Download,
  RefreshCw,
  AlertTriangle,
  CheckCircle2,
  TrendingDown,
  Layers,
  Filter,
  ArrowRight,
  Clock,
  Activity,
} from 'lucide-react';
import { api } from '../services/api';
import { useMarket } from '../context/MarketContext';
import { formatCurrency, formatCompactNumber } from '../utils/formatters';

const STATUS_TABS = [
  { id: 'all', label: 'Semua Kandidat (50-90%)' },
  { id: 'Pembentukan dasar', label: '⭐ Pembentukan Dasar (Ideal Cicil Beli)' },
  { id: 'Konsolidasi / Transisi', label: 'Konsolidasi / Transisi' },
  { id: 'Sudah memantul', label: 'Sudah Memantul (>50%)' },
  { id: 'Jatuh bebas', label: '⚠️ Jatuh Bebas (Low <7 Hari)' },
];

export default function SpotDrawdownScanner() {
  const { setMarketType } = useMarket();

  // Filter & Konfigurasi Pipeline (Tahap 1 - 6)
  const [minVolumeUsdt, setMinVolumeUsdt] = useState(100000);
  const [minDrawdownPct, setMinDrawdownPct] = useState(50);
  const [maxDrawdownPct, setMaxDrawdownPct] = useState(90);
  const [timeframe, setTimeframe] = useState('1d');
  const [maxCoins, setMaxCoins] = useState(60);

  // Filter Tabel Lokal
  const [activeStatusTab, setActiveStatusTab] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [showErrors, setShowErrors] = useState(false);

  // Data Hasil Scan
  const [scanData, setScanData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const executeScan = useCallback(
    async (forceRefresh = false) => {
      setLoading(true);
      setError(null);
      try {
        const res = await api.getSpotDrawdownScan({
          minVolumeUsdt,
          minDrawdownPct,
          maxDrawdownPct,
          timeframe,
          maxCoins,
          forceRefresh,
        });
        setScanData(res);
      } catch (err) {
        console.error('Spot drawdown scanner error:', err);
        setError('Gagal menjalankan pemindaian MEXC Spot Drawdown Scanner. Pastikan server backend aktif.');
      } finally {
        setLoading(false);
      }
    },
    [minVolumeUsdt, minDrawdownPct, maxDrawdownPct, timeframe, maxCoins]
  );

  useEffect(() => {
    executeScan(false);
  }, [executeScan]);

  const items = scanData?.items || [];
  const stats = scanData?.pipeline_stats || {};
  const statusCounts = scanData?.status_counts || {};
  const errorsList = scanData?.errors || [];

  const filteredItems = items.filter((it) => {
    const matchesStatus = activeStatusTab === 'all' || it.status === activeStatusTab;
    const matchesSearch =
      !searchQuery.trim() ||
      it.symbol.toLowerCase().includes(searchQuery.toLowerCase()) ||
      it.base_asset.toLowerCase().includes(searchQuery.toLowerCase());
    return matchesStatus && matchesSearch;
  });

  const getStatusBadgeStyle = (status) => {
    switch (status) {
      case 'Pembentukan dasar':
        return 'bg-tertiary-container text-on-tertiary-container border border-tertiary/30';
      case 'Sudah memantul':
        return 'bg-primary-fixed text-primary border border-primary/30';
      case 'Jatuh bebas':
        return 'bg-error-container text-on-error-container border border-error/30';
      default:
        return 'bg-[#2a2112] text-[#e6b34b] border border-[#e6b34b]/30';
    }
  };

  return (
    <div className="max-w-[1720px] mx-auto space-y-5 font-body">
      {/* 1. COMPACT HEADER */}
      <div className="rounded-2xl clay-card px-5 py-4 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-[11px] font-mono">
            <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-tertiary-container border border-tertiary/30 text-on-tertiary-container font-semibold">
              <TrendingDown className="w-3 h-3 text-tertiary" />
              <span>SPOT CYCLE 50–90% PEAK</span>
            </span>
            <span className="text-on-surface-variant hidden sm:inline">
              Peak Close harian • Non-leveraged •{' '}
              <Link to="/" className="text-primary hover:underline">
                Metodologi
              </Link>
            </span>
          </div>

          <h1 className="text-2xl sm:text-3xl font-headline font-extrabold tracking-tight">
            <span className="text-on-surface">Spot Drawdown </span>
            <span className="text-primary">Scanner</span>
          </h1>
        </div>

        {/* Tombol Aksi Cepat */}
        <div className="flex flex-wrap items-center gap-2.5 shrink-0 font-mono text-xs">
          <button
            type="button"
            onClick={() => executeScan(true)}
            disabled={loading}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg clay-btn-primary text-[#090c08] font-bold cursor-pointer"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            <span>{loading ? 'Memindai Candle...' : 'Scan Ulang (Live)'}</span>
          </button>

          {scanData?.csv_filename && (
            <a
              href={api.getSpotDrawdownCsvUrl(scanData.csv_filename)}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg neu-btn text-tertiary font-semibold"
            >
              <Download className="w-4 h-4" />
              <span>Unduh {scanData.csv_filename}</span>
            </a>
          )}
        </div>
      </div>

      {/* 2. TELEMETRI FUNNEL 6 TAHAP */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4 font-mono">
        <div className="p-4 rounded-2xl neu-card">
          <div className="text-[10px] uppercase text-on-surface-variant">Tahap 1 • Universe Valid</div>
          <div className="text-xl font-bold text-on-surface mt-1">
            {stats.stage1_universe_count ?? '...'} <span className="text-xs font-normal text-secondary">USDT Spot</span>
          </div>
          <div className="text-[11px] text-on-surface-variant mt-1">
            Bebas token 3L/3S/5L/5S &amp; Stablecoin
          </div>
        </div>

        <div className="p-4 rounded-2xl neu-card">
          <div className="text-[10px] uppercase text-on-surface-variant">Tahap 2 • Lolos Likuiditas</div>
          <div className="text-xl font-bold text-primary mt-1">
            {stats.stage2_liquid_count ?? '...'}{' '}
            <span className="text-xs font-normal text-secondary">Koin Aktif</span>
          </div>
          <div className="text-[11px] text-on-surface-variant mt-1">
            QuoteVol 24h &ge; ${(minVolumeUsdt / 1000).toFixed(0)}K USDT
          </div>
        </div>

        <div className="p-4 rounded-2xl neu-card">
          <div className="text-[10px] uppercase text-on-surface-variant">Tahap 3 • Dipindai Candle</div>
          <div className="text-xl font-bold text-on-surface mt-1">
            {stats.stage3_scanned_count ?? '...'}{' '}
            <span className="text-xs font-normal text-secondary">
              ({scanData?.interval_resolved || timeframe}, 500 Bar)
            </span>
          </div>
          <div className="text-[11px] text-on-surface-variant mt-1">
            Cache hit: {stats.cache_hits ?? 0} | Skip &lt;60 bar: {stats.skipped_too_new_count ?? 0}
          </div>
        </div>

        <div className="p-4 rounded-2xl neu-card">
          <div className="text-[10px] uppercase text-on-surface-variant">
            Tahap 4 &amp; 5 • Lolos {minDrawdownPct}–{maxDrawdownPct}%
          </div>
          <div className="text-xl font-bold text-[#e6b34b] mt-1">
            {stats.matched_count ?? 0}{' '}
            <span className="text-xs font-normal text-secondary">Kandidat</span>
          </div>
          <div className="text-[11px] text-on-surface-variant mt-1">
            Waktu scan: {stats.elapsed_seconds ?? 0}s | Error: {stats.failed_count ?? 0}
          </div>
        </div>

        <div className="p-4 rounded-2xl lime-featured-card">
          <div className="text-[10px] uppercase text-[#090c08]/75 font-bold">
            ⭐ Pembentukan Dasar
          </div>
          <div className="text-xl font-extrabold text-[#090c08] mt-1">
            {statusCounts['Pembentukan dasar'] ?? 0}{' '}
            <span className="text-xs font-semibold text-[#090c08]/80">Koin Utama</span>
          </div>
          <div className="text-[11px] text-[#090c08]/80 font-medium mt-1">
            Umur dasar &gt;21 hari &amp; rebound &lt;30%
          </div>
        </div>
      </div>

      {/* 3. BANNER PERINGATAN ERROR / STATUS CODE JIKA ADA */}
      {(scanData?.warning || errorsList.length > 0) && (
        <div className="p-4 rounded-xl bg-[#2a2112] border border-[#e6b34b]/35 text-xs font-mono space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[#e6b34b]">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>
                {scanData?.warning ||
                  `Terdapat ${errorsList.length} simbol yang gagal diambil datanya selama pemindaian.`}
              </span>
            </div>
            {errorsList.length > 0 && (
              <button
                type="button"
                onClick={() => setShowErrors((prev) => !prev)}
                className="px-3 py-1 rounded-lg neu-btn text-[#e6b34b] cursor-pointer"
              >
                {showErrors ? 'Sembunyikan Detail Error' : `Lihat ${errorsList.length} Error Simbol`}
              </button>
            )}
          </div>

          {showErrors && errorsList.length > 0 && (
            <div className="max-h-40 overflow-y-auto neu-inset p-3 rounded-lg space-y-1 text-[11px] text-on-surface-variant">
              {errorsList.map((e, i) => (
                <div key={i} className="flex items-center justify-between">
                  <span className="text-error font-semibold">{e.symbol}</span>
                  <span>Status: {e.status_code || 'N/A'}</span>
                  <span className="truncate max-w-md">{e.error}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* 4. PANEL KONFIGURASI PARAMETER SCANNER */}
      <div className="p-5 rounded-2xl clay-card space-y-4 font-mono text-xs">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-2 text-on-surface font-semibold">
            <Filter className="w-4 h-4 text-primary" />
            <span>Konfigurasi Filter Scanner (Tahap 1–5)</span>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {/* Ambang Volume 24 Jam */}
            <div className="flex items-center gap-1.5">
              <span className="text-on-surface-variant">Min Vol 24h:</span>
              <select
                value={minVolumeUsdt}
                onChange={(e) => setMinVolumeUsdt(Number(e.target.value))}
                className="neu-inset text-on-surface rounded-lg px-3 py-1.5 focus:outline-none focus:border-primary/60 cursor-pointer"
              >
                <option value={50000} className="bg-[#131815]">$50,000 USDT</option>
                <option value={100000} className="bg-[#131815]">$100,000 USDT (Default)</option>
                <option value={250000} className="bg-[#131815]">$250,000 USDT</option>
                <option value={500000} className="bg-[#131815]">$500,000 USDT</option>
                <option value={1000000} className="bg-[#131815]">$1,000,000 USDT</option>
              </select>
            </div>

            {/* Rentang Drawdown */}
            <div className="flex items-center gap-1.5">
              <span className="text-on-surface-variant">Drawdown Peak:</span>
              <select
                value={`${minDrawdownPct}-${maxDrawdownPct}`}
                onChange={(e) => {
                  const [mn, mx] = e.target.value.split('-').map(Number);
                  setMinDrawdownPct(mn);
                  setMaxDrawdownPct(mx);
                }}
                className="neu-inset text-on-surface rounded-lg px-3 py-1.5 focus:outline-none focus:border-primary/60 cursor-pointer"
              >
                <option value="50-90" className="bg-[#131815]">50% s/d 90% (Rekomendasi)</option>
                <option value="60-90" className="bg-[#131815]">60% s/d 90% (Diskon Dalam)</option>
                <option value="40-90" className="bg-[#131815]">40% s/d 90% (Lebar)</option>
                <option value="50-85" className="bg-[#131815]">50% s/d 85% (Konservatif)</option>
              </select>
            </div>

            {/* Timeframe Candle */}
            <div className="flex items-center gap-1.5">
              <span className="text-on-surface-variant">Timeframe Siklus:</span>
              <select
                value={timeframe}
                onChange={(e) => setTimeframe(e.target.value)}
                className="neu-inset text-primary font-bold rounded-lg px-3 py-1.5 focus:outline-none focus:border-primary/60 cursor-pointer"
              >
                <option value="1d" className="bg-[#131815]">1d (500 Hari / ~1.4 Tahun)</option>
                <option value="1w" className="bg-[#131815]">1W (Mingguan / Multi-Tahun)</option>
              </select>
            </div>

            {/* Batas Jumlah Koin Dipindai */}
            <div className="flex items-center gap-1.5">
              <span className="text-on-surface-variant">Cakupan Koin:</span>
              <select
                value={maxCoins}
                onChange={(e) => setMaxCoins(Number(e.target.value))}
                className="neu-inset text-on-surface rounded-lg px-3 py-1.5 focus:outline-none focus:border-primary/60 cursor-pointer"
              >
                <option value={20} className="bg-[#131815]">Uji Cepat (Top 20 Koin)</option>
                <option value={60} className="bg-[#131815]">Standar (Top 60 Koin Likuid)</option>
                <option value={120} className="bg-[#131815]">Luas (Top 120 Koin Likuid)</option>
                <option value={250} className="bg-[#131815]">Full Scan (Top 250 Koin Likuid)</option>
              </select>
            </div>
          </div>
        </div>

        {/* Baris Filter Status & Pencarian Simbol */}
        <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-3 pt-3 border-t border-white/[0.08]">
          <div className="flex flex-wrap items-center gap-2">
            {STATUS_TABS.map((tab) => {
              const count =
                tab.id === 'all' ? items.length : statusCounts[tab.id] || 0;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveStatusTab(tab.id)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-mono transition-all cursor-pointer flex items-center gap-1.5 ${
                    activeStatusTab === tab.id
                      ? 'clay-btn-primary text-[#090c08] font-bold'
                      : 'neu-btn text-on-surface-variant hover:text-on-surface'
                  }`}
                >
                  <span>{tab.label}</span>
                  <span className={`px-1.5 py-0.2 rounded-md text-[10px] ${activeStatusTab === tab.id ? 'bg-[#090c08]/15 text-[#090c08]' : 'neu-inset'}`}>
                    {count}
                  </span>
                </button>
              );
            })}
          </div>

          <div className="relative">
            <Search className="w-3.5 h-3.5 text-on-surface-variant absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter simbol hasil scan (mis. XRP, SOL, SUI)..."
              className="pl-8 pr-3 py-1.5 text-xs font-mono rounded-lg neu-inset text-on-surface placeholder:text-secondary focus:outline-none focus:border-primary/60 w-full sm:w-64"
            />
          </div>
        </div>
      </div>

      {/* 5. TABEL OUTPUT TAHAP 6 */}
      <div className="overflow-x-auto rounded-2xl clay-card">
        <table className="w-full text-left border-collapse text-xs font-mono">
          <thead>
            <tr className="border-b border-white/[0.08] bg-[#0c0f0e] text-on-surface-variant uppercase tracking-wider text-[10px] select-none">
              <th className="py-3.5 px-4">Simbol Spot</th>
              <th className="py-3.5 px-4 text-right">Peak (Close) &amp; Tgl Peak</th>
              <th className="py-3.5 px-4 text-right">Harga Sekarang (Live)</th>
              <th className="py-3.5 px-4 text-center">Drawdown Sekarang</th>
              <th className="py-3.5 px-4 text-right">Low (Dasar) &amp; Tgl Low</th>
              <th className="py-3.5 px-4 text-center">Rebound dari Dasar</th>
              <th className="py-3.5 px-4 text-center">Umur Dasar</th>
              <th className="py-3.5 px-4 text-center">Time Frame</th>
              <th className="py-3.5 px-4 text-right">Volume 24 Jam</th>
              <th className="py-3.5 px-4 text-center">Rasio Vol (7d/30d)</th>
              <th className="py-3.5 px-4 text-center">Status Siklus</th>
              <th className="py-3.5 px-4 text-center">Aksi</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/[0.06] text-on-surface">
            {loading ? (
              <tr>
                <td colSpan={12} className="py-16 text-center text-on-surface-variant">
                  <div className="inline-flex flex-col items-center gap-2.5">
                    <div className="w-6 h-6 border-2 border-primary border-t-transparent rounded-full animate-spin" />
                    <span>
                      Memindai ratusan candle harian Spot MEXC (Tahap 1 s/d Tahap 6)...
                    </span>
                  </div>
                </td>
              </tr>
            ) : error ? (
              <tr>
                <td colSpan={12} className="py-12 text-center text-error">
                  {error}
                </td>
              </tr>
            ) : filteredItems.length === 0 ? (
              <tr>
                <td colSpan={12} className="py-12 text-center text-on-surface-variant">
                  Tidak ada koin yang cocok dengan filter status atau kata kunci saat ini.
                </td>
              </tr>
            ) : (
              filteredItems.map((item) => {
                const isVolAlive = item.volume_ratio >= 1.1;
                const isVolQuiet = item.volume_ratio < 0.7;

                return (
                  <tr
                    key={item.symbol}
                    className="hover:bg-white/[0.03] transition-colors"
                  >
                    {/* 1. Simbol */}
                    <td className="py-3.5 px-4">
                      <Link
                        to={`/analysis/${encodeURIComponent(item.futures_symbol)}`}
                        onClick={() => setMarketType('spot')}
                        className="group block"
                      >
                        <div className="font-bold text-on-surface group-hover:text-primary transition-colors flex items-center gap-1.5">
                          <span>{item.base_asset}/USDT</span>
                          <span className="text-[9px] px-1.5 py-0.5 rounded-md neu-inset text-on-surface-variant font-normal">
                            {item.candle_count}d
                          </span>
                        </div>
                        <div className="text-[10px] text-on-surface-variant mt-0.5">
                          {item.symbol}
                        </div>
                      </Link>
                    </td>

                    {/* 2. Peak */}
                    <td className="py-3.5 px-4 text-right">
                      <div className="font-bold text-on-surface">
                        {formatCurrency(item.peak, 'crypto', item.symbol)}
                      </div>
                      <div className="text-[10px] text-on-surface-variant">
                        {item.peak_date}
                      </div>
                      <div
                        className="text-[9px] text-secondary"
                        title={`High tertinggi (termasuk wick): ${item.peak_high} pada ${item.peak_high_date}`}
                      >
                        Wick High: {formatCurrency(item.peak_high, 'crypto', item.symbol)}
                      </div>
                    </td>

                    {/* 3. Harga Sekarang */}
                    <td className="py-3.5 px-4 text-right">
                      <div className="font-bold text-primary">
                        {formatCurrency(item.current_price, 'crypto', item.symbol)}
                      </div>
                      <div
                        className={`text-[10px] font-semibold ${
                          item.change_24h_pct >= 0 ? 'text-tertiary' : 'text-error'
                        }`}
                      >
                        24h: {item.change_24h_pct >= 0 ? '+' : ''}
                        {item.change_24h_pct}%
                      </div>
                    </td>

                    {/* 4. Drawdown Sekarang */}
                    <td className="py-3.5 px-4 text-center">
                      <span className="inline-block px-2.5 py-0.5 rounded-md bg-error-container text-on-error-container border border-error/30 font-bold">
                        -{item.drawdown_pct.toFixed(2)}%
                      </span>
                      <div
                        className="text-[9px] text-on-surface-variant mt-1"
                        title="Penurunan dari Peak Close ke titik Low terdalam setelah Peak (peak_to_low_pct)"
                      >
                        Peak&rarr;Low: -{item.peak_to_low_pct.toFixed(1)}%
                      </div>
                    </td>

                    {/* 5. Low Setelah Peak */}
                    <td className="py-3.5 px-4 text-right">
                      <div className="font-semibold text-on-surface">
                        {formatCurrency(item.low, 'crypto', item.symbol)}
                      </div>
                      <div className="text-[10px] text-on-surface-variant">
                        {item.low_date}
                      </div>
                    </td>

                    {/* 6. Rebound dari Dasar */}
                    <td className="py-3.5 px-4 text-center">
                      <span
                        className={`font-bold ${
                          item.rebound_pct < 30
                            ? 'text-tertiary'
                            : item.rebound_pct > 50
                            ? 'text-primary'
                            : 'text-[#e6b34b]'
                        }`}
                      >
                        +{item.rebound_pct.toFixed(2)}%
                      </span>
                    </td>

                    {/* 7. Umur Dasar */}
                    <td className="py-3.5 px-4 text-center">
                      <div className="inline-flex items-center gap-1 font-semibold text-on-surface">
                        <Clock className="w-3 h-3 text-on-surface-variant" />
                        <span>{item.bottom_age_days} hari</span>
                      </div>
                      <div className="text-[9px] text-on-surface-variant">
                        {item.bottom_age_days > 21
                          ? 'Dasar kuat (>21h)'
                          : item.bottom_age_days < 7
                          ? 'Baru turun (<7h)'
                          : 'Transisi (7-21h)'}
                      </div>
                    </td>

                    {/* 8. Time Frame */}
                    <td className="py-3.5 px-4 text-center">
                      <span className="inline-block px-2.5 py-0.5 rounded-md bg-primary-fixed text-primary border border-primary/30 font-bold uppercase">
                        {(item.timeframe || scanData?.interval_resolved || timeframe || '1d').toUpperCase()}
                      </span>
                      <div className="text-[9px] text-on-surface-variant mt-0.5">
                        {item.candle_count} Candle
                      </div>
                    </td>

                    {/* 9. Volume 24 Jam */}
                    <td className="py-3.5 px-4 text-right font-semibold text-on-surface">
                      ${formatCompactNumber(item.volume_24h)}
                    </td>

                    {/* 10. Rasio Volume */}
                    <td className="py-3.5 px-4 text-center">
                      <span
                        className={`px-2.5 py-0.5 rounded-md font-bold border ${
                          isVolAlive
                            ? 'bg-tertiary-container text-on-tertiary-container border-tertiary/30'
                            : isVolQuiet
                            ? 'neu-inset text-on-surface-variant border-white/10'
                            : 'bg-primary-fixed text-primary border-primary/30'
                        }`}
                      >
                        {item.volume_ratio.toFixed(2)}x
                      </span>
                      <div className="text-[9px] text-on-surface-variant mt-0.5">
                        {isVolAlive
                          ? 'Minat Hidup Lagi'
                          : isVolQuiet
                          ? 'Minat Sepi'
                          : 'Volume Stabil'}
                      </div>
                    </td>

                    {/* 11. Status Klasifikasi */}
                    <td className="py-3.5 px-4 text-center">
                      <span
                        className={`inline-block px-2.5 py-1 rounded-md text-[11px] font-bold whitespace-nowrap ${getStatusBadgeStyle(
                          item.status
                        )}`}
                      >
                        {item.status}
                      </span>
                    </td>

                    {/* 12. Aksi */}
                    <td className="py-3.5 px-4 text-center">
                      <Link
                        to={`/analysis/${encodeURIComponent(item.futures_symbol)}?timeframe=1d`}
                        onClick={() => setMarketType('spot')}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg neu-btn hover:text-primary text-on-surface text-[11px] font-semibold"
                      >
                        <span>Analisis</span>
                        <ArrowRight className="w-3 h-3" />
                      </Link>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

