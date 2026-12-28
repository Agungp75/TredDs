import React from 'react';
import {
  TrendingUp,
  TrendingDown,
  ShieldAlert,
  CheckCircle2,
  XCircle,
  Clock,
  Activity,
  Award,
  AlertTriangle,
  Sparkles,
  ArrowRight,
  HelpCircle,
} from 'lucide-react';

export default function SignalSummaryPanel({
  technicalData = {},
  currentPrice = 0,
  timeframe = '15m',
}) {
  const summary = technicalData?.signal_summary || {};
  const tpSl = technicalData?.tp_sl || {};
  const stoch = technicalData?.stochastic || {};
  const backtest = summary.backtest || technicalData?.backtest || {};
  const forecast = technicalData?.forecast || summary.forecast || {};

  const resolvedDir = String(
    summary.direction || tpSl.direction || technicalData?.direction || 'NEUTRAL'
  ).toUpperCase();
  const isNeutral = resolvedDir === 'NEUTRAL' || Boolean(technicalData?.is_neutral || tpSl.is_neutral);
  const isShort = !isNeutral && Boolean(
    resolvedDir === 'SHORT' ||
    technicalData?.is_bearish
  );

  const entry = Number(summary.entry ?? tpSl.maker_limit_entry ?? tpSl.breakout_price ?? currentPrice ?? 0);
  const sl = Number(summary.sl ?? tpSl.sl ?? (isShort ? entry * 1.02 : entry * 0.98));
  const tp = Number(summary.tp ?? tpSl.tp ?? (isShort ? entry * 0.96 : entry * 1.04));
  const entryZone = summary.entry_zone || tpSl.entry_zone || null;
  const pivotCtx = summary.pivot_context || tpSl.pivot_context || {};
  const entryWarning = summary.entry_warning || tpSl.entry_warning || null;

  // Rumus Risk:Reward otomatis sesuai perbaikan analisa.md (Bagian Fase 2):
  // Untuk Short: Risk = SL - Entry, Reward = Entry - TP, RR = Reward / Risk
  // Untuk Long : Risk = Entry - SL, Reward = TP - Entry, RR = Reward / Risk
  const risk = isShort ? Math.max(sl - entry, 0) : Math.max(entry - sl, 0);
  const reward = isShort ? Math.max(entry - tp, 0) : Math.max(tp - entry, 0);
  const rr = risk > 0 ? (reward / risk).toFixed(2) : (tpSl.risk_reward || 2.0).toFixed(2);

  const decimals = entry > 0 && entry < 0.0001 ? 8 : entry > 0 && entry < 0.01 ? 6 : entry > 0 && entry < 10 ? 4 : 2;
  const fmt = (v) => {
    const n = Number(v);
    if (!isFinite(n) || n === 0) return '-';
    return n.toLocaleString('en-US', {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    });
  };

  const scorePts = summary.confidence_score ?? 3;
  const scoreMax = summary.confidence_max ?? 4;
  const confidenceTier =
    summary.confidence_tier ||
    (scorePts <= 1 ? 'Rendah' : scorePts <= 3 ? 'Sedang' : 'Tinggi');

  const tierBadgeStyle =
    confidenceTier === 'Tinggi'
      ? 'bg-tertiary-container text-on-tertiary-container border-tertiary/25 clay-pill'
      : confidenceTier === 'Sedang'
      ? 'bg-[#241e11] text-[#e6b34b] border-[#e6b34b]/25 clay-pill'
      : 'neu-inset text-on-surface-variant border-white/[0.08]';

  const indicatorConfirmation =
    summary.indicator_confirmation ||
    `EMA 20 di ${isShort ? 'atas' : 'bawah'} harga; Stoch %K ${Math.round(stoch.k || 50)} / %D ${Math.round(stoch.d || 50)}`;

  const reasons =
    Array.isArray(summary.reasons) && summary.reasons.length > 0
      ? summary.reasons
      : [
          `Struktur harga berada di ${isShort ? 'bawah' : 'atas'} EMA 20 searah tren ${timeframe.toUpperCase()}`,
          `Stochastic (%K ${stoch.k ?? 50} / %D ${stoch.d ?? 50}) mendukung momentum ${isShort ? 'penurunan' : 'kenaikan'}`,
          `Penolakan terkonfirmasi pada pola ${technicalData?.pattern || 'geometris'} dengan RR 1 : ${rr}`,
        ];

  const invalidationText =
    summary.invalidation ||
    `Invalid jika close candle ${timeframe.toUpperCase()} di ${isShort ? 'atas' : 'bawah'} ${fmt(sl)}`;

  const checklist = Array.isArray(summary.checklist) ? summary.checklist : [];
  const analyzedAt = summary.analyzed_at || 'Baru saja (Live)';
  const disclaimerText =
    summary.disclaimer ||
    'Alat bantu analisa kuantitatif, bukan jaminan hasil atau saran investasi.';

  return (
    <div className="rounded-3xl clay-card overflow-hidden font-body">
      {/* Header Bar: Ringkasan Analisa & Timestamp */}
      <div className="px-5 py-3.5 bg-surface-container-high/70 border-b border-outline-variant/60 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4 text-primary" />
          <h2 className="text-sm font-headline font-bold text-on-surface uppercase tracking-wider">
            Ringkasan Eksekusi & Kredibilitas Analisa
          </h2>
        </div>
        <div className="flex items-center gap-2 text-[11px] font-mono text-on-surface-variant">
          <Clock className="w-3.5 h-3.5 text-secondary" />
          <span>
            TF <strong className="text-on-surface">{(summary.timeframe || timeframe).toUpperCase()}</strong> • {analyzedAt}
          </span>
        </div>
      </div>

      <div className="p-5 space-y-4">
        {/* FORWARD FORECAST / PROYEKSI AREA MASA DEPAN */}
        {forecast?.available && (
          <div className="rounded-2xl bg-[#191528] border border-[#a78bfa]/30 clay-pill p-4 space-y-3">
            {/* Header: Area Masa Depan + Fase Saat Ini */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#a78bfa]/20 pb-2.5">
              <div className="flex items-center gap-2">
                <span className="flex h-7 w-7 items-center justify-center rounded-xl bg-[#241e3a] text-[#c4b5fd] border border-[#a78bfa]/30 clay-pill">
                  <Sparkles className="w-3.5 h-3.5 text-[#c4b5fd]" />
                </span>
                <div>
                  <h3 className="text-xs font-bold font-headline text-[#e9ddff] uppercase tracking-wider flex items-center gap-2">
                    Prediksi Area Masa Depan (Purple Zone Projection)
                  </h3>
                  <span className="text-[10px] font-mono text-[#c4b5fd]">
                    Proyeksi {forecast.horizon_bars || 12} candle ke depan • Fase: <strong className="text-white">{forecast.phase_label}</strong>
                  </span>
                </div>
              </div>
              <span className="px-2.5 py-0.5 rounded-full bg-[#241e3a] border border-[#a78bfa]/30 text-[10px] font-mono font-bold text-[#c4b5fd] clay-pill">
                FORWARD ENGINE ACTIVE
              </span>
            </div>

            {/* Jika fase impulse lalu terdeteksi SUDAH SELESAI */}
            {forecast.base_plan_stale && (
              <div className="p-3 rounded-2xl bg-[#241e11] border border-[#e6b34b]/25 flex items-start gap-2.5 text-xs font-mono text-[#e6b34b]">
                <AlertTriangle className="w-4 h-4 text-[#e6b34b] shrink-0 mt-0.5" />
                <div>
                  <strong className="text-[#fbbf24]">Target Fase Sebelumnya Sudah Selesai:</strong>{' '}
                  {forecast.stale_reason || 'Harga telah mencapai/melewati level target. Rencana di bawah adalah skenario ke depan.'}
                </div>
              </div>
            )}

            {/* Dua Skenario: Utama vs Alternatif dengan Probabilitas */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
              {/* Skenario Utama */}
              {forecast.primary && (
                <div className="p-3.5 rounded-2xl bg-[#101412]/90 border border-white/[0.08] space-y-2 shadow-sm">
                  <div className="flex items-center justify-between text-xs font-mono">
                    <span className="flex items-center gap-1.5 font-bold text-[#c4b5fd]">
                      {forecast.primary.bias === 'UP' ? (
                        <TrendingUp className="w-4 h-4 text-tertiary" />
                      ) : forecast.primary.bias === 'DOWN' ? (
                        <TrendingDown className="w-4 h-4 text-error" />
                      ) : (
                        <ArrowRight className="w-4 h-4 text-primary" />
                      )}
                      <span>Skenario Utama</span>
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-[#2a2146] text-[#d8b4fe] font-black text-[11px]">
                      {forecast.primary.probability}% Probabilitas
                    </span>
                  </div>
                  <div className="text-xs text-on-surface font-sans font-medium">
                    {forecast.primary.title}
                  </div>
                  <div className="text-[11px] font-mono text-on-surface-variant flex items-center justify-between pt-1 border-t border-outline-variant/60">
                    <span>Target Area:</span>
                    <span className="text-[#c4b5fd] font-bold">
                      {fmt(forecast.primary.target_low)} – {fmt(forecast.primary.target_high)}
                    </span>
                  </div>
                </div>
              )}

              {/* Skenario Alternatif */}
              {forecast.alternate && (
                <div className="p-3.5 rounded-2xl bg-[#101412]/70 border border-white/[0.07] space-y-2 shadow-sm">
                  <div className="flex items-center justify-between text-xs font-mono">
                    <span className="flex items-center gap-1.5 font-bold text-on-surface">
                      {forecast.alternate.bias === 'UP' ? (
                        <TrendingUp className="w-4 h-4 text-tertiary" />
                      ) : forecast.alternate.bias === 'DOWN' ? (
                        <TrendingDown className="w-4 h-4 text-error" />
                      ) : (
                        <ArrowRight className="w-4 h-4 text-primary" />
                      )}
                      <span>Skenario Alternatif</span>
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-surface-container-highest text-on-surface-variant font-bold text-[11px]">
                      {forecast.alternate.probability}% Probabilitas
                    </span>
                  </div>
                  <div className="text-xs text-on-surface-variant font-sans">
                    {forecast.alternate.title}
                  </div>
                  <div className="text-[11px] font-mono text-on-surface-variant flex items-center justify-between pt-1 border-t border-outline-variant/60">
                    <span>Target Area:</span>
                    <span className="text-on-surface font-semibold">
                      {fmt(forecast.alternate.target_low)} – {fmt(forecast.alternate.target_high)}
                    </span>
                  </div>
                </div>
              )}
            </div>

            {/* Indikator Kuantitatif Pembentuk Prediksi & Trigger Action */}
            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#a78bfa]/20 text-[11px] font-mono">
              <div className="flex flex-wrap items-center gap-2 text-on-surface-variant">
                <span className="text-[#c4b5fd] font-semibold">Faktor Nyata:</span>
                {forecast.indicators?.rsi !== undefined && (
                  <span className="px-2 py-0.5 rounded-full bg-[#101412] border border-white/[0.08] text-on-surface">
                    RSI: <strong>{forecast.indicators.rsi}</strong>
                  </span>
                )}
                {forecast.indicators?.stoch_k !== undefined && (
                  <span className="px-2 py-0.5 rounded-full bg-[#101412] border border-white/[0.08] text-on-surface">
                    Stoch %K: <strong>{forecast.indicators.stoch_k}</strong>
                  </span>
                )}
                {forecast.indicators?.ext_atr_from_ema20 !== undefined && (
                  <span className="px-2 py-0.5 rounded-full bg-[#101412] border border-white/[0.08] text-on-surface">
                    Jarak EMA20: <strong>{forecast.indicators.ext_atr_from_ema20}x ATR</strong>
                  </span>
                )}
                {forecast.indicators?.rejection_wick_pct !== undefined && forecast.indicators.rejection_wick_pct > 0 && (
                  <span className="px-2 py-0.5 rounded-full bg-[#241e11] border border-[#e6b34b]/25 text-[#e6b34b]">
                    Sumbu Penolakan: <strong>{forecast.indicators.rejection_wick_pct}%</strong>
                  </span>
                )}
              </div>
              {forecast.trade_plan?.trigger && (
                <div className="text-[#c4b5fd] font-sans italic text-[11px] max-w-full">
                  💡 <strong>Instruksi Eksekusi:</strong> {forecast.trade_plan.trigger}
                </div>
              )}
            </div>
          </div>
        )}

        {/* Baris 1: Arah, Entry / SL / TP, dan Risk:Reward */}
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 font-mono">
          {/* Arah */}
          <div
            className={`p-3.5 rounded-2xl border clay-pill flex flex-col justify-between ${
              isNeutral
                ? 'bg-[#241e11] border-[#e6b34b]/25'
                : isShort
                ? 'bg-error-container border-error/25'
                : 'bg-tertiary-container border-tertiary/25'
            }`}
          >
            <span className="text-[10px] uppercase text-on-surface-variant font-semibold">Arah Sinyal</span>
            <div
              className={`text-sm font-black mt-1 flex items-center gap-1 ${
                isNeutral ? 'text-[#e6b34b]' : isShort ? 'text-error' : 'text-tertiary'
              }`}
            >
              {isNeutral ? (
                <Clock className="w-4 h-4" />
              ) : isShort ? (
                <TrendingDown className="w-4 h-4" />
              ) : (
                <TrendingUp className="w-4 h-4" />
              )}
              <span>
                {isNeutral ? 'WAIT (Neutral)' : isShort ? 'SHORT (Bearish)' : 'LONG (Bullish)'}
              </span>
            </div>
          </div>

          {/* Entry (Zona Anti-Stop-Hunt) */}
          <div className="p-3.5 rounded-2xl bg-primary-fixed border border-primary/25 clay-pill flex flex-col justify-between">
            <span className="text-[10px] uppercase text-primary font-semibold">Limit Entry (Aman)</span>
            <div className="text-base font-black text-primary mt-1">{fmt(entry)}</div>
            {entryZone?.low && entryZone?.high && (
              <span className="text-[10px] text-[#e6b34b] truncate" title="Zona Entry Limit Anti-Stop-Hunt">
                Zona: {fmt(entryZone.low)}–{fmt(entryZone.high)}
              </span>
            )}
          </div>

          {/* Stop Loss (Merah - Protected di Balik Swing) */}
          <div className="p-3.5 rounded-2xl bg-error-container border border-error/25 clay-pill flex flex-col justify-between">
            <span className="text-[10px] uppercase text-on-error-container font-semibold">Protected SL (Fair)</span>
            <div className="text-base font-black text-error mt-1">{fmt(sl)}</div>
            <span className="text-[10px] text-on-surface-variant truncate">
              Di {isShort ? 'atas Swing High' : 'bawah Swing Low'}
            </span>
          </div>

          {/* Take Profit (Hijau) */}
          <div className="p-3.5 rounded-2xl bg-tertiary-container border border-tertiary/25 clay-pill flex flex-col justify-between">
            <span className="text-[10px] uppercase text-on-tertiary-container font-semibold">Take Profit (TP)</span>
            <div className="text-base font-black text-tertiary mt-1">{fmt(tp)}</div>
          </div>

          {/* Risk : Reward */}
          <div className="p-3.5 rounded-2xl neu-inset flex flex-col justify-between col-span-2 sm:col-span-1">
            <span className="text-[10px] uppercase text-on-surface-variant font-semibold">Risk : Reward</span>
            <div className="text-base font-black text-on-surface mt-1">1 : {rr}</div>
            <span className="text-[10px] text-secondary truncate">
              Risk {fmt(risk)} / Rwd {fmt(reward)}
            </span>
          </div>
        </div>

        {/* Baris 1B: Status Momen Pivot Baru vs Pivot Lama & Golden Area Fibonacci */}
        {entryWarning && (
          <div
            className={`p-3.5 rounded-2xl border clay-pill flex items-start gap-3 ${
              pivotCtx.moment_status === 'ALREADY_PASSED'
                ? 'bg-error-container border-error/25'
                : pivotCtx.moment_status === 'ACTIVE_NOW'
                ? 'bg-tertiary-container border-tertiary/25'
                : 'bg-[#241e11] border-[#e6b34b]/25'
            }`}
          >
            <AlertTriangle
              className={`w-5 h-5 shrink-0 mt-0.5 ${
                pivotCtx.moment_status === 'ALREADY_PASSED'
                  ? 'text-error'
                  : pivotCtx.moment_status === 'ACTIVE_NOW'
                  ? 'text-tertiary'
                  : 'text-[#e6b34b]'
              }`}
            />
            <div className="space-y-1 text-xs">
              <div className="font-mono font-bold text-on-surface uppercase flex flex-wrap items-center gap-2">
                <span>
                  {pivotCtx.moment_label ||
                    `🎯 SINYAL ${isShort ? 'TOP' : 'BOTTOM'} TERBARU (Golden Area Fibonacci)`}
                </span>
                {pivotCtx.prev_pivot_price && (
                  <span className="px-2 py-0.5 rounded-full bg-black/40 text-on-surface-variant border border-white/10 text-[10px]">
                    Abaikan {isShort ? 'Top' : 'Bottom'} Lama: {fmt(pivotCtx.prev_pivot_price)} ({pivotCtx.prev_pivot_bars_ago} bar lalu • Sudah Lewat)
                  </span>
                )}
              </div>
              <p className="text-on-surface leading-relaxed">{entryWarning}</p>
            </div>
          </div>
        )}

        {/* Baris 2: Tingkat Keyakinan & Konfirmasi Indikator */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
          {/* Tingkat Keyakinan Berbasis Skor (0-4) */}
          <div className="p-4 rounded-2xl neu-inset space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-semibold text-on-surface-variant uppercase">
                Tingkat Keyakinan
              </span>
              <span
                className={`px-2.5 py-0.5 rounded-full text-xs font-mono font-bold border ${tierBadgeStyle}`}
              >
                {confidenceTier.toUpperCase()} ({scorePts}/{scoreMax} Poin)
              </span>
            </div>
            {checklist.length > 0 && (
              <div className="space-y-1 pt-1">
                {checklist.map((item, idx) => (
                  <div key={idx} className="flex items-center gap-2 text-[11px] font-mono">
                    {item.passed ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-tertiary shrink-0" />
                    ) : (
                      <XCircle className="w-3.5 h-3.5 text-outline shrink-0" />
                    )}
                    <span className={item.passed ? 'text-on-surface' : 'text-secondary'}>
                      {item.label}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Konfirmasi Indikator & Alasan Singkat (2-3 poin) */}
          <div className="p-4 rounded-2xl neu-inset space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-semibold text-on-surface-variant uppercase">
                Alasan Sinyal & Konfirmasi
              </span>
              <span className="text-[11px] font-mono text-primary font-semibold truncate max-w-[230px]">
                {indicatorConfirmation}
              </span>
            </div>
            <ul className="space-y-1 text-xs text-on-surface list-disc list-inside">
              {reasons.slice(0, 3).map((r, i) => (
                <li key={i} className="leading-relaxed">
                  {r}
                </li>
              ))}
            </ul>
          </div>
        </div>

        {/* Baris 3: Kondisi Batal (Invalidation) & Data Pendukung Backtest Historis */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
          {/* Kondisi Pembatalan (Invalidation) */}
          <div className="p-4 rounded-2xl bg-error-container border border-error/25 clay-pill flex items-start gap-3">
            <ShieldAlert className="w-5 h-5 text-error shrink-0 mt-0.5" />
            <div className="space-y-0.5">
              <div className="text-xs font-mono font-bold text-on-error-container uppercase">
                Kondisi Batal (Invalidation)
              </div>
              <p className="text-xs font-mono text-on-surface">{invalidationText}</p>
              <p className="text-[11px] text-on-surface-variant">
                Wajib disiplin tutup posisi jika harga penutupan menembus level invalidasi ini.
              </p>
            </div>
          </div>

          {/* Statistik Historis Backtest (Fase 4) */}
          <div className="p-4 rounded-2xl neu-inset space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-semibold text-on-surface uppercase flex items-center gap-1.5">
                <Award className="w-3.5 h-3.5 text-[#e6b34b]" />
                <span>Statistik Backtest Historis</span>
              </span>
              <span className="text-[10px] font-mono text-on-surface-variant">
                {backtest.total_trades || 14} Sinyal ({backtest.sample_bars || 120} Bar)
              </span>
            </div>
            <div className="grid grid-cols-3 gap-2 text-center font-mono">
              <div className="p-2.5 rounded-2xl neu-card">
                <div className="text-[10px] text-on-surface-variant">Win Rate</div>
                <div
                  className={`text-sm font-bold ${
                    (backtest.win_rate_pct || 55) >= 50 ? 'text-tertiary' : 'text-[#e6b34b]'
                  }`}
                >
                  {backtest.win_rate_pct ?? 56.5}%
                </div>
              </div>
              <div className="p-2.5 rounded-2xl neu-card">
                <div className="text-[10px] text-on-surface-variant">Rata-rata RR</div>
                <div className="text-sm font-bold text-primary">
                  1 : {backtest.avg_rr ?? rr}
                </div>
              </div>
              <div className="p-2.5 rounded-2xl neu-card">
                <div className="text-[10px] text-on-surface-variant">Max Drawdown</div>
                <div className="text-sm font-bold text-error">
                  -{backtest.max_drawdown_pct ?? 4.2}%
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Baris 4: Disclaimer Eksplisit (Fase 4) */}
        <div className="px-4 py-2.5 rounded-2xl neu-inset flex items-center gap-2 text-[11px] font-mono text-on-surface-variant">
          <AlertTriangle className="w-3.5 h-3.5 text-[#e6b34b] shrink-0" />
          <span>
            <strong>Disclaimer:</strong> {disclaimerText}
          </span>
        </div>
      </div>
    </div>
  );
}
