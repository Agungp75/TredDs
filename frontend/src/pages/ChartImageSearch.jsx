import React, { useState, useRef, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Upload,
  Image as ImageIcon,
  Search,
  Trash2,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  TrendingDown,
  Minus,
  Crop,
  Maximize2,
  ArrowRight,
  CheckCircle2,
  ClipboardPaste,
  X,
  EyeOff,
} from 'lucide-react';
import { api } from '../services/api';
import { useMarket } from '../context/MarketContext';
import { useAI } from '../context/AIContext';
import PatternMatchLargeChart from '../components/charts/PatternMatchLargeChart';
import { formatCurrency } from '../utils/formatters';

const TIMEFRAMES = [
  { key: 'auto', label: '⚡ Auto (15m / 1h / 4h)' },
  { key: '1m', label: '1m' },
  { key: '5m', label: '5m' },
  { key: '15m', label: '15m' },
  { key: '30m', label: '30m' },
  { key: '1h', label: '1h' },
  { key: '4h', label: '4h' },
  { key: '1d', label: '1d' },
];

/**
 * Mini Canvas Overlay untuk setiap kartu hasil pencocokan grafik TradingView.
 * Menampilkan Candlestick live + Garis Kuning pola hasil ekstraksi gambar user + Proyeksi.
 */
function MatchedChartMiniCanvas({ item, probeValues = [] }) {
  const containerRef = useRef(null);
  const canvasRef = useRef(null);

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;

    const rect = container.getBoundingClientRect();
    const W = rect.width || 340;
    const H = rect.height || 170;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(W * dpr);
    canvas.height = Math.round(H * dpr);

    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const bgGrad = ctx.createLinearGradient(0, 0, 0, H);
    bgGrad.addColorStop(0, '#0e1311');
    bgGrad.addColorStop(1, '#070908');
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, W, H);

    const candles = Array.isArray(item?.candles) && item.candles.length >= 2 ? item.candles : [];
    if (candles.length < 2) return;

    const N = candles.length;
    const lastClose = candles[N - 1].close;
    const fwdPrices = Array.isArray(item.forward_prices) && item.forward_prices.length > 0 ? item.forward_prices : [];
    const M = fwdPrices.length;
    const totalSlots = N + M;

    const lows = candles.map((c) => c.low);
    const highs = candles.map((c) => c.high);
    const cMin = Math.min(...lows);
    const cMax = Math.max(...highs);
    const fMin = M > 0 ? Math.min(...fwdPrices) : cMin;
    const fMax = M > 0 ? Math.max(...fwdPrices) : cMax;
    const gMin = Math.min(cMin, fMin);
    const gMax = Math.max(cMax, fMax);
    const span = gMax - gMin || 1;
    const minY = gMin - span * 0.12;
    const maxY = gMax + span * 0.12;

    const padX = 8;
    const padTop = 10;
    const padBot = 10;
    const innerW = Math.max(10, W - padX * 2);
    const innerH = Math.max(10, H - padTop - padBot);
    const toY = (p) => padTop + innerH - ((p - minY) / (maxY - minY)) * innerH;
    const stepX = innerW / totalSlots;

    // Grid halus
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.04)';
    ctx.lineWidth = 0.6;
    for (let i = 1; i <= 3; i++) {
      const gy = padTop + (innerH / 4) * i;
      ctx.beginPath();
      ctx.moveTo(padX, gy);
      ctx.lineTo(padX + innerW, gy);
      ctx.stroke();
    }

    // Candlesticks pasar aktual
    const candleW = Math.max(1.5, Math.min(6, stepX * 0.72));
    candles.forEach((c, i) => {
      const cx = padX + (i + 0.5) * stepX;
      const isBull = c.close >= c.open;
      const col = isBull ? '#4ade80' : '#f05a66';
      ctx.strokeStyle = col;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(cx, toY(c.high));
      ctx.lineTo(cx, toY(c.low));
      ctx.stroke();

      const yOpen = toY(c.open);
      const yClose = toY(c.close);
      ctx.fillStyle = col;
      ctx.fillRect(cx - candleW / 2, Math.min(yOpen, yClose), candleW, Math.max(1.5, Math.abs(yClose - yOpen)));
    });

    // Kurva Acid-Lime: Pola yang diekstrak dari gambar TradingView user
    const activeProbe =
      Array.isArray(probeValues) && probeValues.length > 1
        ? probeValues
        : item.probe_values || [];

    if (activeProbe.length > 1) {
      ctx.save();
      ctx.strokeStyle = '#bafa1e';
      ctx.lineWidth = 2.4;
      ctx.shadowColor = 'rgba(186, 250, 30, 0.65)';
      ctx.shadowBlur = 7;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      ctx.beginPath();
      activeProbe.forEach((pv, k) => {
        const u = k / (activeProbe.length - 1);
        const px = padX + (u * (N - 1) + 0.5) * stepX;
        const mappedP = cMin + pv * (cMax - cMin);
        const py = toY(mappedP);
        if (k === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      ctx.stroke();
      ctx.restore();
    }

    // Garis proyeksi masa depan
    if (M > 0) {
      const startX = padX + (N - 1 + 0.5) * stepX;
      const startY = toY(lastClose);
      const isBullFwd = fwdPrices[M - 1] >= lastClose;
      const fwdColor = isBullFwd ? '#4ade80' : '#f05a66';

      ctx.save();
      ctx.setLineDash([4, 3]);
      ctx.strokeStyle = fwdColor;
      ctx.lineWidth = 1.7;
      ctx.beginPath();
      ctx.moveTo(startX, startY);
      fwdPrices.forEach((fp, j) => {
        ctx.lineTo(padX + (N + j + 0.5) * stepX, toY(fp));
      });
      ctx.stroke();
      ctx.restore();
    }
  }, [item, probeValues]);

  useEffect(() => {
    draw();
    window.addEventListener('resize', draw);
    return () => window.removeEventListener('resize', draw);
  }, [draw]);

  return (
    <div
      ref={containerRef}
      className="w-full relative rounded-xl overflow-hidden neu-inset"
      style={{ height: '170px', background: '#090c0b' }}
    >
      <canvas ref={canvasRef} className="w-full h-full block" />
    </div>
  );
}

export default function ChartImageSearch() {
  const navigate = useNavigate();
  const { marketType } = useMarket();
  const { aiConfig, isConfigured } = useAI();

  const fileInputRef = useRef(null);
  const previewImgRef = useRef(null);

  // Ephemeral in-memory image state (NEVER persisted to storage)
  const [imageFile, setImageFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [imageDisposedAfterScan, setImageDisposedAfterScan] = useState(false);
  const [autoRemoveImageAfterScan, setAutoRemoveImageAfterScan] = useState(false);

  // Optional manual crop rectangle (normalized 0..1)
  const [cropBox, setCropBox] = useState(null);
  const [isDraggingCrop, setIsDraggingCrop] = useState(false);
  const cropStartRef = useRef(null);
  const [isDragOver, setIsDragOver] = useState(false);

  // Search controls
  const [timeframe, setTimeframe] = useState('auto');
  const [userNote, setUserNote] = useState('');
  const [isSearching, setIsSearching] = useState(false);
  const [searchError, setSearchError] = useState(null);
  const [searchResponse, setSearchResponse] = useState(null);
  const [selectedMatchForModal, setSelectedMatchForModal] = useState(null);

  // Helper: Lepaskan memori Object URL lama secara instan
  const revokePreviewUrl = useCallback((url) => {
    if (url) {
      try {
        URL.revokeObjectURL(url);
      } catch {
        // ignore
      }
    }
  }, []);

  // Cleanup otomatis saat keluar dari halaman
  useEffect(() => {
    return () => {
      if (previewUrl) {
        revokePreviewUrl(previewUrl);
      }
    };
  }, [previewUrl, revokePreviewUrl]);

  // Terima file baru (otomatis hapus/timpa gambar sebelumnya dari memori)
  const acceptNewImageFile = useCallback(
    (file) => {
      if (!file) return;
      if (!file.type || !file.type.startsWith('image/')) {
        setSearchError('File harus berupa gambar screenshot (PNG, JPG, JPEG, atau WEBP).');
        return;
      }
      if (file.size > 10 * 1024 * 1024) {
        setSearchError('Ukuran gambar terlalu besar (maksimal 10 MB).');
        return;
      }

      // Hapus gambar sebelumnya dari memori terlebih dahulu
      if (previewUrl) revokePreviewUrl(previewUrl);

      const newUrl = URL.createObjectURL(file);
      setImageFile(file);
      setPreviewUrl(newUrl);
      setImageDisposedAfterScan(false);
      setCropBox(null);
      setSearchError(null);
      setSearchResponse(null);
    },
    [previewUrl, revokePreviewUrl]
  );

  // Hapus Pencarian / Ganti Gambar -> Menghilangkan gambar & hasil otomatis dari memori
  const handleClearOrReset = useCallback(() => {
    if (previewUrl) revokePreviewUrl(previewUrl);
    setImageFile(null);
    setPreviewUrl(null);
    setImageDisposedAfterScan(false);
    setCropBox(null);
    setSearchResponse(null);
    setSearchError(null);
    setSelectedMatchForModal(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  }, [previewUrl, revokePreviewUrl]);

  // Buka dialog ganti gambar langsung
  const handleReplaceImageClick = () => {
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
      fileInputRef.current.click();
    }
  };

  // Global Paste (Ctrl+V) langsung dari TradingView snapshot / Snipping Tool
  useEffect(() => {
    const handlePaste = (e) => {
      const items = e.clipboardData?.items;
      if (!items) return;
      for (let i = 0; i < items.length; i++) {
        if (items[i].type.startsWith('image/')) {
          const blob = items[i].getAsFile();
          if (blob) {
            e.preventDefault();
            acceptNewImageFile(blob);
            break;
          }
        }
      }
    };
    window.addEventListener('paste', handlePaste);
    return () => window.removeEventListener('paste', handlePaste);
  }, [acceptNewImageFile]);

  // Interaksi Drag-to-Crop opsional di atas gambar preview
  const getRelCoords = (e) => {
    const imgEl = previewImgRef.current;
    if (!imgEl) return { x: 0, y: 0 };
    const rect = imgEl.getBoundingClientRect();
    return {
      x: Math.max(0, Math.min(1, (e.clientX - rect.left) / (rect.width || 1))),
      y: Math.max(0, Math.min(1, (e.clientY - rect.top) / (rect.height || 1))),
    };
  };

  const handleCropMouseDown = (e) => {
    if (isSearching) return;
    e.preventDefault();
    const pt = getRelCoords(e);
    cropStartRef.current = pt;
    setIsDraggingCrop(true);
    setCropBox({ x: pt.x, y: pt.y, w: 0, h: 0 });
  };

  const handleCropMouseMove = (e) => {
    if (!isDraggingCrop || !cropStartRef.current) return;
    e.preventDefault();
    const cur = getRelCoords(e);
    const sx = cropStartRef.current.x;
    const sy = cropStartRef.current.y;
    setCropBox({
      x: Math.min(sx, cur.x),
      y: Math.min(sy, cur.y),
      w: Math.abs(cur.x - sx),
      h: Math.abs(cur.y - sy),
    });
  };

  const handleCropMouseUp = () => {
    if (!isDraggingCrop) return;
    setIsDraggingCrop(false);
    setCropBox((prev) => (prev && prev.w > 0.06 && prev.h > 0.06 ? prev : null));
  };

  // Jalankan Pencarian Grafik Serupa & Analisa Mirip
  const handleRunSearch = async () => {
    if (!imageFile || isSearching) return;
    setIsSearching(true);
    setSearchError(null);
    try {
      const data = await api.searchByChartImage({
        file: imageFile,
        timeframe,
        marketType,
        topK: 12,
        userNote,
        cropBox,
        aiConfig: isConfigured ? aiConfig : null,
      });
      setSearchResponse(data);

      // Jika user mengaktifkan opsi otomatis hilangkan gambar segera setelah pencarian selesai
      if (autoRemoveImageAfterScan) {
        if (previewUrl) revokePreviewUrl(previewUrl);
        setPreviewUrl(null);
        setImageFile(null);
        setCropBox(null);
        setImageDisposedAfterScan(true);
        if (fileInputRef.current) fileInputRef.current.value = '';
      }
    } catch (err) {
      console.error('Chart image search failed:', err);
      const detail = err?.response?.data?.detail;
      setSearchError(
        detail ||
          'Gagal menganalisis gambar grafik. Pastikan gambar menampilkan candlestick/grafik TradingView yang jelas atau potong area grafik.'
      );
    } finally {
      setIsSearching(false);
    }
  };

  const handleOpenTerminal = (item) => {
    const activeTf = item.timeframe || (timeframe === 'auto' ? '15m' : timeframe);
    const patName = item.pattern_name || searchResponse?.extracted_analysis?.pattern_name || 'Pola TradingView';
    const payload = {
      patternResult: item,
      probeValues: searchResponse?.probe_values || item.probe_values || [],
      symbol: item.symbol,
      timeframe: activeTf,
    };
    try {
      sessionStorage.setItem('active_pattern_match', JSON.stringify(payload));
    } catch {
      // ignore
    }
    navigate(
      `/analysis/${encodeURIComponent(item.symbol)}?timeframe=${encodeURIComponent(activeTf)}&pattern=${encodeURIComponent(patName)}`,
      { state: payload }
    );
  };

  const extracted = searchResponse?.extracted_analysis || null;
  const results = searchResponse?.results || [];
  const overlayPoints = searchResponse?.overlay_points || [];
  const detectedRoi = searchResponse?.detected_roi || null;
  const aiInsight = searchResponse?.ai_vision_insight || null;

  const biasBadgeStyle = (bias) => {
    if (bias === 'BULLISH') return 'bg-tertiary-container text-on-tertiary-container border-tertiary/30';
    if (bias === 'BEARISH') return 'bg-error-container text-on-error-container border-error/30';
    return 'bg-[#2a2112] text-[#e6b34b] border-[#e6b34b]/30';
  };

  return (
    <div className="max-w-[1720px] mx-auto space-y-5 font-body">
      {/* 1. COMPACT WORKSPACE HEADER */}
      <section className="rounded-2xl clay-card px-5 py-4 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono">
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-primary-fixed border border-primary/30 text-primary font-semibold">
              <Sparkles className="w-3 h-3" />
              <span>TRADINGVIEW CV</span>
            </span>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-tertiary-container border border-tertiary/30 text-on-tertiary-container font-semibold">
              <ShieldCheck className="w-3 h-3" />
              <span>ZERO-SAVE • RAM ONLY</span>
            </span>
            <span className="px-2 py-0.5 rounded neu-inset text-on-surface-variant">
              Mode: <strong className="text-primary uppercase">{marketType}</strong>
            </span>
          </div>

          <h1 className="text-2xl sm:text-3xl font-headline font-extrabold tracking-tight">
            <span className="text-on-surface">Visual Chart </span>
            <span className="text-primary">Match</span>
            <span className="text-secondary">.</span>
          </h1>
        </div>

        {(previewUrl || searchResponse) && (
          <div className="flex flex-wrap items-center gap-2.5 shrink-0 font-mono text-xs">
            <button
              type="button"
              onClick={handleReplaceImageClick}
              disabled={isSearching}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg neu-btn text-on-surface font-semibold cursor-pointer"
            >
              <RefreshCw className="w-4 h-4 text-primary" />
              <span>Ganti Gambar</span>
            </button>
            <button
              type="button"
              onClick={handleClearOrReset}
              disabled={isSearching}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-error-container text-on-error-container border border-error/35 font-semibold transition-all hover:opacity-90 cursor-pointer"
            >
              <Trash2 className="w-4 h-4" />
              <span>Reset</span>
            </button>
          </div>
        )}
      </section>

      <input
        ref={fileInputRef}
        type="file"
        accept="image/png,image/jpeg,image/webp,image/bmp"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) acceptNewImageFile(f);
        }}
      />

      {/* 2. INPUT GAMBAR + PREVIEW + KONTROL */}
      <section className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        <div className="xl:col-span-7 clay-card rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-white/[0.08]">
            <div className="flex items-center gap-2">
              <ImageIcon className="w-4 h-4 text-primary" />
              <h2 className="text-sm font-headline font-bold text-on-surface">
                1. Masukkan Screenshot Analisa TradingView (Sekali Pakai)
              </h2>
            </div>

            {previewUrl && (
              <div className="flex items-center gap-2 font-mono text-[11px]">
                {cropBox && (
                  <button
                    type="button"
                    onClick={() => setCropBox(null)}
                    className="px-2.5 py-1 rounded-lg neu-btn text-[#e6b34b] font-semibold cursor-pointer"
                  >
                    Reset Crop (Auto)
                  </button>
                )}
                <span className="text-on-surface-variant flex items-center gap-1">
                  <Crop className="w-3.5 h-3.5 text-primary" />
                  <span>Seret di gambar untuk fokus area grafik (opsional)</span>
                </span>
              </div>
            )}
          </div>

          {!previewUrl ? (
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragOver(true);
              }}
              onDragLeave={() => setIsDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setIsDragOver(false);
                const f = e.dataTransfer.files?.[0];
                if (f) acceptNewImageFile(f);
              }}
              onClick={() => fileInputRef.current?.click()}
              className={`min-h-[300px] rounded-xl border-2 border-dashed transition-all cursor-pointer flex flex-col items-center justify-center p-8 text-center space-y-3 neu-inset ${
                isDragOver
                  ? 'border-primary bg-primary-fixed/40'
                  : 'border-white/15 hover:border-primary/50'
              }`}
            >
              {imageDisposedAfterScan ? (
                <>
                  <div className="w-14 h-14 rounded-xl bg-tertiary-container border border-tertiary/30 flex items-center justify-center text-tertiary">
                    <EyeOff className="w-7 h-7" />
                  </div>
                  <div className="space-y-1">
                    <p className="text-sm font-headline font-bold text-tertiary">
                      Gambar Otomatis Dihilangkan dari Memori!
                    </p>
                    <p className="text-xs text-on-surface-variant max-w-md">
                      Hasil pencarian grafik serupa &amp; analisa mirip tetap tampil di bawah. Klik di sini atau tekan <kbd className="px-1.5 py-0.5 rounded neu-btn text-on-surface font-mono">Ctrl+V</kbd> jika ingin memasukkan gambar TradingView baru.
                    </p>
                  </div>
                </>
              ) : (
                <>
                  <div className="w-14 h-14 rounded-xl bg-primary-fixed border border-primary/30 flex items-center justify-center text-primary">
                    <Upload className="w-7 h-7" />
                  </div>
                  <div className="space-y-1">
                    <p className="text-sm sm:text-base font-headline font-bold text-on-surface">
                      Seret &amp; Lepas Screenshot TradingView di Sini
                    </p>
                    <p className="text-xs text-on-surface-variant font-mono">
                      Atau klik untuk memilih file (PNG / JPG / WEBP, maks 10 MB)
                    </p>
                  </div>
                  <div className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg neu-btn text-xs font-mono text-primary font-semibold">
                    <ClipboardPaste className="w-3.5 h-3.5" />
                    <span>Tips cepat: Copy snapshot dari TradingView lalu tekan Ctrl+V di halaman ini</span>
                  </div>
                </>
              )}
            </div>
          ) : (
            <div className="space-y-3">
              <div className="relative rounded-xl overflow-hidden neu-inset flex items-center justify-center select-none p-2">
                <div
                  className="relative inline-block max-w-full cursor-crosshair"
                  onMouseDown={handleCropMouseDown}
                  onMouseMove={handleCropMouseMove}
                  onMouseUp={handleCropMouseUp}
                  onMouseLeave={handleCropMouseUp}
                >
                  <img
                    ref={previewImgRef}
                    src={previewUrl}
                    alt="Preview analisa TradingView sementara"
                    draggable={false}
                    className="max-h-[380px] w-auto block object-contain rounded-lg pointer-events-none"
                  />

                  {(detectedRoi || overlayPoints.length > 1) && (
                    <svg
                      viewBox="0 0 100 100"
                      preserveAspectRatio="none"
                      className="absolute inset-0 w-full h-full pointer-events-none"
                    >
                      {detectedRoi && !cropBox && (
                        <rect
                          x={detectedRoi.x * 100}
                          y={detectedRoi.y * 100}
                          width={detectedRoi.w * 100}
                          height={detectedRoi.h * 100}
                          fill="none"
                          stroke="#4ade80"
                          strokeWidth="0.45"
                          strokeDasharray="1.8 1.2"
                          opacity="0.8"
                        />
                      )}
                      {overlayPoints.length > 1 && (
                        <polyline
                          fill="none"
                          stroke="#bafa1e"
                          strokeWidth="0.95"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                          points={overlayPoints.map((p) => `${(p.x * 100).toFixed(2)},${(p.y * 100).toFixed(2)}`).join(' ')}
                        />
                      )}
                    </svg>
                  )}

                  {cropBox && cropBox.w > 0.01 && cropBox.h > 0.01 && (
                    <div
                      className="absolute border-2 border-primary bg-primary/15 pointer-events-none"
                      style={{
                        left: `${cropBox.x * 100}%`,
                        top: `${cropBox.y * 100}%`,
                        width: `${cropBox.w * 100}%`,
                        height: `${cropBox.h * 100}%`,
                      }}
                    >
                      <span className="absolute -top-5 left-0 px-1.5 py-0.5 rounded bg-primary text-[#090c08] text-[9px] font-mono font-bold whitespace-nowrap">
                        Area Fokus Grafik
                      </span>
                    </div>
                  )}
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-on-surface-variant neu-inset px-3.5 py-2.5 rounded-xl">
                <div className="flex items-center gap-2 truncate">
                  <span className="w-2 h-2 rounded-full bg-primary animate-pulse shrink-0" />
                  <span className="truncate">
                    Memori Lokal Sementara: <strong className="text-on-surface">{imageFile?.name || 'Clipboard Screenshot'}</strong>{' '}
                    ({imageFile ? `${(imageFile.size / 1024).toFixed(0)} KB` : ''})
                  </span>
                </div>
                {overlayPoints.length > 1 && (
                  <span className="text-primary font-semibold shrink-0">
                    ● Garis Lime = Kurva Grafik Terbaca
                  </span>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Kanan (5 Kolom) */}
        <div className="xl:col-span-5 clay-card rounded-2xl p-5 flex flex-col justify-between space-y-5">
          <div className="space-y-4">
            <div className="flex items-center gap-2 pb-3 border-b border-white/[0.08]">
              <Search className="w-4 h-4 text-primary" />
              <h2 className="text-sm font-headline font-bold text-on-surface">
                2. Pengaturan Pencarian &amp; Konteks Analisa
              </h2>
            </div>

            <div className="space-y-1.5 font-mono">
              <label className="text-[11px] uppercase text-on-surface-variant font-semibold block">
                Timeframe Pasar Target (MEXC {marketType.toUpperCase()})
              </label>
              <div className="flex flex-wrap gap-2">
                {TIMEFRAMES.map((tf) => (
                  <button
                    key={tf.key}
                    type="button"
                    onClick={() => setTimeframe(tf.key)}
                    className={`px-3 py-1.5 rounded-lg text-xs transition-all cursor-pointer ${
                      timeframe === tf.key
                        ? 'clay-btn-primary text-[#090c08] font-bold'
                        : 'neu-btn text-on-surface-variant hover:text-on-surface'
                    }`}
                  >
                    {tf.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-1.5 font-mono">
              <label className="text-[11px] uppercase text-on-surface-variant font-semibold block">
                Catatan Analisa Anda (Opsional — Mempertajam Pencocokan)
              </label>
              <input
                type="text"
                value={userNote}
                onChange={(e) => setUserNote(e.target.value)}
                placeholder="Contoh: Breakout segitiga naik, Double bottom di support, Short rejection..."
                className="w-full px-3.5 py-2.5 rounded-xl neu-inset text-xs text-on-surface placeholder:text-secondary focus:outline-none focus:border-primary/60"
              />
            </div>

            <label className="flex items-start gap-2.5 p-3.5 rounded-xl neu-inset cursor-pointer select-none">
              <input
                type="checkbox"
                checked={autoRemoveImageAfterScan}
                onChange={(e) => setAutoRemoveImageAfterScan(e.target.checked)}
                className="mt-0.5 accent-primary cursor-pointer"
              />
              <div className="text-xs font-mono">
                <div className="text-on-surface font-semibold">
                  Hapus preview otomatis setelah hasil scan
                </div>
                <div className="text-[11px] text-on-surface-variant mt-0.5">
                  Server selalu memproses di RAM &amp; tidak menyimpan gambar.
                </div>
              </div>
            </label>

            <div className="text-[11px] font-mono px-3.5 py-2.5 rounded-xl neu-inset text-on-surface-variant flex items-center justify-between gap-2">
              <span>Engine Pembaca Grafik:</span>
              <span className="text-primary font-semibold">
                {isConfigured && (aiConfig.provider === 'gemini' || aiConfig.provider === 'openai')
                  ? `OpenCV Quant + ${aiConfig.provider.toUpperCase()} Vision`
                  : 'OpenCV Candlestick & Annotation CV (Lokal)'}
              </span>
            </div>
          </div>

          <div className="space-y-2.5 pt-2">
            <button
              type="button"
              onClick={handleRunSearch}
              disabled={!imageFile || isSearching}
              className="w-full py-3.5 px-4 rounded-xl clay-btn-primary font-mono font-bold text-xs sm:text-sm flex items-center justify-center gap-2 cursor-pointer"
            >
              {isSearching ? (
                <>
                  <span className="w-4 h-4 border-2 border-[#090c08]/40 border-t-[#090c08] rounded-full animate-spin" />
                  <span>Mengekstrak Grafik &amp; Memindai Top-40 Koin MEXC...</span>
                </>
              ) : (
                <>
                  <Search className="w-4 h-4" />
                  <span>Cari Grafik Serupa &amp; Analisa Mirip</span>
                </>
              )}
            </button>

            {(previewUrl || searchResponse) && (
              <button
                type="button"
                onClick={handleClearOrReset}
                disabled={isSearching}
                className="w-full py-2.5 px-4 rounded-xl neu-btn hover:text-error text-on-surface-variant font-mono text-xs font-semibold flex items-center justify-center gap-1.5 cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" />
                <span>Hapus Pencarian / Ganti Gambar</span>
              </button>
            )}
          </div>
        </div>
      </section>

      {searchError && (
        <div className="p-4 rounded-xl bg-error-container border border-error/35 text-on-error-container text-xs font-mono">
          {searchError}
        </div>
      )}

      {/* 3. RINGKASAN ANALISA */}
      {extracted && (
        <section className="clay-card rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-white/[0.08]">
            <div className="flex items-center gap-2.5">
              <Sparkles className="w-5 h-5 text-primary" />
              <div>
                <h3 className="text-base font-headline font-bold text-on-surface">
                  Analisa yang Terbaca dari Gambar TradingView Anda
                </h3>
                <p className="text-[11px] font-mono text-on-surface-variant">
                  Metode: {searchResponse.extraction_method} • Tema {searchResponse.theme_detected} •{' '}
                  <span className="text-tertiary font-semibold">{searchResponse.storage_notice}</span>
                </p>
              </div>
            </div>

            <span
              className={`px-3 py-1 rounded-lg border text-xs font-mono font-bold uppercase flex items-center gap-1.5 ${biasBadgeStyle(
                extracted.inferred_bias
              )}`}
            >
              {extracted.inferred_bias === 'BULLISH' ? (
                <TrendingUp className="w-4 h-4" />
              ) : extracted.inferred_bias === 'BEARISH' ? (
                <TrendingDown className="w-4 h-4" />
              ) : (
                <Minus className="w-4 h-4" />
              )}
              <span>
                Bias: {extracted.inferred_bias} ({extracted.bias_confidence}%)
              </span>
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3.5 font-mono text-xs">
            <div className="p-3.5 rounded-xl neu-inset">
              <div className="text-[10px] uppercase text-secondary">Pola Geometri Grafik</div>
              <div className="text-sm font-bold text-primary mt-1">
                {extracted.ai_pattern_name || extracted.pattern_name}
              </div>
              <div className="text-[10px] text-on-surface-variant mt-1">
                Puncak: {extracted.peaks_count} • Lembah: {extracted.valleys_count}
              </div>
            </div>

            <div className="p-3.5 rounded-xl neu-inset">
              <div className="text-[10px] uppercase text-secondary">Struktur Pasar</div>
              <div className="text-sm font-bold text-on-surface mt-1">{extracted.structure_label}</div>
              <div className="text-[10px] text-on-surface-variant mt-1">
                Rasio Kompresi: {extracted.compression_ratio}x
              </div>
            </div>

            <div className="p-3.5 rounded-xl neu-inset">
              <div className="text-[10px] uppercase text-secondary">Posisi Harga &amp; Momentum</div>
              <div className="text-sm font-bold text-primary mt-1">{extracted.zone_label}</div>
              <div className="text-[10px] text-on-surface-variant mt-1">
                Lilin Akhir: {extracted.recent_bull_candle_pct}% Bullish
              </div>
            </div>

            <div className="p-3.5 rounded-xl neu-inset">
              <div className="text-[10px] uppercase text-secondary">Anotasi TradingView Terdeteksi</div>
              <div className="text-sm font-bold text-tertiary mt-1">
                {extracted.position_tool === 'LONG_SETUP_TOOL'
                  ? 'Long Position Tool'
                  : extracted.position_tool === 'SHORT_SETUP_TOOL'
                  ? 'Short Position Tool'
                  : `${extracted.annotations?.horizontal_sr_count || 0} S/R • ${
                      (extracted.annotations?.ascending_trendlines || 0) +
                      (extracted.annotations?.descending_trendlines || 0)
                    } Trendline`}
              </div>
              <div className="text-[10px] text-on-surface-variant mt-1">
                Dipindai pada {searchResponse.scanned_coins_count} koin MEXC
              </div>
            </div>
          </div>

          {aiInsight?.key_observation && (
            <div className="p-3.5 rounded-xl bg-primary-fixed border border-primary/30 text-xs text-on-surface">
              <strong className="text-primary font-mono">AI Vision Insight ({aiInsight.setup_type || 'Analisa'}):</strong>{' '}
              {aiInsight.key_observation}
            </div>
          )}

          {Array.isArray(extracted.highlights) && extracted.highlights.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {extracted.highlights.map((h, i) => (
                <span
                  key={i}
                  className="inline-flex items-center gap-1.5 px-3 py-1 rounded-md neu-btn text-[11px] font-mono text-on-surface-variant"
                >
                  <CheckCircle2 className="w-3.5 h-3.5 text-primary shrink-0" />
                  <span>{h}</span>
                </span>
              ))}
            </div>
          )}
        </section>
      )}

      {/* 4. HASIL KOIN */}
      {results.length > 0 && (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 px-1">
            <div>
              <h3 className="text-lg font-headline font-bold text-on-surface">
                Top-{results.length} Koin MEXC Paling Mirip
              </h3>
              <p className="text-xs font-mono text-on-surface-variant">
                Skor Gabungan: 60% Geometri Grafik + 40% Analisa Live
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
            {results.map((item, idx) => {
              const totalPct = Math.round((item.match_score || 0) * 100);
              const chartPct = Math.round((item.chart_similarity_score || 0) * 100);
              const analysisPct = Math.round((item.analysis_similarity_score || 0) * 100);
              const live = item.live_analysis || {};
              const isShort = live.direction === 'SHORT';

              return (
                <div
                  key={`${item.symbol}-${idx}`}
                  className="clay-card rounded-2xl p-4.5 flex flex-col justify-between space-y-3.5 transition-transform hover:-translate-y-0.5 hover:border-primary/35"
                >
                  <div className="space-y-3">
                    {/* Header Kartu */}
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="w-7 h-7 rounded-lg neu-inset flex items-center justify-center text-xs font-mono font-bold text-primary">
                          #{idx + 1}
                        </span>
                        <div>
                          <div className="flex items-center gap-1.5">
                            <span className="text-base font-headline font-bold text-on-surface">
                              {item.display_symbol || item.symbol}
                            </span>
                            <span
                              className={`text-[10px] px-2 py-0.5 rounded-md font-mono font-bold border ${
                                isShort
                                  ? 'bg-error-container text-on-error-container border-error/30'
                                  : 'bg-tertiary-container text-on-tertiary-container border-tertiary/30'
                              }`}
                            >
                              {live.direction || 'LONG'}
                            </span>
                          </div>
                          <div className="text-[11px] text-on-surface-variant font-mono">
                            {item.name} • {formatCurrency(item.current_price, 'crypto', item.symbol)}
                          </div>
                        </div>
                      </div>

                      <div className="text-right font-mono">
                        <span className="px-2.5 py-0.5 rounded-md text-[10px] font-bold bg-primary-fixed text-primary border border-primary/30">
                          ⚡ {(item.timeframe || '15m').toUpperCase()}
                        </span>
                        <div className="text-[11px] font-bold text-tertiary mt-1">
                          Cocok {totalPct}%
                        </div>
                      </div>
                    </div>

                    {/* Mini Chart Overlay */}
                    <div
                      className="relative group/chart cursor-pointer"
                      onClick={() => setSelectedMatchForModal(item)}
                      title="Klik untuk memperbesar grafik perbandingan"
                    >
                      <MatchedChartMiniCanvas
                        item={item}
                        probeValues={searchResponse?.probe_values || []}
                      />
                      <div className="absolute top-2 right-2 px-2.5 py-1 rounded-lg neu-btn text-on-surface text-[10px] font-mono flex items-center gap-1 opacity-0 group-hover/chart:opacity-100 transition-opacity">
                        <Maximize2 className="w-3 h-3 text-primary" />
                        <span>Perbesar</span>
                      </div>
                    </div>

                    {/* Dual Progress Bar */}
                    <div className="grid grid-cols-2 gap-3 font-mono text-[11px]">
                      <div className="space-y-1">
                        <div className="flex justify-between">
                          <span className="text-on-surface-variant">Grafik Serupa</span>
                          <span className="text-primary font-bold">{chartPct}%</span>
                        </div>
                        <div className="h-2 rounded-full neu-inset overflow-hidden p-0.5">
                          <div
                            className="h-full rounded-full bg-primary"
                            style={{ width: `${Math.min(100, chartPct)}%` }}
                          />
                        </div>
                      </div>

                      <div className="space-y-1">
                        <div className="flex justify-between">
                          <span className="text-on-surface-variant">Analisa Mirip</span>
                          <span className="text-tertiary font-bold">{analysisPct}%</span>
                        </div>
                        <div className="h-2 rounded-full neu-inset overflow-hidden p-0.5">
                          <div
                            className="h-full rounded-full bg-tertiary"
                            style={{ width: `${Math.min(100, analysisPct)}%` }}
                          />
                        </div>
                      </div>
                    </div>

                    {/* Alasan Mengapa Analisa Mirip */}
                    {Array.isArray(item.analysis_match_reasons) && item.analysis_match_reasons.length > 0 && (
                      <div className="space-y-1 neu-inset p-3 rounded-xl text-[11px] font-mono">
                        <div className="text-[10px] uppercase text-secondary font-semibold">
                          Kecocokan Analisa Live:
                        </div>
                        {item.analysis_match_reasons.map((reason, rIdx) => (
                          <div key={rIdx} className="flex items-center gap-1.5 text-on-surface-variant">
                            <CheckCircle2 className="w-3 h-3 text-primary shrink-0" />
                            <span>{reason}</span>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Rencana Entry / TP / SL Ringkas */}
                    <div className="grid grid-cols-3 gap-2 text-[10px] font-mono neu-inset p-2.5 rounded-xl">
                      <div>
                        <span className="text-secondary block">Entry (Maker)</span>
                        <span className="text-primary font-semibold">
                          {formatCurrency(live.entry || item.current_price, 'crypto', item.symbol)}
                        </span>
                      </div>
                      <div>
                        <span className="text-secondary block">Target TP1</span>
                        <span className="text-tertiary font-semibold">
                          {live.tp1 ? formatCurrency(live.tp1, 'crypto', item.symbol) : '-'}
                        </span>
                      </div>
                      <div>
                        <span className="text-secondary block">SL ({live.risk_reward || '1:2'})</span>
                        <span className="text-error font-semibold">
                          {live.sl ? formatCurrency(live.sl, 'crypto', item.symbol) : '-'}
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Action Buttons */}
                  <div className="grid grid-cols-2 gap-2.5 pt-2 border-t border-white/[0.08] font-mono">
                    <button
                      type="button"
                      onClick={() => setSelectedMatchForModal(item)}
                      className="px-3 py-2 rounded-lg neu-btn text-on-surface text-[11px] font-semibold flex items-center justify-center gap-1.5 cursor-pointer"
                    >
                      <Maximize2 className="w-3.5 h-3.5 text-primary" />
                      <span>Perbesar Grafik</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleOpenTerminal(item)}
                      className="px-3 py-2 rounded-lg clay-btn-primary text-[11px] font-bold flex items-center justify-center gap-1.5 cursor-pointer"
                    >
                      <span>Buka Terminal</span>
                      <ArrowRight className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* 5. MODAL GRAFIK BESAR */}
      {selectedMatchForModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
          <div className="relative w-full max-w-5xl clay-card rounded-2xl overflow-hidden flex flex-col max-h-[92vh]">
            <div className="flex items-center justify-between p-4 sm:p-5 border-b border-white/[0.08] bg-[#0b0e0d]/90">
              <div>
                <h3 className="text-base font-headline font-bold text-on-surface">
                  {selectedMatchForModal.display_symbol || selectedMatchForModal.symbol} — Grafik &amp; Analisa Serupa
                </h3>
                <p className="text-xs font-mono text-on-surface-variant">
                  Grafik Cocok {Math.round((selectedMatchForModal.chart_similarity_score || 0) * 100)}% • Analisa Cocok{' '}
                  {Math.round((selectedMatchForModal.analysis_similarity_score || 0) * 100)}% • Timeframe{' '}
                  {(selectedMatchForModal.timeframe || '15m').toUpperCase()}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedMatchForModal(null)}
                className="w-8 h-8 rounded-lg neu-btn text-on-surface-variant hover:text-on-surface flex items-center justify-center cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-4 sm:p-5 overflow-y-auto">
              <PatternMatchLargeChart
                patternResult={selectedMatchForModal}
                probeValues={searchResponse?.probe_values || selectedMatchForModal.probe_values || []}
                height={460}
                showControls={true}
              />
            </div>
            <div className="p-4 border-t border-white/[0.08] bg-[#0b0e0d]/90 flex justify-end gap-2.5 font-mono text-xs">
              <button
                type="button"
                onClick={() => setSelectedMatchForModal(null)}
                className="px-4 py-2 rounded-lg neu-btn text-on-surface cursor-pointer"
              >
                Tutup
              </button>
              <button
                type="button"
                onClick={() => {
                  const target = selectedMatchForModal;
                  setSelectedMatchForModal(null);
                  handleOpenTerminal(target);
                }}
                className="px-4 py-2 rounded-lg clay-btn-primary font-bold flex items-center gap-1.5 cursor-pointer"
              >
                <span>Buka 3-Layer Terminal</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
