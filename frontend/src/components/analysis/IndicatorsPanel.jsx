import React from 'react';
import { Layers, Zap } from 'lucide-react';

export default function IndicatorsPanel({ technicalData = {} }) {
  const {
    rsi = 50,
    atr = 0,
    macd = {},
    pattern = 'Analyzing',
    type = 'Neutral',
    confidence = 50,
    candlestick_patterns = [],
    volume_anomaly = false,
    stochastic = null,
    fibonacci = null,
    targets = [],
    confluence = null,
    tp_sl = null,
  } = technicalData;

  const isBullish = type.includes('Bullish');
  const isBearish = type.includes('Bearish');

  const rsiStatus = rsi < 30 ? 'Oversold (Rebound Potential)' : rsi > 70 ? 'Overbought (Pullback Risk)' : 'Neutral Momentum';
  const rsiColor = rsi < 30 ? 'text-tertiary' : rsi > 70 ? 'text-error' : 'text-primary';

  const stochColor = !stochastic
    ? 'text-on-surface'
    : stochastic.zone === 'Oversold'
    ? 'text-tertiary'
    : stochastic.zone === 'Overbought'
    ? 'text-error'
    : 'text-primary';

  const fmt = (v) => {
    const n = Number(v);
    if (!isFinite(n)) return '-';
    const dec = Math.abs(n) < 10 ? 4 : 2;
    return n.toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec });
  };
  const isShort = tp_sl?.direction === 'SHORT';
  const FIB_DOT = {
    '0': 'bg-white/35',
    '0.5': 'bg-white/50',
    '0.618': 'bg-[#e6b34b]',
    '1': 'bg-white/35',
    '1.272': 'bg-white/50',
    '1.618': 'bg-white/50',
  };

  return (
    <div className="space-y-4 font-body">
      {/* Pattern Badge & Confidence */}
      <div className="p-5 rounded-3xl clay-card space-y-3">
        <div className="flex items-center justify-between">
          <span className="text-xs font-mono font-semibold text-on-surface-variant uppercase tracking-wider flex items-center space-x-1.5">
            <Layers className="w-4 h-4 text-primary" />
            <span>Layer 1: Chart Pattern Geometry</span>
          </span>
          <span className="text-xs font-mono text-secondary">SciPy Peak Fit</span>
        </div>

        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-lg font-headline font-bold text-on-surface">{pattern}</h3>
            <span
              className={`inline-block mt-1.5 px-3 py-0.5 rounded-full text-xs font-mono font-bold uppercase tracking-wider border clay-pill ${
                isBullish
                  ? 'bg-tertiary-container text-on-tertiary-container border-tertiary/25'
                  : isBearish
                  ? 'bg-error-container text-on-error-container border-error/25'
                  : 'neu-inset text-on-surface-variant border-white/[0.08]'
              }`}
            >
              {type} Signal
            </span>
          </div>

          <div className="text-right">
            <div className="text-2xl font-mono font-bold text-primary">{confidence}%</div>
            <div className="text-[11px] text-on-surface-variant font-mono">Confidence Level</div>
          </div>
        </div>
      </div>

      {/* Technical Grid (RSI, ATR, MACD, Volume, Stochastic) */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3.5 font-mono">
        {/* RSI */}
        <div className="p-4 rounded-3xl clay-card space-y-1">
          <div className="text-xs text-on-surface-variant">RSI (14)</div>
          <div className={`text-xl font-bold ${rsiColor}`}>{rsi}</div>
          <div className="text-[10px] text-secondary truncate">{rsiStatus}</div>
        </div>

        {/* ATR */}
        <div className="p-4 rounded-3xl clay-card space-y-1">
          <div className="text-xs text-on-surface-variant">ATR Volatility (14)</div>
          <div className="text-xl font-bold text-primary">{atr}</div>
          <div className="text-[10px] text-secondary">Dynamic Risk Band</div>
        </div>

        {/* MACD */}
        <div className="p-4 rounded-3xl clay-card space-y-1">
          <div className="text-xs text-on-surface-variant">MACD Histogram</div>
          <div
            className={`text-xl font-bold ${
              macd.histogram >= 0 ? 'text-tertiary' : 'text-error'
            }`}
          >
            {macd.histogram !== undefined ? (macd.histogram > 0 ? `+${macd.histogram}` : macd.histogram) : '0.00'}
          </div>
          <div className="text-[10px] text-secondary truncate">
            Sig: {macd.signal ?? '0'}
          </div>
        </div>

        {/* Volume Anomaly */}
        <div className="p-4 rounded-3xl clay-card space-y-1">
          <div className="text-xs text-on-surface-variant">Volume Breakout</div>
          <div className="text-xl font-bold">
            {volume_anomaly ? (
              <span className="text-[#e6b34b] flex items-center space-x-1">
                <Zap className="w-4 h-4 fill-[#e6b34b]" />
                <span>&gt;1.5x Surge</span>
              </span>
            ) : (
              <span className="text-on-surface">Normal</span>
            )}
          </div>
          <div className="text-[10px] text-secondary">vs 20-Day SMA</div>
        </div>

        {/* Stochastic */}
        <div className="p-4 rounded-3xl clay-card space-y-1">
          <div className="flex items-center justify-between text-xs text-on-surface-variant">
            <span>Stoch ({stochastic?.settings || '14 3 3'})</span>
            <span className="text-[9px] px-1.5 py-0.2 rounded-full neu-inset text-secondary">
              {stochastic?.k_length || 14}/{stochastic?.k_smoothing || 3}/{stochastic?.d_smoothing || 3}
            </span>
          </div>
          <div className={`text-xl font-bold ${stochColor}`}>
            {stochastic ? (
              <>
                <span className="text-[#38bdf8]" title="%K (Length 14, Smoothing 3)">{stochastic.k}</span>
                <span className="text-xs text-on-surface-variant font-medium"> / </span>
                <span className="text-[#e6b34b] text-base" title="%D (Smoothing 3)">{stochastic.d}</span>
              </>
            ) : (
              '-'
            )}
          </div>
          <div className="text-[10px] text-secondary truncate" title="%K Length: 14 | %K Smoothing: 3 | %D Smoothing: 3">
            {stochastic ? `${stochastic.zone}${stochastic.cross ? ` · ${stochastic.cross}` : ''}` : '%K (14,3) / %D (3)'}
          </div>
        </div>
      </div>

      {/* Target Zones + Fibonacci */}
      {(targets?.length > 0 || fibonacci?.levels) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Technical Targets */}
          <div className="p-5 rounded-3xl clay-card space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-semibold text-on-surface-variant uppercase tracking-wider">
                🎯 Target Teknikal ({isShort ? 'Short' : 'Long'})
              </span>
              <span className="text-[10px] font-mono text-secondary">Fibo + S/R Konfluensi</span>
            </div>
            {targets?.length ? (
              targets.map((t) => (
                <div key={t.label} className="p-3 rounded-2xl neu-inset text-xs font-mono">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-2">
                      <span className="px-2 py-0.5 rounded-full bg-tertiary-container text-on-tertiary-container border border-tertiary/25 font-bold clay-pill">{t.label}</span>
                      <strong className="text-on-surface">{fmt(t.price)}</strong>
                    </span>
                    <span className={t.distance_pct >= 0 ? 'text-tertiary font-semibold' : 'text-error font-semibold'}>
                      {t.distance_pct >= 0 ? '+' : ''}
                      {t.distance_pct}%
                    </span>
                  </div>
                  <div className="mt-1.5 flex items-center justify-between gap-2">
                    <span className="text-[10px] text-on-surface-variant truncate">{t.sources.join(' · ')}</span>
                    <span className="text-[10px] text-secondary shrink-0">Kekuatan {t.strength}%</span>
                  </div>
                  <div className="mt-1.5 h-1.5 rounded-full bg-[#161b18] border border-white/[0.05] overflow-hidden">
                    <div className="h-full rounded-full bg-tertiary" style={{ width: `${t.strength}%` }} />
                  </div>
                </div>
              ))
            ) : (
              <p className="text-[11px] text-on-surface-variant">Belum ada level target signifikan searah posisi.</p>
            )}
          </div>

          {/* Fibonacci */}
          {fibonacci?.levels && (
            <div className="p-5 rounded-3xl clay-card space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-mono font-semibold text-on-surface-variant uppercase tracking-wider">
                  Fibonacci Retracement
                </span>
                <span
                  className={`px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold border clay-pill ${
                    fibonacci.trend === 'up'
                      ? 'bg-tertiary-container text-on-tertiary-container border-tertiary/25'
                      : 'bg-error-container text-on-error-container border-error/25'
                  }`}
                >
                  {fibonacci.trend === 'up' ? 'Swing Low → High' : 'Swing High → Low'}
                </span>
              </div>
              <div className="space-y-1 text-xs font-mono">
                {[...fibonacci.levels, ...(fibonacci.extensions || []).map((e) => ({ ...e, ext: true }))]
                  .sort((a, b) => b.price - a.price)
                  .map((lv) => (
                    <div
                      key={`${lv.ext ? 'e' : 'r'}-${lv.label}`}
                      className={`flex items-center justify-between px-2.5 py-1.5 rounded-xl ${
                        lv.label === '0.618' || lv.label === '0.5' ? 'bg-[#241e11] border border-[#e6b34b]/25' : ''
                      }`}
                    >
                      <span className="flex items-center gap-2 text-on-surface-variant">
                        <span className={`w-2 h-2 rounded-full ${FIB_DOT[lv.label] || 'bg-white/35'}`} />
                        {lv.ext ? `Ext ${lv.label}` : lv.label}
                        {lv.label === '0.618' && !lv.ext && <span className="text-[9px] text-[#e6b34b] font-bold">GOLDEN</span>}
                      </span>
                      <strong className="text-on-surface">{fmt(lv.price)}</strong>
                    </div>
                  ))}
              </div>
              <div className="pt-2 border-t border-outline-variant/60 text-[11px] font-mono text-on-surface-variant space-y-0.5">
                <div>
                  Golden Pocket: <span className="text-[#e6b34b] font-semibold">{fmt(fibonacci.golden_pocket?.bottom)} – {fmt(fibonacci.golden_pocket?.top)}</span>
                </div>
                <div>
                  Posisi harga: <span className="text-on-surface font-semibold">{fibonacci.position}</span> ({(fibonacci.retracement * 100).toFixed(1)}%)
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Multi-Indicator Confluence */}
      {confluence?.signals && (
        <div className="p-5 rounded-3xl clay-card space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono font-semibold text-on-surface-variant uppercase tracking-wider">
              Konfluensi Multi-Indikator
            </span>
            <span className="text-xs font-mono">
              <span
                className={`font-bold ${
                  confluence.score > 0 ? 'text-tertiary' : confluence.score < 0 ? 'text-error' : 'text-on-surface'
                }`}
              >
                {confluence.verdict} ({confluence.score > 0 ? '+' : ''}
                {confluence.score})
              </span>
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {confluence.signals.map((s) => (
              <div
                key={s.name}
                className="flex items-center justify-between gap-2 px-3 py-2 rounded-2xl neu-inset text-[11px] font-mono"
              >
                <div className="min-w-0">
                  <div className="text-on-surface font-semibold">{s.name}</div>
                  <div className="text-on-surface-variant truncate">{s.detail}</div>
                </div>
                <span
                  className={`px-2 py-0.5 rounded-full text-[10px] font-bold shrink-0 border clay-pill ${
                    s.vote > 0
                      ? 'bg-tertiary-container text-on-tertiary-container border-tertiary/25'
                      : s.vote < 0
                      ? 'bg-error-container text-on-error-container border-error/25'
                      : 'bg-surface-container-highest text-on-surface-variant border-white/[0.06]'
                  }`}
                >
                  {s.vote > 0 ? 'BULL' : s.vote < 0 ? 'BEAR' : 'NETRAL'}
                </span>
              </div>
            ))}
          </div>
          <div className="text-[11px] font-mono text-on-surface-variant">
            Kesesuaian dengan posisi {isShort ? 'SHORT' : 'LONG'}:{' '}
            <strong className={confluence.alignment_pct >= 50 ? 'text-tertiary' : 'text-[#e6b34b]'}>
              {confluence.agree_count}/{confluence.total} indikator ({confluence.alignment_pct}%)
            </strong>
            {confluence.alignment_pct < 50 && ' — setup lemah, tunggu konfirmasi tambahan.'}
          </div>
        </div>
      )}

      {/* Candlestick Patterns Detected */}
      {candlestick_patterns.length > 0 && (
        <div className="p-5 rounded-3xl clay-card space-y-2.5">
          <span className="text-xs font-mono font-semibold text-on-surface-variant uppercase tracking-wider">
            Candlestick Formations
          </span>
          <div className="space-y-2">
            {candlestick_patterns.map((cp, idx) => (
              <div
                key={idx}
                className="flex items-start justify-between p-3 rounded-2xl neu-inset text-xs"
              >
                <div>
                  <span className="font-bold text-on-surface font-mono">{cp.name}</span>
                  <p className="text-[11px] text-on-surface-variant mt-0.5">{cp.desc}</p>
                </div>
                <span
                  className={`px-2.5 py-0.5 rounded-full text-[10px] font-mono font-semibold uppercase border clay-pill ${
                    cp.bias === 'Bullish'
                      ? 'bg-tertiary-container text-on-tertiary-container border-tertiary/25'
                      : cp.bias === 'Bearish'
                      ? 'bg-error-container text-on-error-container border-error/25'
                      : 'bg-surface-container-highest text-on-surface-variant border-white/[0.08]'
                  }`}
                >
                  {cp.bias}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
