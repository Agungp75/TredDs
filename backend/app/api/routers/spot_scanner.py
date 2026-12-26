import asyncio
from pathlib import Path
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from app.services.spot_drawdown_scanner import (
    run_mexc_spot_drawdown_scan,
    EXPORT_DIR,
    DEFAULT_MIN_VOLUME_USDT,
    DEFAULT_MIN_DRAWDOWN_PCT,
    DEFAULT_MAX_DRAWDOWN_PCT,
    DEFAULT_TIMEFRAME,
)

router = APIRouter(prefix="/spot-scanner", tags=["MEXC Spot Drawdown Scanner (50-90% Peak)"])


@router.get("")
async def scan_mexc_spot_drawdown(
    min_volume_usdt: float = Query(
        DEFAULT_MIN_VOLUME_USDT,
        description="Minimum quoteVolume 24 jam (USDT), default 100.000 USDT",
    ),
    min_drawdown_pct: float = Query(
        DEFAULT_MIN_DRAWDOWN_PCT,
        description="Minimum persentase penurunan dari Peak Close (default 50%)",
    ),
    max_drawdown_pct: float = Query(
        DEFAULT_MAX_DRAWDOWN_PCT,
        description="Maksimum persentase penurunan dari Peak Close (default 90%)",
    ),
    timeframe: str = Query(
        DEFAULT_TIMEFRAME,
        description="Timeframe candle siklus: 1d (~1.4 tahun) atau 1w (siklus panjang)",
    ),
    max_coins: int = Query(
        80,
        description="Jumlah maksimum koin likuid yang dipindai (20 untuk uji cepat, 80-200 untuk full scan)",
    ),
    force_refresh: bool = Query(
        False,
        description="Paksa ambil ulang tanpa cache",
    ),
):
    """
    Menjalankan pipeline 6 Tahap MEXC Spot Scanner (50-90% dari Peak):
      1. Universe valid (/api/v3/exchangeInfo, buang token leverage & stablecoin)
      2. Filter likuiditas (/api/v3/ticker/24hr & /api/v3/ticker/price)
      3. Ambil data candle berkualitas (limit=500, lewati <60 candle, jeda & retry HTTP 429)
      4. Hitung Peak Close, Peak High, Drawdown, Low setelah Peak, peak_to_low_pct, Rebound, Umur Dasar, Rasio Volume 7d/30d
      5. Filter 50-90% & klasifikasi status (Pembentukan dasar, Jatuh bebas, Sudah memantul)
      6. Urutkan berdasarkan status lalu volume 24h & simpan ke CSV harian (scan_YYYY-MM-DD.csv)
    """
    result = await asyncio.to_thread(
        run_mexc_spot_drawdown_scan,
        min_volume_usdt=min_volume_usdt,
        min_drawdown_pct=min_drawdown_pct,
        max_drawdown_pct=max_drawdown_pct,
        timeframe=timeframe,
        max_coins_to_scan=max_coins,
        use_cache=not force_refresh,
        force_refresh=force_refresh,
    )
    return result


@router.get("/download-csv")
async def download_latest_scan_csv(
    filename: str = Query(None, description="Nama file CSV (opsional, default scan hari ini)"),
):
    """Mengunduh file CSV hasil scan (contoh: scan_2026-11-09.csv)."""
    if filename:
        safe_name = Path(filename).name
        target = EXPORT_DIR / safe_name
    else:
        csv_files = sorted(EXPORT_DIR.glob("scan_*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not csv_files:
            raise HTTPException(status_code=404, detail="Belum ada file CSV hasil scan yang tersimpan.")
        target = csv_files[0]

    if not target.exists():
        raise HTTPException(status_code=404, detail=f"File CSV {target.name} tidak ditemukan.")

    return FileResponse(
        path=str(target),
        media_type="text/csv",
        filename=target.name,
    )

