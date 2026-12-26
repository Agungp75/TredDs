"""
MEXC Spot Drawdown & Base Formation Scanner (50% - 90% dari Peak)
=================================================================
Menemukan koin Spot yang benar-benar layak dipantau (bukan koin mati)
dan sedang turun 50-90% dari puncak siklus sebenarnya, lalu mengurutkannya
agar mudah dianalisis.

Alur Kerja (6 Tahap):
  - Tahap 1: Ambil universe koin Spot USDT yang valid (/api/v3/exchangeInfo),
             buang token leverage (3L, 3S, 5L, 5S, UP, DOWN, BULL, BEAR) & stablecoin.
  - Tahap 2: Filter likuiditas (/api/v3/ticker/24hr & /api/v3/ticker/price),
             syarat awal quoteVolume >= 100.000 USDT & harga > 0.
  - Tahap 3: Ambil data candle berkualitas (1d atau 1W, limit=500),
             uji format interval terlebih dahulu, lewati koin < 60 candle,
             jeda antar request (0.12s) + auto-retry HTTP 429 + cache sederhana.
  - Tahap 4: Hitung metrik:
             * peak (close tertinggi) & peak_high (high tertinggi sebagai pembanding anti-wick)
             * current_price dari ticker/price real-time
             * drawdown_pct = (peak - current_price) / peak
             * low setelah peak + tanggal low
             * peak_to_low_pct = (peak - low) / peak
             * rebound_pct = (current_price - low) / low
             * bottom_age_days = hari sejak low terakhir terbentuk
             * volume_ratio_7d_30d = rata-rata vol 7 hari terakhir / 30 hari sebelumnya
  - Tahap 5: Filter drawdown 50-90% & klasifikasi status:
             * Pembentukan dasar (umur dasar > 21 hari & rebound < 30%)
             * Jatuh bebas (umur dasar < 7 hari)
             * Sudah memantul (rebound > 50%)
             * Konsolidasi / Transisi (kondisi di antaranya)
  - Tahap 6: Urutkan berdasarkan status lalu volume 24 jam, dan simpan ke CSV
             bernama scan_YYYY-MM-DD.csv.
"""

from __future__ import annotations

import csv
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import httpx
import numpy as np

from app.core.config import settings

# ============================================================================
# KONFIGURASI UTAMA SCANNER (Dapat disesuaikan lewat parameter API / CLI)
# ============================================================================
DEFAULT_MIN_VOLUME_USDT: float = 100_000.0
DEFAULT_MIN_DRAWDOWN_PCT: float = 50.0
DEFAULT_MAX_DRAWDOWN_PCT: float = 90.0
DEFAULT_TIMEFRAME: str = "1d"       # "1d" (~1.4 tahun) atau "1w" / "1W"
DEFAULT_KLINE_LIMIT: int = 500
MIN_CANDLE_COUNT: int = 60          # Koin < 60 candle dilewati (terlalu baru)
REQUEST_DELAY_SEC: float = 0.12     # Jeda sopan antar request (0.1 - 0.2 detik)
MAX_RETRIES_429: int = 3            # Retry otomatis saat kena HTTP 429
CANDLE_CACHE_TTL_SEC: float = 1800.0  # Cache candle 30 menit agar scan ulang cepat
FAILURE_WARNING_RATIO: float = 0.15   # Tampilkan peringatan jika >15% request gagal

LEVERAGE_SUFFIXES: tuple[str, ...] = (
    "3L", "3S", "5L", "5S", "2L", "2S", "4L", "4S",
    "UP", "DOWN", "BULL", "BEAR", "SOXL", "SOXS", "TQQQ", "SQQQ",
)

STABLECOIN_BASES: set[str] = {
    "USDT", "USDC", "FDUSD", "TUSD", "BUSD", "DAI", "USDP",
    "USDD", "PYUSD", "USDE", "FRAX", "LUSD", "GUSD", "EUR",
    "EURT", "AEUR", "USD1", "PAXG", "XAUT", "SOXLB", "SNDKB",
}

STATUS_PRIORITY: dict[str, int] = {
    "Pembentukan dasar": 1,
    "Konsolidasi / Transisi": 2,
    "Sudah memantul": 3,
    "Jatuh bebas": 4,
}

# Direktori penyimpanan cache candle & hasil export CSV harian
BASE_DIR = Path(__file__).resolve().parent.parent.parent
CACHE_DIR = BASE_DIR / "cache" / "spot_scanner"
EXPORT_DIR = BASE_DIR / "exports"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

# Cache di memori (thread-safe & bounded): key -> (timestamp, klines_list)
_scanner_lock = threading.RLock()
_MEMORY_KLINE_CACHE: dict[str, tuple[float, list[list[Any]]]] = {}
_LAST_SCAN_RESULT_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}

HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/128.0.0.0 Safari/537.36",
    "Accept": "application/json",
}


def _is_leveraged_or_stable(base_asset: str, symbol: str) -> bool:
    """Membuang token leverage (3L/3S/5L/5S/dll) dan stablecoin."""
    base = base_asset.upper().strip()
    sym = symbol.upper().strip()
    if not sym.endswith("USDT"):
        return True
    if not base:
        base = sym[:-4]
    if base in STABLECOIN_BASES:
        return True
    if any(base.endswith(sfx) for sfx in LEVERAGE_SUFFIXES):
        return True
    return False


def _request_with_retry(
    client: httpx.Client,
    url: str,
    params: Optional[dict[str, Any]] = None,
    timeout: float = 6.0,
) -> tuple[Optional[Any], Optional[int], Optional[str]]:
    """
    Melakukan HTTP GET dengan pengecekan status_code dan retry otomatis saat HTTP 429.
    Mengembalikan tuple: (json_data, status_code, error_message)
    """
    last_status = None
    last_err = None

    for attempt in range(1, MAX_RETRIES_429 + 1):
        try:
            resp = client.get(url, params=params, timeout=timeout)
            last_status = resp.status_code

            if resp.status_code == 200:
                return resp.json(), 200, None

            if resp.status_code == 429:
                wait_sec = 1.0 * attempt
                last_err = f"HTTP 429 Rate Limit (percobaan {attempt}/{MAX_RETRIES_429})"
                time.sleep(wait_sec)
                continue

            return None, resp.status_code, f"HTTP {resp.status_code}: {resp.text[:140]}"
        except httpx.TimeoutException:
            last_err = f"Timeout setelah {timeout}s (percobaan {attempt}/{MAX_RETRIES_429})"
            time.sleep(0.4 * attempt)
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {str(exc)[:140]}"
            break

    return None, last_status, last_err


def _select_active_spot_base_url(client: httpx.Client) -> tuple[str, str]:
    """
    Memilih endpoint Spot v3 aktif:
      1. Coba MEXC Spot v3 resmi (https://api.mexc.com/api/v3)
      2. Jika diblokir ISP / timeout, gunakan Live Crypto Spot v3 Mirror
    """
    mexc_url = settings.MEXC_SPOT_BASE_URL.rstrip("/")
    data, code, _ = _request_with_retry(client, f"{mexc_url}/ping", timeout=2.0)
    if code == 200:
        return mexc_url, "MEXC_SPOT_V3_DIRECT"

    mirror_url = settings.LIVE_CRYPTO_MIRROR_URL.rstrip("/")
    return mirror_url, "MEXC_SPOT_V3_MIRROR"


def _resolve_valid_kline_interval(
    client: httpx.Client,
    base_url: str,
    requested_tf: str,
) -> str:
    """
    Menguji satu request kline terlebih dahulu untuk memastikan penulisan interval
    yang diterima server (contoh: MEXC Spot v3 memakai '60m' vs '1h', '1W' vs '1w', '1d').
    """
    tf = requested_tf.strip()
    candidates_map = {
        "1d": ["1d", "1D"],
        "1w": ["1W", "1w"],
        "1W": ["1W", "1w"],
        "1h": ["60m", "1h"],
        "60m": ["60m", "1h"],
    }
    candidates = candidates_map.get(tf, [tf, tf.lower(), tf.upper()])

    for cand in candidates:
        data, code, _ = _request_with_retry(
            client,
            f"{base_url}/klines",
            params={"symbol": "BTCUSDT", "interval": cand, "limit": 5},
            timeout=3.5,
        )
        if code == 200 and isinstance(data, list) and len(data) > 0:
            return cand

    return candidates[0]


# ============================================================================
# TAHAP 1: AMBIL UNIVERSE KOIN SPOT YANG VALID (/api/v3/exchangeInfo)
# ============================================================================
def fetch_stage1_valid_universe(
    client: httpx.Client,
    base_url: str,
) -> tuple[set[str], dict[str, dict[str, Any]], Optional[str]]:
    """
    Memanggil /api/v3/exchangeInfo dan menyaring hanya simbol berakhiran USDT
    yang aktif trading Spot, bukan token leverage, dan bukan stablecoin.
    """
    data, code, err = _request_with_retry(client, f"{base_url}/exchangeInfo", timeout=8.0)
    if code != 200 or not isinstance(data, dict):
        return set(), {}, f"Gagal mengambil exchangeInfo: {err or code}"

    symbols_raw = data.get("symbols", [])
    valid_symbols: set[str] = set()
    meta_map: dict[str, dict[str, Any]] = {}

    for item in symbols_raw:
        sym = str(item.get("symbol", "")).upper().strip()
        quote = str(item.get("quoteAsset", "")).upper().strip()
        base = str(item.get("baseAsset", "")).upper().strip()
        status = item.get("status")

        if quote and quote != "USDT":
            continue
        if not sym.endswith("USDT"):
            continue

        # MEXC Spot v3 menggunakan status "1" atau "ENABLED", Binance/Mirror menggunakan "TRADING"
        is_active = str(status).upper() in ("1", "ENABLED", "TRADING", "TRUE")
        spot_allowed = item.get("isSpotTradingAllowed", True)
        permissions = item.get("permissions") or []
        if permissions and isinstance(permissions, list):
            if "SPOT" not in [str(p).upper() for p in permissions]:
                spot_allowed = False

        if not is_active or not spot_allowed:
            continue

        if _is_leveraged_or_stable(base, sym):
            continue

        valid_symbols.add(sym)
        meta_map[sym] = {
            "symbol": sym,
            "base_asset": base or sym[:-4],
            "quote_asset": "USDT",
        }

    return valid_symbols, meta_map, None


# ============================================================================
# TAHAP 2: FILTER LIKUIDITAS (/api/v3/ticker/24hr & /api/v3/ticker/price)
# ============================================================================
def fetch_stage2_liquid_candidates(
    client: httpx.Client,
    base_url: str,
    valid_universe: set[str],
    min_volume_usdt: float = DEFAULT_MIN_VOLUME_USDT,
) -> tuple[list[dict[str, Any]], Optional[str]]:
    """
    Memanggil /api/v3/ticker/24hr dan /api/v3/ticker/price sekali untuk semua simbol.
    Menyaring koin dengan quoteVolume 24 jam >= min_volume_usdt dan harga > 0.
    """
    tickers_24h, code_24h, err_24h = _request_with_retry(
        client, f"{base_url}/ticker/24hr", timeout=8.0
    )
    if code_24h != 200 or not isinstance(tickers_24h, list):
        return [], f"Gagal mengambil ticker/24hr: {err_24h or code_24h}"

    # Ambil harga real-time terbaru dari /api/v3/ticker/price
    prices_raw, code_p, _ = _request_with_retry(
        client, f"{base_url}/ticker/price", timeout=6.0
    )
    realtime_price_map: dict[str, float] = {}
    if code_p == 200 and isinstance(prices_raw, list):
        for p_item in prices_raw:
            s = str(p_item.get("symbol", "")).upper()
            try:
                val = float(p_item.get("price") or 0.0)
                if val > 0:
                    realtime_price_map[s] = val
            except (TypeError, ValueError):
                pass

    liquid_candidates: list[dict[str, Any]] = []
    for item in tickers_24h:
        sym = str(item.get("symbol", "")).upper().strip()
        if valid_universe and sym not in valid_universe:
            continue
        if not valid_universe and _is_leveraged_or_stable(sym[:-4], sym):
            continue

        try:
            quote_vol = float(item.get("quoteVolume") or item.get("amount") or 0.0)
            last_price_24h = float(item.get("lastPrice") or item.get("Close") or 0.0)
            rt_price = realtime_price_map.get(sym, last_price_24h)
            raw_chg = float(item.get("priceChangePercent") or 0.0)
            # MEXC Spot v3 mengembalikan rasio desimal (mis. 0.05 = +5%, 1.2 = +120%),
            # sedangkan mirror mengembalikan angka persen langsung (mis. 5.0 = +5%, 120.0 = +120%).
            change_24h_pct = raw_chg * 100.0 if "mexc.com" in base_url else raw_chg
        except (TypeError, ValueError):
            continue

        if rt_price <= 0 or quote_vol < min_volume_usdt:
            continue

        liquid_candidates.append({
            "symbol": sym,
            "base_asset": sym[:-4],
            "realtime_price": rt_price,
            "quote_volume_24h": quote_vol,
            "change_24h_pct": round(change_24h_pct, 2),
        })

    # Urutkan kandidat likuid dari volume tertinggi agar jika dibatasi max_coins yang dipindai adalah koin terlikuid
    liquid_candidates.sort(key=lambda x: x["quote_volume_24h"], reverse=True)
    return liquid_candidates, None


# ============================================================================
# TAHAP 3: AMBIL DATA CANDLE BERKUALITAS + CACHE SEDERHANA
# ============================================================================
def _get_cached_klines(symbol: str, interval: str, limit: int, use_cache: bool = True) -> Optional[list[list[Any]]]:
    if not use_cache:
        return None
    cache_key = f"{symbol}_{interval}_{limit}"
    now = time.time()

    # 1. Cek cache memori
    with _scanner_lock:
        if cache_key in _MEMORY_KLINE_CACHE:
            ts, rows = _MEMORY_KLINE_CACHE[cache_key]
            if now - ts < CANDLE_CACHE_TTL_SEC:
                return rows

    # 2. Cek cache file di disk
    disk_file = CACHE_DIR / f"{cache_key}.json"
    if disk_file.exists():
        try:
            stat_age = now - disk_file.stat().st_mtime
            if stat_age < CANDLE_CACHE_TTL_SEC:
                with open(disk_file, "r", encoding="utf-8") as f:
                    rows = json.load(f)
                if isinstance(rows, list) and len(rows) > 0:
                    with _scanner_lock:
                        _MEMORY_KLINE_CACHE[cache_key] = (now, rows)
                    return rows
        except Exception:
            pass
    return None


def _save_cached_klines(symbol: str, interval: str, limit: int, rows: list[list[Any]]) -> None:
    cache_key = f"{symbol}_{interval}_{limit}"
    now = time.time()
    with _scanner_lock:
        if len(_MEMORY_KLINE_CACHE) >= 400 and cache_key not in _MEMORY_KLINE_CACHE:
            _MEMORY_KLINE_CACHE.pop(next(iter(_MEMORY_KLINE_CACHE)), None)
        _MEMORY_KLINE_CACHE[cache_key] = (now, rows)
    disk_file = CACHE_DIR / f"{cache_key}.json"
    try:
        with open(disk_file, "w", encoding="utf-8") as f:
            json.dump(rows, f)
    except Exception:
        pass


def fetch_stage3_symbol_klines(
    client: httpx.Client,
    base_url: str,
    symbol: str,
    interval: str,
    limit: int = DEFAULT_KLINE_LIMIT,
    use_cache: bool = True,
) -> tuple[Optional[list[list[Any]]], bool, Optional[int], Optional[str]]:
    """
    Mengambil data candle untuk 1 simbol.
    Mengembalikan: (rows, from_cache, status_code, error_message)
    """
    cached = _get_cached_klines(symbol, interval, limit, use_cache=use_cache)
    if cached is not None:
        return cached, True, 200, None

    data, code, err = _request_with_retry(
        client,
        f"{base_url}/klines",
        params={"symbol": symbol, "interval": interval, "limit": limit},
        timeout=5.0,
    )
    if code != 200 or not isinstance(data, list):
        return None, False, code, err or f"Invalid kline response ({code})"

    _save_cached_klines(symbol, interval, limit, data)
    return data, False, 200, None


# ============================================================================
# TAHAP 4 & 5: HITUNG METRIK SIKLUS & KLASIFIKASI STATUS
# ============================================================================
def _classify_candidate_status(bottom_age_days: int, rebound_pct: float) -> str:
    """
    Tahap 5 — Klasifikasi status kandidat:
      - Jatuh bebas: low baru terbentuk kurang dari 7 hari lalu.
      - Pembentukan dasar: tidak ada low baru lebih dari 21 hari dan rebound kurang dari 30%.
      - Sudah memantul: rebound lebih dari 50% dari dasar.
      - Konsolidasi / Transisi: kondisi di antara ketiganya.
    """
    if bottom_age_days < 7:
        return "Jatuh bebas"
    if bottom_age_days > 21 and rebound_pct < 30.0:
        return "Pembentukan dasar"
    if rebound_pct > 50.0:
        return "Sudah memantul"
    return "Konsolidasi / Transisi"


def compute_stage4_and_stage5_metrics(
    candidate: dict[str, Any],
    klines: list[list[Any]],
    min_drawdown_pct: float = DEFAULT_MIN_DRAWDOWN_PCT,
    max_drawdown_pct: float = DEFAULT_MAX_DRAWDOWN_PCT,
    timeframe: str = DEFAULT_TIMEFRAME,
) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    """
    Menghitung metrik Tahap 4 dan memfilter berdasarkan drawdown 50-90% (Tahap 5).
    Mengembalikan: (result_dict_jika_lolos, skip_reason)
    """
    if len(klines) < MIN_CANDLE_COUNT:
        return None, f"too_new (<{MIN_CANDLE_COUNT} candles: {len(klines)})"

    times_ms: list[int] = []
    opens: list[float] = []
    highs: list[float] = []
    lows: list[float] = []
    closes: list[float] = []
    quote_vols: list[float] = []

    for row in klines:
        try:
            t_ms = int(row[0])
            o_val = float(row[1])
            h_val = float(row[2])
            l_val = float(row[3])
            c_val = float(row[4])
            base_v = float(row[5]) if len(row) > 5 else 0.0
            # Di MEXC / Binance Spot v3: index 7 adalah quoteAssetVolume (USDT)
            q_vol = float(row[7]) if len(row) > 7 and float(row[7]) > 0 else (base_v * c_val)
            if c_val <= 0 or h_val <= 0 or l_val <= 0:
                continue
            times_ms.append(t_ms)
            opens.append(o_val)
            highs.append(h_val)
            lows.append(l_val)
            closes.append(c_val)
            quote_vols.append(q_vol)
        except (IndexError, TypeError, ValueError):
            continue

    if len(closes) < MIN_CANDLE_COUNT:
        return None, f"too_new_valid (<{MIN_CANDLE_COUNT} valid candles)"

    # Harga sekarang diambil dari ticker/price real-time, dan candle berjalan tetap disertakan
    current_price = float(candidate["realtime_price"])
    closes[-1] = current_price
    if current_price > highs[-1]:
        highs[-1] = current_price
    if current_price < lows[-1]:
        lows[-1] = current_price

    closes_arr = np.array(closes, dtype=float)
    highs_arr = np.array(highs, dtype=float)
    lows_arr = np.array(lows, dtype=float)
    vols_arr = np.array(quote_vols, dtype=float)

    # 1. Peak utama: Close tertinggi (agar wick pump tidak menipu)
    peak_idx = int(np.argmax(closes_arr))
    peak_close = float(closes_arr[peak_idx])
    peak_date_dt = datetime.fromtimestamp(times_ms[peak_idx] / 1000.0, tz=timezone.utc)
    peak_date_str = peak_date_dt.strftime("%Y-%m-%d")

    # Simpan juga High tertinggi sebagai pembanding
    peak_high_idx = int(np.argmax(highs_arr))
    peak_high = float(highs_arr[peak_high_idx])
    peak_high_date_str = datetime.fromtimestamp(times_ms[peak_high_idx] / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")

    if peak_close <= 0:
        return None, "invalid_peak"

    # 2. Drawdown sekarang: (peak - harga sekarang) / peak
    drawdown_pct = ((peak_close - current_price) / peak_close) * 100.0
    wick_drawdown_pct = ((peak_high - current_price) / peak_high) * 100.0 if peak_high > 0 else drawdown_pct

    # Tahap 5 Filter: Lolos hanya jika drawdown sekarang 50% - 90%
    if drawdown_pct < min_drawdown_pct or drawdown_pct > max_drawdown_pct:
        return None, f"drawdown_out_of_range ({drawdown_pct:.1f}%)"

    # 3. Dasar (low) setelah peak, beserta tanggalnya
    post_peak_lows = lows_arr[peak_idx:]
    post_peak_times = times_ms[peak_idx:]
    # Jika ada beberapa titik low yang sama, ambil yang paling baru (terakhir terbentuk)
    min_low_val = float(np.min(post_peak_lows))
    matching_indices = np.where(np.isclose(post_peak_lows, min_low_val, rtol=1e-9))[0]
    rel_low_idx = int(matching_indices[-1]) if len(matching_indices) > 0 else int(np.argmin(post_peak_lows))

    low_after_peak = float(post_peak_lows[rel_low_idx])
    low_ts_ms = int(post_peak_times[rel_low_idx])
    low_date_dt = datetime.fromtimestamp(low_ts_ms / 1000.0, tz=timezone.utc)
    low_date_str = low_date_dt.strftime("%Y-%m-%d")

    # 4. peak_to_low_pct (pengganti nama max_drawdown agar tidak menyesatkan)
    peak_to_low_pct = ((peak_close - low_after_peak) / peak_close) * 100.0 if peak_close > 0 else 0.0

    # 5. Rebound dari dasar: (harga sekarang - low) / low
    rebound_pct = ((current_price - low_after_peak) / low_after_peak) * 100.0 if low_after_peak > 0 else 0.0

    # 6. Umur dasar: jumlah hari sejak low terakhir terbentuk
    now_utc = datetime.now(timezone.utc)
    bottom_age_days = max(0, int((now_utc - low_date_dt).total_seconds() // 86400))

    # 7. Rasio volume: rata-rata volume 7 hari terakhir dibanding 30 hari sebelumnya
    if len(vols_arr) >= 37:
        vol_7d_avg = float(np.mean(vols_arr[-7:]))
        vol_prev_30d_avg = float(np.mean(vols_arr[-37:-7]))
    elif len(vols_arr) >= 14:
        vol_7d_avg = float(np.mean(vols_arr[-7:]))
        vol_prev_30d_avg = float(np.mean(vols_arr[:-7]))
    else:
        vol_7d_avg = float(np.mean(vols_arr))
        vol_prev_30d_avg = float(np.mean(vols_arr))

    volume_ratio = (vol_7d_avg / vol_prev_30d_avg) if vol_prev_30d_avg > 0 else 1.0

    # 8. Klasifikasi Status (Tahap 5)
    status_label = _classify_candidate_status(bottom_age_days=bottom_age_days, rebound_pct=rebound_pct)

    sym = candidate["symbol"]
    base_asset = candidate["base_asset"]

    return {
        "symbol": sym,
        "futures_symbol": f"{base_asset}_USDT",
        "base_asset": base_asset,
        "peak": peak_close,
        "peak_date": peak_date_str,
        "peak_high": peak_high,
        "peak_high_date": peak_high_date_str,
        "current_price": current_price,
        "drawdown_pct": round(drawdown_pct, 2),
        "wick_drawdown_pct": round(wick_drawdown_pct, 2),
        "peak_to_low_pct": round(peak_to_low_pct, 2),
        "low": low_after_peak,
        "low_date": low_date_str,
        "rebound_pct": round(rebound_pct, 2),
        "bottom_age_days": bottom_age_days,
        "timeframe": timeframe,
        "volume_24h": round(float(candidate["quote_volume_24h"]), 2),
        "change_24h_pct": candidate.get("change_24h_pct", 0.0),
        "volume_ratio": round(volume_ratio, 2),
        "status": status_label,
        "status_priority": STATUS_PRIORITY.get(status_label, 99),
        "candle_count": len(closes),
    }, None


# ============================================================================
# TAHAP 6: OUTPUT SORTING & PENYIMPANAN CSV HARIAN (scan_YYYY-MM-DD.csv)
# ============================================================================
def export_results_to_csv(
    items: list[dict[str, Any]],
    custom_filename: Optional[str] = None,
    timeframe: str = DEFAULT_TIMEFRAME,
) -> Path:
    """
    Menyimpan hasil scan ke file CSV dengan tanggal di nama file (contoh: scan_2026-11-09.csv)
    supaya mudah dibandingkan antar hari tanpa menimpa timeframe yang berbeda.
    """
    date_str = datetime.now().strftime("%Y-%m-%d")
    tf_clean = str(timeframe or DEFAULT_TIMEFRAME).lower().strip()
    default_name = f"scan_{date_str}.csv" if tf_clean == "1d" else f"scan_{date_str}_{tf_clean}.csv"
    filename = custom_filename or default_name
    filepath = EXPORT_DIR / filename

    fieldnames = [
        "simbol",
        "peak",
        "tanggal_peak",
        "peak_high_wick",
        "harga_sekarang",
        "drawdown_pct",
        "peak_to_low_pct",
        "low",
        "tanggal_low",
        "rebound_pct",
        "umur_dasar_hari",
        "timeframe",
        "volume_24_jam_usdt",
        "rasio_volume_7d_30d",
        "status",
    ]

    with open(filepath, mode="w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        for it in items:
            writer.writerow({
                "simbol": it["symbol"],
                "peak": it["peak"],
                "tanggal_peak": it["peak_date"],
                "peak_high_wick": it["peak_high"],
                "harga_sekarang": it["current_price"],
                "drawdown_pct": f"{it['drawdown_pct']:.2f}%",
                "peak_to_low_pct": f"{it['peak_to_low_pct']:.2f}%",
                "low": it["low"],
                "tanggal_low": it["low_date"],
                "rebound_pct": f"{it['rebound_pct']:.2f}%",
                "umur_dasar_hari": it["bottom_age_days"],
                "timeframe": it.get("timeframe", DEFAULT_TIMEFRAME),
                "volume_24_jam_usdt": f"{it['volume_24h']:.2f}",
                "rasio_volume_7d_30d": f"{it['volume_ratio']:.2f}x",
                "status": it["status"],
            })

    return filepath


# ============================================================================
# PIPELINE UTAMA (TAHAP 1 s.d. TAHAP 6)
# ============================================================================
def run_mexc_spot_drawdown_scan(
    min_volume_usdt: float = DEFAULT_MIN_VOLUME_USDT,
    min_drawdown_pct: float = DEFAULT_MIN_DRAWDOWN_PCT,
    max_drawdown_pct: float = DEFAULT_MAX_DRAWDOWN_PCT,
    timeframe: str = DEFAULT_TIMEFRAME,
    max_coins_to_scan: int = 120,
    use_cache: bool = True,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """
    Menjalankan keseluruhan pipeline 6 Tahap Scanner MEXC Spot (50-90% dari Peak).
    Mencatat error per simbol, menghitung jumlah gagal, memeriksa status_code,
    dan menyimpan hasil ke scan_YYYY-MM-DD.csv.
    """
    scan_cache_key = (
        f"{min_volume_usdt}_{min_drawdown_pct}_{max_drawdown_pct}_"
        f"{timeframe}_{max_coins_to_scan}"
    )
    now_ts = time.time()
    if not force_refresh and use_cache and scan_cache_key in _LAST_SCAN_RESULT_CACHE:
        cached_ts, cached_payload = _LAST_SCAN_RESULT_CACHE[scan_cache_key]
        if now_ts - cached_ts < 120.0:
            return cached_payload

    started_at = time.time()
    errors_by_symbol: list[dict[str, Any]] = []
    skipped_too_new = 0
    skipped_drawdown_range = 0
    cache_hits = 0
    network_requests = 0

    with httpx.Client(headers=HTTP_HEADERS, follow_redirects=True) as client:
        base_url, data_source_label = _select_active_spot_base_url(client)
        resolved_interval = _resolve_valid_kline_interval(client, base_url, timeframe)

        # Tahap 1: Universe koin valid
        valid_universe, _, err_stage1 = fetch_stage1_valid_universe(client, base_url)
        universe_count = len(valid_universe)

        # Tahap 2: Filter likuiditas (quoteVolume >= min_volume_usdt & price > 0)
        liquid_candidates, err_stage2 = fetch_stage2_liquid_candidates(
            client,
            base_url,
            valid_universe=valid_universe,
            min_volume_usdt=min_volume_usdt,
        )
        total_liquid_count = len(liquid_candidates)

        if err_stage2:
            return {
                "success": False,
                "error": err_stage2,
                "stage1_universe_count": universe_count,
                "stage2_liquid_count": 0,
                "scanned_count": 0,
                "matched_count": 0,
                "failed_count": 1,
                "errors": [{"symbol": "ALL", "error": err_stage2}],
                "items": [],
            }

        target_candidates = (
            liquid_candidates[:max_coins_to_scan]
            if max_coins_to_scan and max_coins_to_scan > 0
            else liquid_candidates
        )

        matched_items: list[dict[str, Any]] = []

        # Tahap 3, 4, 5: Ambil candle secara paralel terkontrol (4 worker), hitung metrik, filter & klasifikasi
        def _scan_one(cand: dict[str, Any]):
            sym = cand["symbol"]
            klines, from_cache, status_code, err_msg = fetch_stage3_symbol_klines(
                client=client,
                base_url=base_url,
                symbol=sym,
                interval=resolved_interval,
                limit=DEFAULT_KLINE_LIMIT,
                use_cache=use_cache,
            )
            if not from_cache:
                time.sleep(REQUEST_DELAY_SEC)

            if klines is None:
                return ("error", from_cache, {
                    "symbol": sym,
                    "status_code": status_code,
                    "error": err_msg or "Gagal mengambil klines",
                })

            item_res, skip_reason = compute_stage4_and_stage5_metrics(
                candidate=cand,
                klines=klines,
                min_drawdown_pct=min_drawdown_pct,
                max_drawdown_pct=max_drawdown_pct,
                timeframe=resolved_interval,
            )
            if skip_reason:
                return ("skip", from_cache, skip_reason)
            return ("match", from_cache, item_res)

        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = [executor.submit(_scan_one, cand) for cand in target_candidates]
            for fut in as_completed(futures):
                kind, from_cache, payload_val = fut.result()
                if from_cache:
                    cache_hits += 1
                else:
                    network_requests += 1

                if kind == "error":
                    errors_by_symbol.append(payload_val)
                elif kind == "skip":
                    if str(payload_val).startswith("too_new"):
                        skipped_too_new += 1
                    elif str(payload_val).startswith("drawdown_out_of_range"):
                        skipped_drawdown_range += 1
                elif kind == "match" and payload_val is not None:
                    matched_items.append(payload_val)

    # Tahap 6: Urutkan berdasarkan prioritas status, lalu volume 24 jam (terbesar ke terkecil)
    matched_items.sort(
        key=lambda x: (x["status_priority"], -x["volume_24h"])
    )

    # Simpan ke CSV dengan tanggal di nama file (contoh: scan_2026-11-09.csv)
    csv_path = export_results_to_csv(matched_items, timeframe=resolved_interval)

    scanned_count = len(target_candidates)
    failed_count = len(errors_by_symbol)
    failure_ratio = (failed_count / scanned_count) if scanned_count > 0 else 0.0

    warning_message = None
    if err_stage1:
        warning_message = f"Peringatan Tahap 1: {err_stage1}"
    if failure_ratio >= FAILURE_WARNING_RATIO or failed_count >= 10:
        warn_err = (
            f"Peringatan: {failed_count} dari {scanned_count} request simbol gagal "
            f"({failure_ratio * 100:.1f}%). Periksa koneksi atau batas rate-limit API."
        )
        warning_message = f"{warning_message} | {warn_err}" if warning_message else warn_err

    status_counts = {
        "Pembentukan dasar": sum(1 for i in matched_items if i["status"] == "Pembentukan dasar"),
        "Konsolidasi / Transisi": sum(1 for i in matched_items if i["status"] == "Konsolidasi / Transisi"),
        "Sudah memantul": sum(1 for i in matched_items if i["status"] == "Sudah memantul"),
        "Jatuh bebas": sum(1 for i in matched_items if i["status"] == "Jatuh bebas"),
    }

    elapsed_sec = round(time.time() - started_at, 2)
    payload = {
        "success": True,
        "data_source": data_source_label,
        "timeframe_requested": timeframe,
        "interval_resolved": resolved_interval,
        "config": {
            "min_volume_usdt": min_volume_usdt,
            "min_drawdown_pct": min_drawdown_pct,
            "max_drawdown_pct": max_drawdown_pct,
            "kline_limit": DEFAULT_KLINE_LIMIT,
            "min_candle_count": MIN_CANDLE_COUNT,
            "max_coins_to_scan": max_coins_to_scan,
        },
        "pipeline_stats": {
            "stage1_universe_count": universe_count,
            "stage2_liquid_count": total_liquid_count,
            "stage3_scanned_count": scanned_count,
            "skipped_too_new_count": skipped_too_new,
            "skipped_drawdown_count": skipped_drawdown_range,
            "matched_count": len(matched_items),
            "failed_count": failed_count,
            "cache_hits": cache_hits,
            "network_requests": network_requests,
            "elapsed_seconds": elapsed_sec,
        },
        "status_counts": status_counts,
        "warning": warning_message,
        "errors": errors_by_symbol,
        "csv_filename": csv_path.name,
        "csv_path": str(csv_path),
        "scan_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "items": matched_items,
    }

    _LAST_SCAN_RESULT_CACHE[scan_cache_key] = (time.time(), payload)
    return payload
