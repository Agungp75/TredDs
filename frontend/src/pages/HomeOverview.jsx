import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Activity,
  Layers,
  ShieldCheck,
  Zap,
  Flame,
  TrendingDown,
  Image as ImageIcon,
  CandlestickChart,
  Compass,
  ChevronRight,
  Cpu,
  Lock,
} from 'lucide-react';
import { useMarket } from '../context/MarketContext';

const ARCHITECTURE_LAYERS = [
  {
    num: '01.',
    title: 'Geometry & Market Regime',
    subtitle: 'Layer 1 • Analisis Struktur Harga',
    featured: false,
    icon: Layers,
    accentClass: 'text-primary',
    iconBoxClass: 'bg-primary-fixed text-primary border border-primary/25',
    points: [
      'Regresi trendline robust RANSAC & Huber tahan manipulasi sumbu (scam wick).',
      'Detektor Swing Failure Pattern (SFP) untuk menangkap liquidity sweep institusional.',
      'Klasifikasi rezim ADX(14) + Hurst Exponent, Fibonacci otomatis, & filter BTC Relative Strength.',
    ],
  },
  {
    num: '02.',
    title: 'MEXC Derivatives & Orderflow',
    subtitle: 'Layer 2 • Mikrostruktur & Likuiditas Real-Time',
    featured: true,
    icon: Zap,
    accentClass: 'text-[#090c08]',
    iconBoxClass: 'bg-[#090c08]/12 text-[#090c08]',
    points: [
      'Pembacaan 20-Level Orderbook Imbalance (OBI) beserta deteksi dinding Bid & Ask terkuat.',
      'Matriks Open Interest (HoldVol) & Funding Rate 8-jam untuk mendeteksi potensi Short/Long Squeeze.',
      'Pelacakan Cumulative Volume Delta (CVD) serta kalkulasi kapasitas order Zero-Slippage.',
    ],
  },
  {
    num: '03.',
    title: 'Execution, Stat EV & AI Co-Pilot',
    subtitle: 'Layer 3 • Keputusan Kuantitatif & Risiko',
    featured: false,
    icon: ShieldCheck,
    accentClass: 'text-tertiary',
    iconBoxClass: 'bg-tertiary-container text-tertiary border border-tertiary/25',
    points: [
      'Rencana eksekusi Limit Maker (0.00% Fee) vs Taker Breakout dengan net R:R setelah fee.',
      'Split TP1 (50%) / TP2 bertahap, Protected Swing Stop Loss, serta ukuran posisi Half-Kelly.',
      'Uji signifikansi historis Wilcoxon (p < 0.05) + Multi-Scenario AI Co-Pilot terintegrasi.',
    ],
  },
];

const WORKSPACE_MODULES = [
  {
    to: '/screener',
    badge: 'SCREENER ENGINE',
    title: 'Opportunity Screener',
    icon: Activity,
    desc: 'Pemindai dua tahap seluruh pasangan MEXC Spot & USDT-M Perp. Menyaring peluang Squeeze, SFP Stop-Hunt, dan High Net-EV dilengkapi matriks korelasi Alt/BTC serta jadwal funding 8-jam.',
  },
  {
    to: '/crypto',
    badge: 'PATTERN RADAR',
    title: 'Market & Draw Explorer',
    icon: Compass,
    desc: 'Radar aset aktif per kategori (L1/L2, DeFi, AI, Meme, Whale Inflow), telemetri On-Chain & GitHub Dev Activity, serta kanvas Draw Pattern berbasis Z-Score Cosine Similarity.',
  },
  {
    to: '/analysis/BTC_USDT',
    badge: 'DEEP TERMINAL',
    title: 'Quant Terminal (3-Layer)',
    icon: CandlestickChart,
    desc: 'Ruang kerja grafik Dual-Engine (ATRED Quant Chart + TradingView), proyeksi zona masa depan, indikator Stochastic (14,3,3) & konfluensi multi-indikator, hingga kalkulator risiko posisi.',
  },
  {
    to: '/spot-scanner',
    badge: 'CYCLE SCANNER',
    title: 'Spot Drawdown 50–90%',
    icon: TrendingDown,
    desc: 'Pipeline 6 tahap penyaring koin Spot USDT aktif (non-leveraged & bebas stablecoin). Menggunakan Peak Close harian untuk membedakan fase Pembentukan Dasar dari koin Jatuh Bebas.',
  },
  {
    to: '/chart-image-search',
    badge: 'OPENCV + VISION',
    title: 'Visual Chart Search',
    icon: ImageIcon,
    desc: 'Tempel (Ctrl+V) atau unggah screenshot analisa TradingView untuk mengekstrak struktur candlestick, trendline, dan bias setup, lalu mencari aset MEXC dengan formasi paling mirip.',
  },
];

const SCORE_WEIGHTS = [
  { label: 'Layer 1 • Technical & Geometry', pct: 30, color: 'bg-primary' },
  { label: 'Layer 2 • Orderflow, OBI & OI', pct: 30, color: 'bg-[#4ade80]' },
  { label: 'Layer 3 • Statistical Net EV', pct: 25, color: 'bg-[#38bdf8]' },
  { label: 'BTC Gate & Relative Strength', pct: 15, color: 'bg-[#e6b34b]' },
];

export default function HomeOverview() {
  const navigate = useNavigate();
  const { setMarketType } = useMarket();

  const openMarketScreener = (mode) => {
    setMarketType(mode);
    navigate('/screener');
  };

  return (
    <div className="max-w-[1720px] w-full mx-auto space-y-12 font-body">
      {/* 1. HERO: SYSTEM OVERVIEW & ARCHITECTURE BLUEPRINT */}
      <section className="relative overflow-hidden rounded-3xl clay-card p-7 sm:p-10">
        <div className="absolute -left-16 -top-16 w-80 h-80 rounded-full bg-[#bafa1e]/10 blur-3xl pointer-events-none" />
        <div className="absolute right-0 bottom-0 w-96 h-96 rounded-full bg-[#bafa1e]/6 blur-3xl pointer-events-none" />

        <div className="relative z-10 grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
          {/* Left Pitch */}
          <div className="lg:col-span-7 space-y-5">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-md bg-primary-fixed border border-primary/30 text-primary text-xs font-mono font-semibold">
              <Cpu className="w-3.5 h-3.5" />
              <span>ATRED v3.0 • SYSTEM ARCHITECTURE &amp; METHODOLOGY</span>
            </div>

            <h1 className="text-3xl sm:text-5xl font-headline font-extrabold tracking-tight leading-[1.12]">
              <span className="text-on-surface">Sistem Analisa </span>
              <span className="text-primary">Kuantitatif</span>
              <span className="text-secondary"> &amp; Mikrostruktur MEXC.</span>
            </h1>

            <p className="text-sm sm:text-base text-on-surface-variant leading-relaxed max-w-2xl">
              ATRED mengintegrasikan pemindaian struktur geometris harga, telemetri orderbook MEXC secara real-time, validasi statistik probabilitas, dan pencocokan pola visual dalam satu arsitektur terpadu—sehingga setiap menu kerja tampil ringkas dan berfokus penuh pada eksekusi.
            </p>

            {/* Primary Navigation Actions */}
            <div className="flex flex-wrap items-center gap-3 pt-1 font-mono text-xs">
              <button
                type="button"
                onClick={() => openMarketScreener('future')}
                className="inline-flex items-center gap-2 px-5 py-3 rounded-xl clay-btn-primary text-[#090c08] font-bold cursor-pointer"
              >
                <span>Buka Future Screener</span>
                <ChevronRight className="w-4 h-4" />
              </button>

              <button
                type="button"
                onClick={() => openMarketScreener('spot')}
                className="inline-flex items-center gap-2 px-4 py-3 rounded-xl neu-btn text-on-surface font-semibold cursor-pointer"
              >
                <Activity className="w-4 h-4 text-tertiary" />
                <span>Buka Spot Screener</span>
              </button>

              <Link
                to="/analysis/BTC_USDT"
                className="inline-flex items-center gap-2 px-4 py-3 rounded-xl neu-btn text-on-surface-variant hover:text-on-surface font-semibold"
              >
                <CandlestickChart className="w-4 h-4 text-primary" />
                <span>Quant Terminal</span>
              </Link>
            </div>
          </div>

          {/* Right Live Quantitative Formula & Guardrails Card */}
          <div className="lg:col-span-5">
            <div className="rounded-2xl neu-inset p-5 sm:p-6 space-y-5 border border-white/[0.08]">
              <div className="flex items-center justify-between border-b border-white/[0.08] pb-3">
                <div>
                  <span className="text-[10px] font-mono uppercase tracking-widest text-primary font-bold">
                    Composite Alpha Formula
                  </span>
                  <h2 className="text-sm font-headline font-bold text-on-surface mt-0.5">
                    Pembobotan Opportunity Score (0–100)
                  </h2>
                </div>
                <span className="px-2.5 py-1 rounded-md bg-primary-fixed text-primary border border-primary/30 text-[10px] font-mono font-bold">
                  LIVE WEIGHTS
                </span>
              </div>

              <div className="space-y-3 font-mono text-xs">
                {SCORE_WEIGHTS.map((w) => (
                  <div key={w.label} className="space-y-1.5">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="text-on-surface-variant">{w.label}</span>
                      <span className="text-on-surface font-bold">{w.pct}%</span>
                    </div>
                    <div className="h-2 rounded-full bg-[#161b18] overflow-hidden p-0.5">
                      <div
                        className={`h-full rounded-full ${w.color}`}
                        style={{ width: `${w.pct}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-2 gap-2.5 pt-2 border-t border-white/[0.08] font-mono text-[11px]">
                <div className="p-2.5 rounded-xl bg-[#131815] border border-white/[0.06]">
                  <span className="text-secondary block text-[10px]">Maker Optimization</span>
                  <span className="text-primary font-bold">0.00% Maker Fee</span>
                </div>
                <div className="p-2.5 rounded-xl bg-[#131815] border border-white/[0.06]">
                  <span className="text-secondary block text-[10px]">Basis Guard</span>
                  <span className="text-tertiary font-bold">Fair Dev &le; 0.25%</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 2. ARSITEKTUR 3-LAYER (01 / 02 ACID-LIME FEATURED / 03) */}
      <section className="space-y-5">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-3 px-1">
          <div>
            <span className="text-[11px] font-mono uppercase tracking-widest text-primary font-semibold">
              Multi-Layer Pipeline
            </span>
            <h2 className="text-2xl sm:text-3xl font-headline font-extrabold text-on-surface mt-1">
              Arsitektur Inti <span className="text-primary">3-Layer</span> ATRED
            </h2>
          </div>
          <p className="text-xs sm:text-sm text-on-surface-variant max-w-md">
            Setiap pasangan aset dievaluasi secara berurutan melalui struktur harga, mikrostruktur orderflow, dan validasi ekspektasi sebelum muncul di screener.
          </p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 items-stretch">
          {ARCHITECTURE_LAYERS.map((layer) => {
            const Icon = layer.icon;
            return (
              <div
                key={layer.num}
                className={`rounded-3xl p-6 flex flex-col justify-between space-y-5 transition-transform hover:-translate-y-0.5 ${
                  layer.featured ? 'lime-featured-card' : 'clay-card'
                }`}
              >
                <div className="space-y-4">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <span
                        className={`text-sm font-mono font-extrabold ${
                          layer.featured ? 'text-[#090c08]/75' : 'text-primary'
                        }`}
                      >
                        {layer.num}
                      </span>
                      <div
                        className={`text-[11px] font-mono mt-0.5 ${
                          layer.featured ? 'text-[#090c08]/75 font-semibold' : 'text-on-surface-variant'
                        }`}
                      >
                        {layer.subtitle}
                      </div>
                      <h3
                        className={`text-xl font-headline font-extrabold mt-1 ${
                          layer.featured ? 'text-[#090c08]' : 'text-on-surface'
                        }`}
                      >
                        {layer.title}
                      </h3>
                    </div>
                    <div className={`p-2.5 rounded-xl shrink-0 ${layer.iconBoxClass}`}>
                      <Icon className="w-5 h-5" />
                    </div>
                  </div>

                  <ul className="space-y-2.5 text-xs leading-relaxed">
                    {layer.points.map((pt, idx) => (
                      <li
                        key={idx}
                        className={`flex items-start gap-2 ${
                          layer.featured ? 'text-[#090c08]/90 font-medium' : 'text-on-surface-variant'
                        }`}
                      >
                        <span
                          className={`mt-1.5 w-1.5 h-1.5 rounded-full shrink-0 ${
                            layer.featured ? 'bg-[#090c08]' : 'bg-primary'
                          }`}
                        />
                        <span>{pt}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div
                  className={`pt-3 border-t text-[11px] font-mono font-semibold flex items-center justify-between ${
                    layer.featured
                      ? 'border-[#090c08]/15 text-[#090c08]'
                      : 'border-white/[0.08] text-primary'
                  }`}
                >
                  <span>Terintegrasi di Quant Terminal</span>
                  <Link
                    to="/analysis/BTC_USDT"
                    className="inline-flex items-center gap-1 hover:underline"
                  >
                    <span>Lihat Live</span>
                    <ChevronRight className="w-3.5 h-3.5" />
                  </Link>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* 3. PANDUAN MODUL & MENU WORKSPACE */}
      <section className="space-y-5">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-3 px-1">
          <div>
            <span className="text-[11px] font-mono uppercase tracking-widest text-primary font-semibold">
              Workspace Directory
            </span>
            <h2 className="text-2xl sm:text-3xl font-headline font-extrabold text-on-surface mt-1">
              Penjelasan Menu &amp; <span className="text-primary">Fungsi Modul</span>
            </h2>
          </div>
          <p className="text-xs sm:text-sm text-on-surface-variant max-w-md">
            Setiap menu kerja difokuskan pada data dan aksi eksekusi tanpa teks penjelasan yang berulang.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
          {WORKSPACE_MODULES.map((mod) => {
            const Icon = mod.icon;
            return (
              <Link
                key={mod.to}
                to={mod.to}
                className="clay-card rounded-2xl p-6 flex flex-col justify-between space-y-4 hover:-translate-y-0.5 hover:border-primary/40 transition-all group"
              >
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="px-2.5 py-0.5 rounded-md bg-primary-fixed text-primary border border-primary/25 text-[10px] font-mono font-bold">
                      {mod.badge}
                    </span>
                    <div className="p-2 rounded-xl neu-inset text-primary group-hover:bg-primary group-hover:text-[#090c08] transition-colors">
                      <Icon className="w-4 h-4" />
                    </div>
                  </div>
                  <h3 className="text-lg font-headline font-bold text-on-surface group-hover:text-primary transition-colors">
                    {mod.title}
                  </h3>
                  <p className="text-xs text-on-surface-variant leading-relaxed">
                    {mod.desc}
                  </p>
                </div>

                <div className="pt-3 border-t border-white/[0.07] flex items-center justify-between text-xs font-mono text-primary font-semibold">
                  <span>Buka Workspace</span>
                  <ChevronRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
                </div>
              </Link>
            );
          })}

          {/* 6th Card: Metodologi Proteksi & Privasi */}
          <div className="neu-card rounded-2xl p-6 flex flex-col justify-between space-y-4">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="px-2.5 py-0.5 rounded-md bg-tertiary-container text-tertiary border border-tertiary/25 text-[10px] font-mono font-bold">
                  METHODOLOGY &amp; SAFETY
                </span>
                <div className="p-2 rounded-xl neu-inset text-tertiary">
                  <Lock className="w-4 h-4" />
                </div>
              </div>
              <h3 className="text-lg font-headline font-bold text-on-surface">
                Proteksi Data, Wick Guard &amp; Privasi
              </h3>
              <ul className="space-y-2 text-xs text-on-surface-variant leading-relaxed">
                <li>
                  • <strong className="text-on-surface">Peak Close Spot Scanner:</strong> Menggunakan harga Close harian (&ge;60 candle) agar kebal terhadap lonjakan jarum (<em>wick pump</em>) sesaat.
                </li>
                <li>
                  • <strong className="text-on-surface">Circuit Breaker (STALE_HALTED):</strong> Menangguhkan sinyal bila latensi data &gt;60s atau deviasi Fair Price &gt;0.25%.
                </li>
                <li>
                  • <strong className="text-on-surface">Zero-Save Visual Search:</strong> Gambar screenshot diproses sementara di RAM dan otomatis dihapus setelah pemindaian selesai.
                </li>
              </ul>
            </div>
            <div className="pt-3 border-t border-white/[0.07] text-[11px] font-mono text-secondary flex items-center gap-2">
              <Flame className="w-3.5 h-3.5 text-[#e6b34b]" />
              <span>Alat bantu probabilitas kuantitatif, bukan saran investasi.</span>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
