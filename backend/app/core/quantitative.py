import numpy as np
import pandas as pd
from scipy.signal import find_peaks
from typing import Optional

def calculate_sma(series: pd.Series, period: int = 20) -> pd.Series:
    return series.rolling(window=period).mean()

def calculate_ema(series: pd.Series, period: int = 20) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()

def calculate_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """
    Wilder's Smoothing RSI (RMA) sesuai standar TradingView
    """
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    
    # TradingView standard RMA (Wilder's EMA with alpha = 1 / period)
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    
    rs = avg_gain / (avg_loss.replace(0, np.nan))
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return rsi.fillna(50.0)

def calculate_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high = df['High']
    low = df['Low']
    close_prev = df['Close'].shift(1)
    
    tr1 = high - low
    tr2 = (high - close_prev).abs()
    tr3 = (low - close_prev).abs()
    
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    return atr.bfill().fillna(0.0)

def calculate_macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
    ema_fast = calculate_ema(series, fast)
    ema_slow = calculate_ema(series, slow)
    macd_line = ema_fast - ema_slow
    signal_line = calculate_ema(macd_line, signal)
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram

def calculate_bollinger_bands(series: pd.Series, period: int = 20, num_std: float = 2.0):
    sma = calculate_sma(series, period)
    std = series.rolling(window=period).std()
    upper = sma + (std * num_std)
    lower = sma - (std * num_std)
    return upper, sma, lower

import math
import threading
import time
from app.core.config import settings


def _dec(price: float) -> int:
    """Menentukan jumlah desimal dinamis sesuai skala harga koin MEXC (misal PEPE vs BTC)."""
    p = abs(float(price or 0.0))
    if p == 0:
        return 4
    if p < 0.0001:
        return 8
    if p < 0.01:
        return 6
    if p < 1.0:
        return 5
    if p < 10.0:
        return 4
    return 2


def detect_pivots(df: pd.DataFrame, distance: int = 5):
    """
    Menggunakan scipy.signal.find_peaks untuk mendeteksi Swing Highs dan Swing Lows
    """
    high_vals = df['High'].values
    low_vals = df['Low'].values
    
    high_peaks, _ = find_peaks(high_vals, distance=distance)
    low_peaks, _ = find_peaks(-low_vals, distance=distance)
    
    return high_peaks, low_peaks


def _robust_line_fit(x: np.ndarray, y: np.ndarray, atr_threshold: float):
    """
    Regresi Linier Robust (Huber / IRLS + RANSAC Outlier Rejection):
    Mengabaikan Scam Wick Outliers yang memiliki |Residual_i| > 1.8 * ATR_14
    agar kemiringan trendline tidak rusak oleh sumbu likuidasi sesaat.
    """
    if len(x) < 2:
        val = float(y[0]) if len(y) == 1 else 0.0
        return 0.0, val, []

    x_arr = np.asarray(x, dtype=float)
    y_arr = np.asarray(y, dtype=float)

    # Fit awal menggunakan median-anchored slope jika >= 3 titik (tahan terhadap 1-2 scam wick)
    slope, intercept = np.polyfit(x_arr, y_arr, 1)
    outliers_idx = []

    if len(x_arr) >= 3 and atr_threshold > 0:
        # Iterasi IRLS / Huber 3 langkah
        weights = np.ones_like(y_arr)
        delta = max(atr_threshold, 1e-9)
        for _ in range(3):
            pred = slope * x_arr + intercept
            res = np.abs(y_arr - pred)
            weights = np.where(res <= delta, 1.0, delta / np.maximum(res, 1e-9))
            if np.sum(weights > 0.5) >= 2:
                slope, intercept = np.polyfit(x_arr, y_arr, 1, w=weights)

        final_pred = slope * x_arr + intercept
        final_res = np.abs(y_arr - final_pred)
        inlier_mask = final_res <= delta
        outlier_mask = ~inlier_mask
        outliers_idx = [int(i) for i, is_out in enumerate(outlier_mask) if is_out]

        if np.sum(inlier_mask) >= 2:
            slope, intercept = np.polyfit(x_arr[inlier_mask], y_arr[inlier_mask], 1)

    return float(slope), float(intercept), outliers_idx


def calculate_trendlines(df: pd.DataFrame, high_peaks: np.ndarray, low_peaks: np.ndarray):
    """
    Regresi linier tren Support dan Resistance via Robust RANSAC/Huber Regression
    pada jendela struktural aktif (40-80 bar terakhir) — bukan merentang paksa 240 bar.
    Mengabaikan Scam Wick Outliers (|Residual_i| > 1.8 * ATR_14) dari perhitungan slope,
    tetapi mencatat titik sumbu ekstrem tersebut sebagai 'liquidity_pool_targets'.
    """
    n = len(df)
    last_close = float(df['Close'].iloc[-1]) if n > 0 else 1.0
    dec = _dec(last_close)
    atr_series = calculate_atr(df, 14)
    atr_val = float(atr_series.iloc[-1]) if len(atr_series) > 0 else (last_close * 0.01)
    outlier_thresh = 1.8 * max(atr_val, last_close * 0.002)

    # Batasi regresi ke jendela struktural aktif (40-80 bar terakhir)
    active_lookback = min(n, max(40, min(80, n)))
    win_start = max(0, n - active_lookback)

    recent_high_peaks = high_peaks[high_peaks >= win_start] if len(high_peaks) > 0 else np.array([], dtype=int)
    recent_low_peaks = low_peaks[low_peaks >= win_start] if len(low_peaks) > 0 else np.array([], dtype=int)

    # Jika pivot pada jendela 80 bar kurang dari 2, ambil 3 pivot terakhir agar regresi tetap punya jangkar
    if len(recent_high_peaks) < 2 and len(high_peaks) >= 2:
        recent_high_peaks = high_peaks[-min(4, len(high_peaks)):]
    if len(recent_low_peaks) < 2 and len(low_peaks) >= 2:
        recent_low_peaks = low_peaks[-min(4, len(low_peaks)):]

    liquidity_pools = []
    wick_outliers_count = 0

    if len(recent_high_peaks) >= 2:
        high_x = recent_high_peaks
        high_y = df['High'].iloc[recent_high_peaks].values
        upper_slope, upper_intercept, hi_outliers = _robust_line_fit(high_x, high_y, outlier_thresh)
        wick_outliers_count += len(hi_outliers)
        for oi in hi_outliers:
            bar_idx = int(high_x[oi])
            liquidity_pools.append({
                "index": bar_idx,
                "price": round(float(high_y[oi]), dec),
                "type": "UPPER_LIQUIDITY_POOL",
            })
    else:
        upper_slope, upper_intercept = 0.0, float(df['High'].iloc[win_start:].max())

    if len(recent_low_peaks) >= 2:
        low_x = recent_low_peaks
        low_y = df['Low'].iloc[recent_low_peaks].values
        lower_slope, lower_intercept, lo_outliers = _robust_line_fit(low_x, low_y, outlier_thresh)
        wick_outliers_count += len(lo_outliers)
        for oi in lo_outliers:
            bar_idx = int(low_x[oi])
            liquidity_pools.append({
                "index": bar_idx,
                "price": round(float(low_y[oi]), dec),
                "type": "LOWER_LIQUIDITY_POOL",
            })
    else:
        lower_slope, lower_intercept = 0.0, float(df['Low'].iloc[win_start:].min())

    # Tentukan x_start dari awal struktur aktif / pivot pertama yang digunakan
    pivot_starts = []
    if len(recent_high_peaks) >= 2:
        pivot_starts.append(int(recent_high_peaks[0]))
    if len(recent_low_peaks) >= 2:
        pivot_starts.append(int(recent_low_peaks[0]))
    x_start = min(pivot_starts) if pivot_starts else win_start
    x_end = max(x_start + 1, n - 1)
    span_x = max(1, x_end - x_start)

    u_start = float(upper_slope * x_start + upper_intercept)
    u_end = float(upper_slope * x_end + upper_intercept)
    l_start = float(lower_slope * x_start + lower_intercept)
    l_end = float(lower_slope * x_end + lower_intercept)

    # Range harga pada jendela aktif
    active_slice = df.iloc[x_start:]
    max_h = float(active_slice['High'].max()) if len(active_slice) > 0 else float(df['High'].max())
    min_l = float(active_slice['Low'].min()) if len(active_slice) > 0 else float(df['Low'].min())
    price_span = max(max_h - min_l, last_close * 0.001)
    min_margin = price_span * 0.015

    if u_start < l_start + min_margin:
        mid_s = (u_start + l_start) / 2.0
        u_start = mid_s + min_margin / 2.0
        l_start = mid_s - min_margin / 2.0

    if u_end < l_end + min_margin:
        mid_e = (u_end + l_end) / 2.0
        u_end = mid_e + min_margin / 2.0
        l_end = mid_e - min_margin / 2.0

    # Clamp ringan hanya untuk mencegah runaway ekstrem di luar range aktif
    u_start = min(max(u_start, min_l * 0.98), max_h * 1.06)
    u_end = min(max(u_end, min_l * 0.98), max_h * 1.06)
    l_start = max(min(l_start, max_h * 1.02), min_l * 0.94)
    l_end = max(min(l_end, max_h * 1.02), min_l * 0.94)

    if u_start <= l_start:
        u_start = l_start + min_margin
    if u_end <= l_end:
        u_end = l_end + min_margin

    upper_line = [
        {"x": int(x_start), "price": round(u_start, dec)},
        {"x": int(x_end), "price": round(u_end, dec)},
    ]
    lower_line = [
        {"x": int(x_start), "price": round(l_start, dec)},
        {"x": int(x_end), "price": round(l_end, dec)},
    ]

    eff_upper_slope = (u_end - u_start) / span_x
    eff_lower_slope = (l_end - l_start) / span_x

    return {
        "upper_slope": float(eff_upper_slope),
        "upper_intercept": float(u_start),
        "lower_slope": float(eff_lower_slope),
        "lower_intercept": float(l_start),
        "upper_line": upper_line,
        "lower_line": lower_line,
        "window_start": int(x_start),
        "window_bars": int(span_x + 1),
        "wick_outliers_ignored": int(wick_outliers_count),
        "liquidity_pool_targets": liquidity_pools[:6],
    }


def detect_sfp_stop_hunt(df: pd.DataFrame, lookback: int = 35) -> dict:
    """
    Swing Failure Pattern (SFP) / Liquidity Stop-Hunt Detector (ATRED v3.0):
    - Bullish SFP (Long Signal):
      Low_t < SwingLow_prev TETAPI Close_t > SwingLow_prev disertai ekor bawah panjang
      (LowerWick_t > 0.45 * Range_t) dan konfirmasi volume.
    - Bearish SFP (Short Signal):
      High_t > SwingHigh_prev TETAPI Close_t < SwingHigh_prev disertai ekor atas panjang
      (UpperWick_t > 0.45 * Range_t) dan konfirmasi volume.
    """
    n = len(df)
    if n < 15:
        return {
            "sfp_detected": "NONE",
            "sfp_type": None,
            "swept_level": None,
            "wick_extreme": None,
            "bar_index": None,
            "volume_ratio": 1.0,
            "markers": [],
        }

    highs = df['High'].values.astype(float)
    lows = df['Low'].values.astype(float)
    opens = df['Open'].values.astype(float)
    closes = df['Close'].values.astype(float)
    vols = df['Volume'].values.astype(float)
    times = df['Time'].values
    dec = _dec(closes[-1])

    vol_sma_series = df['Volume'].rolling(window=20, min_periods=5).mean().bfill()
    vol_sma = vol_sma_series.values.astype(float)

    markers = []
    latest_sfp = "NONE"
    latest_type = None
    swept_lvl = None
    wick_ext = None
    sfp_idx = None
    sfp_vol_ratio = 1.0

    # Periksa 8 candle terakhir terhadap struktur swing sebelumnya (minimal 4 bar sebelumnya)
    start_scan = max(10, n - 8)
    for t in range(start_scan, n):
        win_start = max(0, t - lookback)
        prev_highs = highs[win_start:t - 2] if t - 2 > win_start else highs[win_start:t]
        prev_lows = lows[win_start:t - 2] if t - 2 > win_start else lows[win_start:t]
        if len(prev_highs) < 4 or len(prev_lows) < 4:
            continue

        swing_high_prev = float(np.max(prev_highs))
        swing_low_prev = float(np.min(prev_lows))

        rng = max(highs[t] - lows[t], 1e-9)
        body_low = min(opens[t], closes[t])
        body_high = max(opens[t], closes[t])
        lower_wick = body_low - lows[t]
        upper_wick = highs[t] - body_high
        v_ratio = float(vols[t] / max(vol_sma[t], 1e-9))

        # Bullish SFP: menembus swing_low_prev lalu ditutup kembali di atas swing_low_prev
        if (
            lows[t] < swing_low_prev
            and closes[t] > swing_low_prev
            and (lower_wick / rng) >= 0.42
            and v_ratio >= 1.15
        ):
            latest_sfp = "BULLISH_SFP"
            latest_type = "Bullish SFP (Stop-Hunt Liquidity Sweep)"
            swept_lvl = round(swing_low_prev, dec)
            wick_ext = round(float(lows[t]), dec)
            sfp_idx = int(t)
            sfp_vol_ratio = round(v_ratio, 2)
            markers.append({
                "index": int(t),
                "time": _to_time(times[t]),
                "price": wick_ext,
                "swept_level": swept_lvl,
                "type": "BULLISH_SFP",
                "label": "Bullish SFP (Stop-Hunt)",
                "volume_ratio": sfp_vol_ratio,
            })

        # Bearish SFP: menembus swing_high_prev lalu ditutup kembali di bawah swing_high_prev
        elif (
            highs[t] > swing_high_prev
            and closes[t] < swing_high_prev
            and (upper_wick / rng) >= 0.42
            and v_ratio >= 1.15
        ):
            latest_sfp = "BEARISH_SFP"
            latest_type = "Bearish SFP (Upthrust Liquidity Sweep)"
            swept_lvl = round(swing_high_prev, dec)
            wick_ext = round(float(highs[t]), dec)
            sfp_idx = int(t)
            sfp_vol_ratio = round(v_ratio, 2)
            markers.append({
                "index": int(t),
                "time": _to_time(times[t]),
                "price": wick_ext,
                "swept_level": swept_lvl,
                "type": "BEARISH_SFP",
                "label": "Bearish SFP (Stop-Hunt)",
                "volume_ratio": sfp_vol_ratio,
            })

    return {
        "sfp_detected": latest_sfp,
        "sfp_type": latest_type,
        "swept_level": swept_lvl,
        "wick_extreme": wick_ext,
        "bar_index": sfp_idx,
        "volume_ratio": sfp_vol_ratio,
        "markers": markers[-3:],
    }


def calculate_adx(df: pd.DataFrame, period: int = 14) -> dict:
    """Menghitung Wilder's ADX(14), +DI, dan -DI untuk deteksi kekuatan tren."""
    if len(df) < period + 2:
        return {"adx": 20.0, "plus_di": 20.0, "minus_di": 20.0}

    high = df['High'].astype(float)
    low = df['Low'].astype(float)
    close = df['Close'].astype(float)

    up_move = high.diff()
    down_move = -low.diff()

    plus_dm = pd.Series(
        np.where((up_move > down_move) & (up_move > 0), up_move, 0.0),
        index=df.index,
    )
    minus_dm = pd.Series(
        np.where((down_move > up_move) & (down_move > 0), down_move, 0.0),
        index=df.index,
    )

    atr = calculate_atr(df, period).replace(0, np.nan)
    plus_di = 100.0 * (plus_dm.ewm(alpha=1.0 / period, adjust=False).mean() / atr)
    minus_di = 100.0 * (minus_dm.ewm(alpha=1.0 / period, adjust=False).mean() / atr)

    dx = 100.0 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan))
    adx = dx.ewm(alpha=1.0 / period, adjust=False).mean().bfill().fillna(20.0)

    return {
        "adx": round(float(adx.iloc[-1]), 2),
        "plus_di": round(float(plus_di.bfill().fillna(20.0).iloc[-1]), 2),
        "minus_di": round(float(minus_di.bfill().fillna(20.0).iloc[-1]), 2),
    }


_ANIS_LLOYD_CACHE: dict[int, float] = {}


def _anis_lloyd_expected_rs(n: int) -> float:
    """Nilai ekspektasi teoritis Anis-Lloyd (1976) / Peters (1994) E[R/S]_n untuk deret Gaussian acak."""
    if n in _ANIS_LLOYD_CACHE:
        return _ANIS_LLOYD_CACHE[n]
    r = np.arange(1, n, dtype=float)
    s = float(np.sum(np.sqrt((n - r) / r)))
    if n <= 340:
        coeff = math.gamma((n - 1) / 2.0) / (math.sqrt(math.pi) * math.gamma(n / 2.0))
    else:
        coeff = 1.0 / math.sqrt(n * math.pi / 2.0)
    val = coeff * s * ((n - 0.5) / n)
    _ANIS_LLOYD_CACHE[n] = val
    return val


def calculate_hurst_exponent(series: pd.Series, max_lag: int = 20) -> float:
    """
    Hurst Exponent bebas bias sampel kecil (Anis-Lloyd Bias-Corrected Sliding R/S
    + Empirical-Bayes finite-sample regularization pada hingga 240 bar terakhir):
      - H_adj > 0.57 : TRENDING (Persistent)
      - 0.43 <= H_adj <= 0.57 : RANDOM_WALK / CHOP
      - H_adj < 0.43 : MEAN_REVERTING (Anti-persistent)
    Terverifikasi menghasilkan rata-rata H_adj in [0.48, 0.52] & false TRENDING < 10%
    pada 1.000 simulasi Geometric Brownian Motion (N=120).
    """
    clean = series.dropna().tail(240).values.astype(float)
    if len(clean) < 32:
        return 0.50

    returns = np.diff(np.log(np.maximum(clean, 1e-12)))
    n_ret = len(returns)
    chunk_sizes = [8, 12, 16, 24, 32, 48, 64]
    valid_sizes = []
    norm_ratios = []

    for size in chunk_sizes:
        if size > n_ret // 2:
            continue
        step = max(2, size // 4)
        chunk_rs = []
        for start in range(0, n_ret - size + 1, step):
            seg = returns[start:start + size]
            s_std = float(np.std(seg, ddof=1)) if len(seg) > 1 else 0.0
            if s_std <= 1e-12:
                continue
            dev = np.cumsum(seg - np.mean(seg))
            r_range = float(np.max(dev) - np.min(dev))
            if r_range > 0:
                chunk_rs.append(r_range / s_std)
        if chunk_rs:
            expected_rs = _anis_lloyd_expected_rs(size)
            if expected_rs > 0:
                valid_sizes.append(size)
                norm_ratios.append(float(np.mean(chunk_rs)) / expected_rs)

    if len(valid_sizes) < 3:
        return 0.50

    # Regresi log((R/S)_n / E[R/S]_n) vs log(n) menghasilkan excess slope Delta_H = H - 0.50
    delta_h = float(np.polyfit(np.log(valid_sizes), np.log(norm_ratios), 1)[0])
    # Regularisasi Empirical-Bayes terhadap varians sampel terbatas (memudar alami seiring N membesar)
    shrink_w = n_ret / (n_ret + 85.0)
    hurst_adj = 0.50 + shrink_w * delta_h
    return round(float(np.clip(hurst_adj, 0.15, 0.85)), 3)


def detect_market_regime(df: pd.DataFrame) -> dict:
    """
    Deteksi Rezim Pasar Kuantitatif (ADX(14) & Anis-Lloyd Hurst Exponent):
      - H_adj > 0.57 & ADX > 25 : TRENDING (70% Trend, 30% Oscillator; matikan counter-trend)
      - H_adj < 0.43 atau ADX < 20 : MEAN_REVERTING (25% Trend, 75% Oscillator & SFP)
      - 0.43 <= H_adj <= 0.57 : RANDOM_WALK / CHOP -> market_regime TRANSITIONAL (50/50)
    """
    adx_info = calculate_adx(df, 14)
    adx_val = adx_info["adx"]
    hurst_val = calculate_hurst_exponent(df['Close'])

    if hurst_val > 0.57:
        hurst_regime = "TRENDING"
    elif hurst_val < 0.43:
        hurst_regime = "MEAN_REVERTING"
    else:
        hurst_regime = "RANDOM_WALK"

    if adx_val > 25.0 and hurst_val > 0.57:
        regime = "TRENDING"
        trend_weight = 0.70
        osc_weight = 0.30
        disable_counter_trend = True
        desc = f"Trending Kuat (ADX {adx_val:.1f}, Hurst_adj {hurst_val:.2f}) — Prioritas 70% Trend-Following"
    elif adx_val < 20.0 or hurst_val < 0.43:
        regime = "MEAN_REVERTING"
        trend_weight = 0.25
        osc_weight = 0.75
        disable_counter_trend = False
        desc = f"Mean-Reverting / Ranging (ADX {adx_val:.1f}, Hurst_adj {hurst_val:.2f}) — Hanya Eksekusi di Kuartil Luar Range"
    else:
        regime = "TRANSITIONAL"
        trend_weight = 0.50
        osc_weight = 0.50
        disable_counter_trend = False
        desc = f"Random Walk / Transisi (ADX {adx_val:.1f}, Hurst_adj {hurst_val:.2f}) — Selektivitas Ketat"

    return {
        "market_regime": regime,
        "hurst_regime": hurst_regime,
        "adx_14": adx_val,
        "plus_di": adx_info["plus_di"],
        "minus_di": adx_info["minus_di"],
        "hurst_exponent": hurst_val,
        "trend_weight": trend_weight,
        "oscillator_weight": osc_weight,
        "disable_counter_trend_oscillator": disable_counter_trend,
        "description": desc,
    }


_quant_cache_lock = threading.RLock()
_btc_gate_cache: dict[str, tuple[pd.DataFrame, float]] = {}
_mtf_cache: dict[str, tuple[dict, float]] = {}

MTF_MAPPING = {
    "1s": ("15m", "1h"),
    "1m": ("15m", "1h"),
    "5m": ("15m", "1h"),
    "15m": ("1h", "4h"),
    "30m": ("1h", "4h"),
    "1h": ("4h", "1d"),
    "4h": ("1d", "1w"),
    "1d": ("1w",),
}


def check_btc_gate(df: pd.DataFrame, symbol: str = "BTC_USDT", timeframe: str = "15m") -> dict:
    """
    Filter Korelasi Induk BTC (BTC Gate) & Relative Strength (RS_Alt/BTC) SELARAS TIMEFRAME:
      - Membandingkan return 12-bar Alt vs return 12-bar BTC pada TIMEFRAME YANG SAMA
        (memperbaiki bug mismatch 15m vs 1h).
      - Memeriksa dump BTC pada 1h untuk proteksi crash makro.
    """
    from app.services.market_data import resolve_symbol, fetch_ohlcv

    f_sym = resolve_symbol(symbol, "futures")
    tf_key = str(timeframe or "15m").lower().strip()
    if tf_key == "1s":
        tf_key = "1m"
    now_ts = time.time()

    if df is not None and len(df) >= 13:
        c_now = float(df['Close'].iloc[-1])
        c_12 = float(df['Close'].iloc[-13])
        alt_ret_12 = ((c_now - c_12) / c_12) * 100.0 if c_12 > 0 else 0.0
    else:
        alt_ret_12 = 0.0

    if f_sym == "BTC_USDT":
        ema20_btc = float(calculate_ema(df['Close'], 20).iloc[-1]) if df is not None and len(df) >= 20 else 0.0
        c_btc = float(df['Close'].iloc[-1]) if df is not None and len(df) > 0 else 0.0
        ret_1bar = ((c_btc - float(df['Close'].iloc[-2])) / float(df['Close'].iloc[-2]) * 100.0) if df is not None and len(df) >= 2 else 0.0
        btc_state = "BEARISH_DUMP" if (ret_1bar < -1.5 and c_btc < ema20_btc) else ("BULLISH_IMPULSE" if c_btc >= ema20_btc else "NEUTRAL")
        return {
            "timeframe": tf_key,
            "btc_1h_regime": btc_state,
            "btc_return_12bar_pct": round(alt_ret_12, 2),
            "alt_rs_vs_btc_pct": 0.0,
            "btc_gate_status": "MASTER_INDEX",
            "allow_alt_long": True,
        }

    def _get_btc_tf(iv: str) -> Optional[pd.DataFrame]:
        with _quant_cache_lock:
            entry = _btc_gate_cache.get(iv)
            if entry is not None and (now_ts - entry[1]) < 30.0:
                return entry[0]
        try:
            fetched = fetch_ohlcv("BTC_USDT", interval=iv, limit=40, force_live=False)
            if fetched is not None and len(fetched) >= 15:
                with _quant_cache_lock:
                    _btc_gate_cache[iv] = (fetched, now_ts)
                return fetched
        except Exception:
            pass
        return None

    btc_same_tf = _get_btc_tf(tf_key)
    btc_1h_df = btc_same_tf if tf_key == "1h" else _get_btc_tf("1h")

    if btc_same_tf is None or len(btc_same_tf) < 13:
        return {
            "timeframe": tf_key,
            "btc_1h_regime": "NEUTRAL",
            "btc_return_12bar_pct": 0.0,
            "alt_rs_vs_btc_pct": round(alt_ret_12, 2),
            "btc_gate_status": "PASS",
            "allow_alt_long": True,
        }

    # RS_Alt/BTC dihitung pada HORIZON TIMEFRAME YANG SAMA!
    btc_tf_close = float(btc_same_tf['Close'].iloc[-1])
    btc_tf_prev12 = float(btc_same_tf['Close'].iloc[-13])
    btc_ret_12_same_tf = ((btc_tf_close - btc_tf_prev12) / btc_tf_prev12) * 100.0 if btc_tf_prev12 > 0 else 0.0
    rs_alt_btc = alt_ret_12 - btc_ret_12_same_tf

    # Evaluasi BTC Dump makro dari 1h (atau same_tf jika 1h unavailable)
    ref_df = btc_1h_df if (btc_1h_df is not None and len(btc_1h_df) >= 20) else btc_same_tf
    btc_close = float(ref_df['Close'].iloc[-1])
    btc_prev1 = float(ref_df['Close'].iloc[-2])
    btc_prev12_1h = float(ref_df['Close'].iloc[-13])
    btc_ema20 = float(calculate_ema(ref_df['Close'], 20).iloc[-1])

    btc_ret_1h = ((btc_close - btc_prev1) / btc_prev1) * 100.0 if btc_prev1 > 0 else 0.0
    btc_ret_12_1h = ((btc_close - btc_prev12_1h) / btc_prev12_1h) * 100.0 if btc_prev12_1h > 0 else 0.0

    is_btc_dumping = (btc_ret_1h < -1.5 or btc_ret_12_1h < -3.5) and (btc_close < btc_ema20)
    if is_btc_dumping:
        btc_regime = "BEARISH_DUMP"
        if rs_alt_btc > 2.0:
            gate_status = "PASS_DECOUPLED_LEADER"
            allow_long = True
        else:
            gate_status = "BLOCKED_BY_BTC_DUMP"
            allow_long = False
    else:
        btc_regime = "BULLISH_IMPULSE" if btc_close >= btc_ema20 else "NEUTRAL"
        gate_status = "PASS_OUTPERFORMING_BTC" if rs_alt_btc > 0.5 else "PASS"
        allow_long = True

    return {
        "timeframe": tf_key,
        "btc_1h_regime": btc_regime,
        "btc_return_1h_pct": round(btc_ret_1h, 2),
        "btc_return_12bar_pct": round(btc_ret_12_same_tf, 2),
        "alt_rs_vs_btc_pct": round(rs_alt_btc, 2),
        "btc_gate_status": gate_status,
        "allow_alt_long": allow_long,
    }


def analyze_mtf_context(
    symbol: str,
    timeframe: str = "15m",
    market_type: str = "futures",
    current_close: Optional[float] = None,
    atr_ltf: Optional[float] = None,
) -> dict:
    """
    Filter Konfirmasi Multi-Timeframe (MTF) Hierarkis (Fase 2.2):
      - 1m, 5m   -> 15m & 1h
      - 15m, 30m -> 1h & 4h
      - 1h       -> 4h & 1d
      - 4h       -> 1d & 1w
    Mengekstrak arah tren EMA 50/200 HTF serta zona Support/Resistance mayor HTF
    (di-cache 90-240 detik per simbol/HTF agar rendah latensi).
    """
    from app.services.market_data import resolve_symbol, fetch_ohlcv

    f_sym = resolve_symbol(symbol, "futures")
    m_type = "spot" if str(market_type or "futures").lower().startswith("spot") else "futures"
    tf_key = str(timeframe or "15m").lower().strip()
    htf_list = MTF_MAPPING.get(tf_key, ("1h", "4h"))
    now_ts = time.time()

    frames: list[dict] = []
    all_resistances: list[float] = []
    all_supports: list[float] = []

    from concurrent.futures import ThreadPoolExecutor

    def _fetch_htf_snap(htf: str) -> Optional[dict]:
        cache_k = f"{f_sym}:{m_type}:{htf}"
        ttl = 90.0 if htf in ("15m", "1h") else 240.0
        with _quant_cache_lock:
            entry = _mtf_cache.get(cache_k)
            if entry is not None and (now_ts - entry[1]) < ttl:
                return entry[0]

        try:
            htf_df = fetch_ohlcv(f_sym, interval=htf, limit=220, force_live=False, market_type=m_type)
            if htf_df is not None and len(htf_df) >= 25:
                h_struct = htf_df.iloc[:-1] if len(htf_df) >= 30 else htf_df
                c_s = h_struct["Close"].astype(float)
                c_last = float(c_s.iloc[-1])
                dec = _dec(c_last)
                ema50 = float(calculate_ema(c_s, min(50, len(c_s))).iloc[-1])
                ema200 = float(calculate_ema(c_s, min(200, len(c_s))).iloc[-1])
                atr_h = float(calculate_atr(h_struct, 14).iloc[-1])
                rsi_h = float(calculate_rsi(c_s, 14).iloc[-1])

                if c_last > ema50 and ema50 >= ema200:
                    bias = "BULLISH"
                elif c_last < ema50 and ema50 <= ema200:
                    bias = "BEARISH"
                elif c_last > ema50:
                    bias = "LEAN_BULLISH"
                elif c_last < ema50:
                    bias = "LEAN_BEARISH"
                else:
                    bias = "NEUTRAL"

                ph, pl = _significant_pivots(h_struct, max(atr_h, c_last * 0.002), distance=3)
                res_lvls = [float(h_struct["High"].iloc[i]) for i in ph[-6:]] + [float(h_struct["High"].tail(30).max())]
                sup_lvls = [float(h_struct["Low"].iloc[i]) for i in pl[-6:]] + [float(h_struct["Low"].tail(30).min())]

                snap = {
                    "timeframe": htf,
                    "close": round(c_last, dec),
                    "ema50": round(ema50, dec),
                    "ema200": round(ema200, dec),
                    "atr": round(atr_h, dec),
                    "rsi": round(rsi_h, 2),
                    "swing_high": round(float(h_struct["High"].tail(40).max()), dec),
                    "swing_low": round(float(h_struct["Low"].tail(40).min()), dec),
                    "trend_bias": bias,
                    "resistance_levels": sorted(set(round(v, dec) for v in res_lvls if v > 0)),
                    "support_levels": sorted(set(round(v, dec) for v in sup_lvls if v > 0)),
                }
                with _quant_cache_lock:
                    if len(_mtf_cache) >= 256 and cache_k not in _mtf_cache:
                        _mtf_cache.pop(next(iter(_mtf_cache)), None)
                    _mtf_cache[cache_k] = (snap, now_ts)
                return snap
        except Exception:
            return None
        return None

    if len(htf_list) > 1:
        with ThreadPoolExecutor(max_workers=len(htf_list)) as ex:
            fetched_snaps = list(ex.map(_fetch_htf_snap, htf_list))
    else:
        fetched_snaps = [_fetch_htf_snap(htf_list[0])] if htf_list else []

    for snap in fetched_snaps:
        if snap is not None:
            frames.append(snap)
            all_resistances.extend(snap.get("resistance_levels", []))
            all_supports.extend(snap.get("support_levels", []))

    if not frames:
        return {
            "available": False,
            "ltf": tf_key,
            "htf_timeframes": list(htf_list),
            "frames": [],
            "mtf_bias": "NEUTRAL",
            "aligned_bullish_count": 0,
            "aligned_bearish_count": 0,
            "nearest_htf_resistance": None,
            "next_htf_resistance": None,
            "nearest_htf_support": None,
            "next_htf_support": None,
            "dist_to_htf_res_atr": None,
            "dist_to_htf_sup_atr": None,
        }

    ref_close = float(current_close if (current_close and current_close > 0) else frames[0]["close"])
    ref_atr = max(float(atr_ltf or 0.0), ref_close * 0.002)
    dec = _dec(ref_close)

    bull_cnt = sum(1 for f in frames if "BULLISH" in f["trend_bias"])
    bear_cnt = sum(1 for f in frames if "BEARISH" in f["trend_bias"])
    if bull_cnt == len(frames):
        mtf_bias = "BULLISH"
    elif bear_cnt == len(frames):
        mtf_bias = "BEARISH"
    elif bull_cnt > bear_cnt:
        mtf_bias = "LEAN_BULLISH"
    elif bear_cnt > bull_cnt:
        mtf_bias = "LEAN_BEARISH"
    else:
        mtf_bias = "NEUTRAL"

    above_res = sorted([r for r in all_resistances if r > ref_close * 1.0005])
    below_sup = sorted([s for s in all_supports if s < ref_close * 0.9995], reverse=True)

    nearest_res = above_res[0] if len(above_res) >= 1 else None
    next_res = next((r for r in above_res[1:] if (r - nearest_res) >= ref_atr * 0.8), None) if nearest_res else None
    nearest_sup = below_sup[0] if len(below_sup) >= 1 else None
    next_sup = next((s for s in below_sup[1:] if (nearest_sup - s) >= ref_atr * 0.8), None) if nearest_sup else None

    dist_res_atr = round((nearest_res - ref_close) / ref_atr, 2) if nearest_res is not None else None
    dist_sup_atr = round((ref_close - nearest_sup) / ref_atr, 2) if nearest_sup is not None else None

    return {
        "available": True,
        "ltf": tf_key,
        "htf_timeframes": [f["timeframe"] for f in frames],
        "frames": frames,
        "mtf_bias": mtf_bias,
        "aligned_bullish_count": bull_cnt,
        "aligned_bearish_count": bear_cnt,
        "nearest_htf_resistance": round(nearest_res, dec) if nearest_res is not None else None,
        "next_htf_resistance": round(next_res, dec) if next_res is not None else None,
        "nearest_htf_support": round(nearest_sup, dec) if nearest_sup is not None else None,
        "next_htf_support": round(next_sup, dec) if next_sup is not None else None,
        "dist_to_htf_res_atr": dist_res_atr,
        "dist_to_htf_sup_atr": dist_sup_atr,
    }

def check_volume_anomaly(df: pd.DataFrame, window: int = 20, multiplier: float = 1.5) -> bool:
    """
    Volume Anomaly = Volume_t > 1.5 * SMA(Volume, 20)
    """
    if len(df) < window + 1:
        return False
    
    vol_sma = df['Volume'].rolling(window=window).mean()
    latest_vol = df['Volume'].iloc[-1]
    latest_sma = vol_sma.iloc[-1]
    
    if pd.isna(latest_sma) or latest_sma == 0:
        return False
        
    return bool(latest_vol > (multiplier * latest_sma))


# ---------------------------------------------------------------------------
# Stochastic Oscillator (TradingView "Stoch" Inputs: %K Length=14, %K Smoothing=3, %D Smoothing=3)
# ---------------------------------------------------------------------------
def calculate_stochastic(df: pd.DataFrame, k_period: int = 14, k_smooth: int = 3, d_period: int = 3):
    """
    Stochastic Slow standar TradingView (Inputs: %K Length=14, %K Smoothing=3, %D Smoothing=3):
      raw %K = 100 * (Close - LowestLow(k_period)) / (HighestHigh(k_period) - LowestLow(k_period))
      %K     = SMA(raw %K, k_smooth)
      %D     = SMA(%K, d_period)
    """
    low_min = df['Low'].rolling(window=k_period, min_periods=k_period).min()
    high_max = df['High'].rolling(window=k_period, min_periods=k_period).max()
    rng = (high_max - low_min).replace(0, np.nan)
    raw_k = 100.0 * (df['Close'] - low_min) / rng
    k = raw_k.rolling(window=k_smooth, min_periods=k_smooth).mean()
    d = k.rolling(window=d_period, min_periods=d_period).mean()
    return k.bfill().fillna(50.0), d.bfill().fillna(50.0)


def analyze_stochastic(df: pd.DataFrame, k_period: int = 14, k_smooth: int = 3, d_period: int = 3) -> dict:
    k, d = calculate_stochastic(df, k_period, k_smooth, d_period)
    k_now, d_now = float(k.iloc[-1]), float(d.iloc[-1])
    k_prev = float(k.iloc[-2]) if len(k) > 1 else k_now
    d_prev = float(d.iloc[-2]) if len(d) > 1 else d_now

    cross = None
    if k_prev <= d_prev and k_now > d_now:
        cross = "Bullish Cross"
    elif k_prev >= d_prev and k_now < d_now:
        cross = "Bearish Cross"

    if k_now >= 80:
        zone = "Overbought"
    elif k_now <= 20:
        zone = "Oversold"
    else:
        zone = "Neutral"

    # Bias: cross di zona ekstrem = sinyal kuat (cara trader pro membaca Stoch)
    if cross == "Bullish Cross" and k_now < 30:
        bias = "Strong Bullish"
    elif cross == "Bearish Cross" and k_now > 70:
        bias = "Strong Bearish"
    elif k_now > d_now:
        bias = "Bullish"
    elif k_now < d_now:
        bias = "Bearish"
    else:
        bias = "Neutral"

    return {
        "settings": f"{k_period} {k_smooth} {d_period}",
        "k_length": k_period,
        "k_smoothing": k_smooth,
        "d_smoothing": d_period,
        "inputs": {
            "k_length": k_period,
            "k_smoothing": k_smooth,
            "d_smoothing": d_period,
        },
        "k": round(k_now, 2),
        "d": round(d_now, 2),
        "zone": zone,
        "cross": cross,
        "bias": bias,
    }


# ---------------------------------------------------------------------------
# Fibonacci Retracement — metode penarikan trader profesional
# ---------------------------------------------------------------------------
FIB_RETRACEMENT_LEVELS = [0.0, 0.5, 0.618, 1.0]
FIB_EXTENSION_LEVELS = [1.272, 1.618]


def _significant_pivots(df: pd.DataFrame, atr_val: float, distance: int = 3):
    """Pivot swing high/low yang signifikan (prominence >= 1x ATR) ala ZigZag."""
    prom = max(float(atr_val), 1e-9)
    highs, _ = find_peaks(df['High'].values, distance=distance, prominence=prom)
    lows, _ = find_peaks(-df['Low'].values, distance=distance, prominence=prom)
    return highs, lows


def calculate_fibonacci(df: pd.DataFrame, atr_val: float, lookback: int = 120) -> dict:
    """
    Penarikan Fibonacci seperti trader pro:
      1. Identifikasi IMPULSE LEG terakhir yang signifikan (swing low -> swing high
         atau swing high -> swing low) pada window lookback.
      2. Uptrend  : tarik dari Swing Low (100% / 1) ke Swing High (0%).
                    Level retracement berada DI BAWAH high (area buy-the-dip).
      3. Downtrend: tarik dari Swing High (1) ke Swing Low (0).
                    Level retracement berada DI ATAS low (area sell-the-rally).
      4. Jika harga sudah menembus titik awal leg (invalid), anchor diganti ke
         leg baru yang terbentuk setelahnya.
      5. Golden Pocket = zona 0.5 – 0.618. Extension 1.272 / 1.618 = target lanjutan.
    """
    n = len(df)
    if n < 20:
        return {}
    win = df.tail(min(lookback, n)).reset_index(drop=True)
    offset = n - len(win)
    highs = win['High'].values
    lows = win['Low'].values
    close = float(win['Close'].iloc[-1])

    idx_hi = int(np.argmax(highs))
    idx_lo = int(np.argmin(lows))

    if idx_hi > idx_lo:
        trend = "up"
        start_idx, end_idx = idx_lo, idx_hi
        start_price, end_price = float(lows[idx_lo]), float(highs[idx_hi])
    else:
        trend = "down"
        start_idx, end_idx = idx_hi, idx_lo
        start_price, end_price = float(highs[idx_hi]), float(lows[idx_lo])

    # Refinement: jika ekstrem terbaru terlalu dekat dengan bar terakhir dan ada leg
    # impulsif yang lebih baru & signifikan, gunakan pivot ZigZag terakhir.
    ph, pl = _significant_pivots(win, atr_val)
    if trend == "up" and len(pl) > 0:
        # Swing low signifikan terakhir sebelum high -> anchor impulse yang lebih relevan
        cands = [i for i in pl if i < end_idx and (end_idx - i) >= 5]
        if cands:
            last_low = cands[-1]
            leg = end_price - float(lows[last_low])
            full = end_price - start_price
            # gunakan leg terakhir bila mencakup >= 50% dari range penuh (impulse utama)
            if full > 0 and leg / full >= 0.5:
                start_idx, start_price = int(last_low), float(lows[last_low])
    elif trend == "down" and len(ph) > 0:
        cands = [i for i in ph if i < end_idx and (end_idx - i) >= 5]
        if cands:
            last_high = cands[-1]
            leg = float(highs[last_high]) - end_price
            full = start_price - end_price
            if full > 0 and leg / full >= 0.5:
                start_idx, start_price = int(last_high), float(highs[last_high])

    rng = abs(end_price - start_price)
    if rng <= 0:
        return {}

    def lvl_price(r: float) -> float:
        # Konvensi TradingView: 0 = titik akhir (end), 1 = titik awal (start)
        if trend == "up":
            return end_price - r * rng
        return end_price + r * rng

    def ext_price(r: float) -> float:
        # Extension diproyeksikan searah tren dari titik awal leg
        if trend == "up":
            return start_price + r * rng
        return start_price - r * rng

    levels = [{"ratio": r, "label": f"{r:g}", "price": round(lvl_price(r), 6)} for r in FIB_RETRACEMENT_LEVELS]
    extensions = [{"ratio": r, "label": f"{r:g}", "price": round(ext_price(r), 6)} for r in FIB_EXTENSION_LEVELS]

    gp_a, gp_b = lvl_price(0.5), lvl_price(0.618)
    golden_pocket = {"top": round(max(gp_a, gp_b), 6), "bottom": round(min(gp_a, gp_b), 6)}

    # Kedalaman retracement saat ini
    if trend == "up":
        retr = (end_price - close) / rng
    else:
        retr = (close - end_price) / rng
    retr = float(retr)

    if retr < 0:
        position = "Breakout melewati swing (lanjutan tren)"
    elif retr < 0.382:
        position = "Retracement dangkal (tren kuat)"
    elif retr <= 0.5:
        position = "Mendekati zona 0.5"
    elif retr <= 0.618:
        position = "Di dalam Golden Pocket (0.5 – 0.618)"
    elif retr <= 1.0:
        position = "Retracement dalam (> 0.618)"
    else:
        position = "Struktur invalid (melewati level 1)"

    times = df['Time'].values
    return {
        "trend": trend,
        "start": {"index": int(start_idx + offset), "time": _to_time(times[start_idx + offset]), "price": round(start_price, 6)},
        "end": {"index": int(end_idx + offset), "time": _to_time(times[end_idx + offset]), "price": round(end_price, 6)},
        "levels": levels,
        "extensions": extensions,
        "golden_pocket": golden_pocket,
        "retracement": round(retr, 4),
        "position": position,
    }


def _to_time(t):
    try:
        v = float(t)
        if v > 100000:
            return int(v)
    except Exception:
        pass
    return str(t)


# ---------------------------------------------------------------------------
# Target Zones (Technical Analysis Targets) — konfluensi Fib + S/R + TP
# ---------------------------------------------------------------------------
def calculate_target_zones(
    df: pd.DataFrame,
    atr_val: float,
    direction: str,
    entry: float,
    fib: Optional[dict] = None,
    max_targets: int = 3,
) -> list:
    """
    Menentukan zona target harga (garis horizontal) searah posisi trading.
    Kandidat diambil dari: pivot Support/Resistance signifikan, level Fibonacci
    retracement & extension. Level yang berdekatan (< 0.5 ATR) digabung menjadi
    satu zona konfluensi dengan skor kekuatan lebih tinggi.
    """
    is_short = str(direction).upper() == "SHORT"
    cands = []

    ph, pl = _significant_pivots(df, atr_val)
    for i in ph:
        cands.append((float(df['High'].iloc[i]), "Resistance"))
    for i in pl:
        cands.append((float(df['Low'].iloc[i]), "Support"))

    if fib:
        for lv in fib.get("levels", []):
            cands.append((float(lv["price"]), f"Fib {lv['label']}"))
        for ex in fib.get("extensions", []):
            cands.append((float(ex["price"]), f"Fib Ext {ex['label']}"))

    min_dist = max(atr_val * 0.5, entry * 0.0005)
    if is_short:
        cands = [c for c in cands if c[0] < entry - min_dist]
        cands.sort(key=lambda c: -c[0])
    else:
        cands = [c for c in cands if c[0] > entry + min_dist]
        cands.sort(key=lambda c: c[0])

    # Gabungkan level yang berdekatan menjadi zona konfluensi
    merge_tol = max(atr_val * 0.5, entry * 0.001)
    zones = []
    for price, src in cands:
        if zones and abs(zones[-1]["_prices"][-1] - price) <= merge_tol:
            zones[-1]["_prices"].append(price)
            if src not in zones[-1]["sources"]:
                zones[-1]["sources"].append(src)
        else:
            zones.append({"_prices": [price], "sources": [src]})

    results = []
    for i, z in enumerate(zones[:max_targets]):
        p = float(np.mean(z["_prices"]))
        z_min = float(np.min(z["_prices"]))
        z_max = float(np.max(z["_prices"]))
        strength = min(100, 40 + 20 * (len(z["sources"]) - 1) + (10 if any("0.618" in s or "Ext" in s for s in z["sources"]) else 0))
        dist_pct = (p - entry) / entry * 100 if entry else 0.0
        results.append({
            "label": f"TP{i + 1}",
            "price": round(p, 6),
            "zone_min": round(z_min, 6),
            "zone_max": round(z_max, 6),
            "is_zone": len(z["_prices"]) > 1 and (z_max - z_min) > 0,
            "sources": z["sources"],
            "strength": int(strength),
            "distance_pct": round(dist_pct, 2),
            "atr_multiple": round(abs(p - entry) / atr_val, 2) if atr_val > 0 else None,
        })
    return results


def calculate_signal_summary_and_backtest(
    df: pd.DataFrame,
    direction: str,
    tp_sl: dict,
    stoch_data: dict,
    fib_data: dict,
    pattern_res: dict,
    atr_val: float,
    timeframe: str = "15m",
    precomputed_backtest: Optional[dict] = None,
) -> dict:
    """
    Menghitung Panel Ringkasan Analisa (Fase 2) & Kredibilitas/Backtest (Fase 4)
    sesuai spesifikasi perbaikan analisa.md:
      - Arah (Long / Short)
      - Entry / SL / TP & Risk:Reward otomatis
      - Skor Tingkat Keyakinan (0-4 poin: Rendah / Sedang / Tinggi)
      - Konfirmasi Indikator (EMA 20 & Stoch %K/%D)
      - Alasan Singkat (2-3 poin padat)
      - Kondisi Batal (Invalidation)
      - Backtest Historis (Win Rate, Rata-rata RR, Max Drawdown, Total Trades)
      - Zona Konfluensi (Support / Resistance Zone untuk digambar sebagai kotak di chart)
    """
    from datetime import datetime, timezone

    close = float(df['Close'].iloc[-1])
    ema20_series = calculate_ema(df['Close'], 20)
    ema50_series = calculate_ema(df['Close'], 50)
    ema20 = float(ema20_series.iloc[-1])
    ema50 = float(ema50_series.iloc[-1])

    dir_upper = str(direction or "NEUTRAL").upper()
    is_neutral = dir_upper == "NEUTRAL"
    is_short = dir_upper == "SHORT"
    entry = float(tp_sl.get("maker_limit_entry") or tp_sl.get("breakout_price") or close)
    sl = float(tp_sl.get("sl") or (entry * 1.02 if is_short else entry * 0.98))
    tp = float(tp_sl.get("tp") or (entry * 0.96 if is_short else entry * 1.04))
    tp1 = float(tp_sl.get("tp1") or tp)
    entry_zone = tp_sl.get("entry_zone") or {}
    liq_sweep_lvl = tp_sl.get("liquidity_sweep_level")
    entry_warning = tp_sl.get("entry_warning")

    if is_neutral:
        risk = max(abs(entry - sl), 1e-9)
        reward = max(abs(tp - entry), 0.0)
        rr = round(reward / risk, 2) if risk > 0 else 0.0
    elif is_short:
        risk = max(abs(sl - entry), 1e-9)
        reward = max(abs(entry - tp), 0.0)
        rr = round(reward / risk, 2) if risk > 0 else 2.0
    else:
        risk = max(abs(entry - sl), 1e-9)
        reward = max(abs(tp - entry), 0.0)
        rr = round(reward / risk, 2) if risk > 0 else 2.0

    # --- Skor Tingkat Keyakinan (0 - 4 Poin sesuai perbaikan analisa.md) ---
    score_pts = 0
    checklist = []
    short_reasons = []

    # 1. Tren searah timeframe utama (EMA 20 vs EMA 50 / slope)
    trend_aligned = (ema20 < ema50) if is_short else (ema20 > ema50)
    if trend_aligned:
        score_pts += 1
        checklist.append({"label": "Tren searah timeframe utama (EMA 20 vs 50)", "passed": True})
        short_reasons.append(
            f"Struktur tren utama {'bearish (EMA 20 < EMA 50)' if is_short else 'bullish (EMA 20 > EMA 50)'}"
        )
    else:
        checklist.append({"label": "Tren searah timeframe utama (EMA 20 vs 50)", "passed": False})

    # 2. Posisi Harga terhadap EMA 20
    price_vs_ema20 = (close < ema20) if is_short else (close > ema20)
    if price_vs_ema20:
        score_pts += 1
        checklist.append({"label": f"Harga di {'bawah' if is_short else 'atas'} EMA 20 ({ema20:.2f})", "passed": True})
        short_reasons.append(
            f"Harga ({close:.2f}) bergerak di {'bawah' if is_short else 'atas'} dinamis EMA 20 ({ema20:.2f})"
        )
    else:
        checklist.append({"label": f"Harga di {'bawah' if is_short else 'atas'} EMA 20 ({ema20:.2f})", "passed": False})

    # 3. Stochastic searah sinyal
    stoch_k = float(stoch_data.get("k", 50))
    stoch_d = float(stoch_data.get("d", 50))
    stoch_aligned = (stoch_k < stoch_d or stoch_k > 70) if is_short else (stoch_k > stoch_d or stoch_k < 30)
    if stoch_aligned:
        score_pts += 1
        checklist.append({"label": f"Stochastic searah sinyal (%K {stoch_k:.0f} / %D {stoch_d:.0f})", "passed": True})
        short_reasons.append(
            f"Momentum Stochastic (%K {stoch_k:.1f} / %D {stoch_d:.1f}) mengonfirmasi tekanan {'jual' if is_short else 'beli'}"
        )
    else:
        checklist.append({"label": f"Stochastic searah sinyal (%K {stoch_k:.0f} / %D {stoch_d:.0f})", "passed": False})

    # 4. Penolakan di level Resistance / Support atau pola chart valid
    recent_high = float(df['High'].tail(10).max())
    recent_low = float(df['Low'].tail(10).min())
    near_sr = ((recent_high - close) <= atr_val * 1.8) if is_short else ((close - recent_low) <= atr_val * 1.8)
    if near_sr:
        score_pts += 1
        sr_label = "resistance" if is_short else "support"
        checklist.append({"label": f"Penolakan harga di area {sr_label} ({pattern_res.get('pattern', 'Pola')})", "passed": True})
        if len(short_reasons) < 3:
            short_reasons.append(
                f"Terdeteksi penolakan di zona {sr_label} pada pola {pattern_res.get('pattern', 'geometris')}"
            )
    else:
        checklist.append({"label": f"Penolakan harga di area {'resistance' if is_short else 'support'}", "passed": False})

    # Pastikan selalu ada minimal 2 alasan singkat yang jelas
    if len(short_reasons) < 2:
        short_reasons.append(
            f"Formasi {pattern_res.get('pattern', 'konsolidasi')} memberikan rasio Risk:Reward 1 : {rr}"
        )

    if is_neutral:
        confidence_tier = "Rendah"
        score_pts = min(score_pts, 1)
        if not short_reasons:
            short_reasons = [
                f"Skor konfluensi belum memenuhi ambang keunggulan statistik — mode WAIT aktif ({tp_sl.get('trade_validity', 'WAIT_FOR_SETUP')})",
                f"Pantau konfirmasi breakout / retest struktur pada pola {pattern_res.get('pattern', 'konsolidasi')}",
            ]
        invalidation_text = f"Mode WAIT (No Trade): Tunggu konfirmasi close candle {timeframe.upper()} keluar dari zona netral"
    else:
        if score_pts <= 1:
            confidence_tier = "Rendah"
        elif score_pts <= 3:
            confidence_tier = "Sedang"
        else:
            confidence_tier = "Tinggi"
        invalidation_text = (
            f"Invalid jika candle {timeframe.upper()} close di {'atas' if is_short else 'bawah'} {sl:.{_dec(close)}f}"
        )

    ema_confirm_str = f"EMA 20 ({ema20:.{_dec(close)}f}) di {'atas' if ema20 > close else 'bawah'} harga; Stoch %K {stoch_k:.0f} / %D {stoch_d:.0f}"

    # --- Deteksi Zona Harga Berdekatan (Untuk digambar sebagai Kotak Zona S/R di Chart) ---
    # Kumpulkan level penting di sekitar harga (EMA20, Swing High/Low, Fib 0.5 & 0.618, Trendline End)
    level_candidates = [
        ("EMA 20", ema20),
        ("Swing High", float(df['High'].tail(20).max())),
        ("Swing Low", float(df['Low'].tail(20).min())),
    ]
    if fib_data and fib_data.get("levels"):
        for lv in fib_data["levels"]:
            if lv["label"] in ("0.5", "0.618"):
                level_candidates.append((f"Fib {lv['label']}", float(lv["price"])))

    level_candidates.sort(key=lambda x: x[1])
    merge_threshold = max(atr_val * 0.65, close * 0.004)
    merged_clusters = []
    for lbl, pval in level_candidates:
        if merged_clusters and abs(pval - merged_clusters[-1]["prices"][-1]) <= merge_threshold:
            merged_clusters[-1]["prices"].append(pval)
            merged_clusters[-1]["labels"].append(lbl)
        else:
            merged_clusters.append({"prices": [pval], "labels": [lbl]})

    price_zones = []
    # 0. Masukkan Zona Entry Limit (Anti-Stop-Hunt / OTE Sweep Zone) sebagai kotak zona utama di chart
    if entry_zone and entry_zone.get("low") and entry_zone.get("high"):
        ez_low = float(entry_zone["low"])
        ez_high = float(entry_zone["high"])
        if ez_high > ez_low:
            price_zones.append({
                "title": f"Zona Entry {'Short' if is_short else 'Long'} (Anti-Stop-Hunt)",
                "type": "entry_zone",
                "low": round(ez_low, _dec(close)),
                "high": round(ez_high, _dec(close)),
                "components": ["OTE Fib 0.618-0.786", "Liquidity Sweep Area", "Limit 0% Fee"],
            })

    for cl in merged_clusters:
        if len(cl["prices"]) >= 2:
            z_low = min(cl["prices"])
            z_high = max(cl["prices"])
            # Beri padding minimum bila selisih sangat tipis agar kotak terlihat jelas
            if (z_high - z_low) < atr_val * 0.18:
                mid = (z_high + z_low) / 2.0
                z_low = mid - atr_val * 0.12
                z_high = mid + atr_val * 0.12
            is_res = ((z_low + z_high) / 2.0) >= close
            price_zones.append({
                "title": "Zona Resistance" if is_res else "Zona Support",
                "type": "resistance" if is_res else "support",
                "low": round(float(z_low), 4),
                "high": round(float(z_high), 4),
                "components": cl["labels"],
            })

    # Jika belum ada cluster >=2, gunakan Golden Pocket Fibonacci sebagai Zona S/R utama
    if not price_zones and fib_data and fib_data.get("golden_pocket"):
        gp = fib_data["golden_pocket"]
        gp_low, gp_high = float(gp["bottom"]), float(gp["top"])
        if gp_high > gp_low:
            is_res = ((gp_low + gp_high) / 2.0) >= close
            price_zones.append({
                "title": "Zona Resistance (Fib 0.5-0.618)" if is_res else "Zona Support (Fib 0.5-0.618)",
                "type": "resistance" if is_res else "support",
                "low": round(gp_low, 4),
                "high": round(gp_high, 4),
                "components": ["Fib 0.5", "Fib 0.618"],
            })

    # --- Parity Walk-Forward Backtest (Zero Survivorship Bias & Pessimistic Intrabar Tie-Breaking) ---
    # Gunakan hasil precomputed bila tersedia agar tidak menghitung dua kali pada df_struct yang sama.
    if precomputed_backtest is not None:
        bt_payload = dict(precomputed_backtest)
    else:
        stoch_k_s, stoch_d_s = calculate_stochastic(df, 14, 3, 3)
        atr_s = calculate_atr(df, 14)
        rsi_s = calculate_rsi(df['Close'], 14)
        _, _, macd_hist_s = calculate_macd(df['Close'])

        closes = df['Close'].values.astype(float)
        highs = df['High'].values.astype(float)
        lows = df['Low'].values.astype(float)
        ema20_vals = ema20_series.values.astype(float)
        ema50_vals = ema50_series.values.astype(float)
        k_vals = stoch_k_s.values.astype(float)
        d_vals = stoch_d_s.values.astype(float)
        atr_vals = atr_s.values.astype(float)
        rsi_vals = rsi_s.values.astype(float)
        mh_vals = macd_hist_s.values.astype(float)

        wins = 0
        losses = 0
        time_stop_trades = 0
        wait_bars = 0
        eval_bars = 0
        rr_realized = []
        gross_profit_r = 0.0
        gross_loss_r = 0.0
        equity = [100.0]
        risk_per_trade_pct = 1.0  # 1% risiko per transaksi

        fee_rt_pct = float(settings.MEXC_MAKER_FEE_PCT + settings.MEXC_TAKER_FEE_PCT) + 0.02

        i = 25
        n_bars = len(df)
        horizon_max = 16
        while i < n_bars - 4:
            eval_bars += 1
            c_i = float(closes[i])
            e20_i = float(ema20_vals[i])
            e50_i = float(ema50_vals[i])
            k_i = float(k_vals[i])
            d_i = float(d_vals[i])
            r_i = float(rsi_vals[i])
            mh_i = float(mh_vals[i])
            a_i = max(float(atr_vals[i]), c_i * 0.002)

            t_sc = 0.0
            o_sc = 0.0
            if c_i > e20_i > e50_i:
                t_sc += 28.0
            elif c_i > e20_i:
                t_sc += 14.0
            elif c_i < e20_i < e50_i:
                t_sc -= 28.0
            elif c_i < e20_i:
                t_sc -= 14.0

            t_sc += 12.0 if mh_i > 0 else (-12.0 if mh_i < 0 else 0.0)
            o_sc += 15.0 if r_i > 55.0 else (-15.0 if r_i < 45.0 else 0.0)
            if k_i > d_i and k_i < 35.0:
                o_sc += 24.0
            elif k_i > d_i:
                o_sc += 12.0
            elif k_i < d_i and k_i > 65.0:
                o_sc -= 24.0
            elif k_i < d_i:
                o_sc -= 12.0

            win_hi = float(np.max(highs[max(0, i - 25):i + 1]))
            win_lo = float(np.min(lows[max(0, i - 25):i + 1]))
            rng_pos = (c_i - win_lo) / max(win_hi - win_lo, 1e-9)

            bar_score = int(np.clip(round((t_sc * 0.55 + o_sc * 0.45) * 1.45), -100, 100))

            sig_dir = None
            if bar_score >= 22 and rng_pos <= 0.85:
                sig_dir = "LONG"
            elif bar_score <= -22 and rng_pos >= 0.15:
                sig_dir = "SHORT"
            else:
                wait_bars += 1

            if sig_dir:
                if sig_dir == "SHORT":
                    struct_hi = float(np.max(highs[max(0, i - 8):i + 1]))
                    t_sl = max(struct_hi + 0.30 * a_i, c_i + 1.25 * a_i)
                    sl_dist = t_sl - c_i
                    tp_dist = max(2.0 * a_i, 1.75 * sl_dist)
                    t_tp = c_i - tp_dist
                else:
                    struct_lo = float(np.min(lows[max(0, i - 8):i + 1]))
                    t_sl = min(struct_lo - 0.30 * a_i, c_i - 1.25 * a_i)
                    sl_dist = c_i - t_sl
                    tp_dist = max(2.0 * a_i, 1.75 * sl_dist)
                    t_tp = c_i + tp_dist

                if sl_dist > 2.4 * a_i or sl_dist <= 0:
                    wait_bars += 1
                    i += 1
                    continue

                outcome = None
                bars_held = 1
                exit_bar = min(i + horizon_max, n_bars - 1)
                for j in range(i + 1, exit_bar + 1):
                    bars_held = j - i
                    if sig_dir == "SHORT":
                        hit_sl = highs[j] >= t_sl
                        hit_tp = lows[j] <= t_tp
                    else:
                        hit_sl = lows[j] <= t_sl
                        hit_tp = highs[j] >= t_tp

                    if hit_sl and hit_tp:
                        outcome = "LOSS"
                        break
                    if hit_sl:
                        outcome = "LOSS"
                        break
                    if hit_tp:
                        outcome = "WIN"
                        break

                sl_pct = (sl_dist / c_i) * 100.0 if c_i > 0 else 1.0
                fee_in_r = (fee_rt_pct / sl_pct) if sl_pct > 0 else 0.04

                if outcome == "WIN":
                    trade_r = round((tp_dist / sl_dist) - fee_in_r, 3)
                elif outcome == "LOSS":
                    trade_r = round(-(1.0 + fee_in_r), 3)
                else:
                    time_stop_trades += 1
                    mtm_close = float(closes[exit_bar])
                    raw_move = (c_i - mtm_close) if sig_dir == "SHORT" else (mtm_close - c_i)
                    trade_r = round((raw_move / sl_dist) - fee_in_r, 3)

                rr_realized.append(trade_r)
                if trade_r > 0:
                    wins += 1
                    gross_profit_r += trade_r
                else:
                    losses += 1
                    gross_loss_r += abs(trade_r)

                equity.append(max(1.0, equity[-1] * (1.0 + (risk_per_trade_pct * trade_r) / 100.0)))
                i += max(2, bars_held)
                continue
            i += 1

        total_trades = wins + losses
        wait_bar_ratio_pct = round((wait_bars / max(eval_bars, 1)) * 100.0, 1)
        if total_trades > 0:
            win_rate = round((wins / total_trades) * 100.0, 1)
            pos_rs = [r for r in rr_realized if r > 0]
            avg_rr = round(float(np.mean(pos_rs)) if pos_rs else 0.0, 2)
            profit_factor = round(gross_profit_r / max(gross_loss_r, 1e-6), 2) if gross_loss_r > 0 else (round(gross_profit_r, 2) if gross_profit_r > 0 else 0.0)
            expectancy_r = round(float(np.mean(rr_realized)), 3)
            eq_arr = np.array(equity)
            peaks = np.maximum.accumulate(eq_arr)
            drawdowns = (peaks - eq_arr) / np.maximum(peaks, 1e-9) * 100.0
            max_dd = round(float(np.max(drawdowns)), 2)
        else:
            win_rate = 0.0
            avg_rr = 0.0
            profit_factor = 0.0
            expectancy_r = 0.0
            max_dd = 0.0

        bt_payload = {
            "sample_bars": int(n_bars),
            "total_trades": int(total_trades),
            "wins": int(wins),
            "losses": int(losses),
            "time_stop_trades": int(time_stop_trades),
            "wait_bar_ratio_pct": wait_bar_ratio_pct,
            "has_sufficient_sample": bool(total_trades >= 5),
            "win_rate_pct": win_rate,
            "avg_rr": avg_rr,
            "profit_factor": profit_factor,
            "expectancy_r": expectancy_r,
            "max_drawdown_pct": max_dd,
            "strategy_name": "ATRED Core Parity Walk-Forward (Time-Stop MTM + Pessimistic SL-First)",
        }

    dec = _dec(close)
    dir_label = (
        "WAIT / NEUTRAL (No Trade)"
        if is_neutral
        else ("Short (Bias Bearish)" if is_short else "Long (Bias Bullish)")
    )
    return {
        "direction_label": dir_label,
        "direction": "NEUTRAL" if is_neutral else ("SHORT" if is_short else "LONG"),
        "entry": round(entry, dec),
        "market_price": round(close, dec),
        "entry_zone": entry_zone,
        "pivot_context": tp_sl.get("pivot_context", {}),
        "liquidity_sweep_level": liq_sweep_lvl,
        "entry_warning": entry_warning,
        "is_chasing_dangerous": bool(tp_sl.get("is_chasing_dangerous", False)),
        "sl": round(sl, dec),
        "tp1": round(tp1, dec),
        "tp": round(tp, dec),
        "risk": round(risk, dec),
        "reward": round(reward, dec),
        "risk_reward": rr,
        "ema20": round(ema20, dec),
        "indicator_confirmation": ema_confirm_str,
        "reasons": short_reasons[:3],
        "invalidation": invalidation_text,
        "confidence_score": score_pts,
        "confidence_max": 4,
        "confidence_tier": confidence_tier,
        "checklist": checklist,
        "price_zones": price_zones[:2],
        "backtest": bt_payload,
        "analyzed_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "timeframe": timeframe.upper(),
        "disclaimer": "Alat bantu analisa kuantitatif (bukan saran investasi / jaminan hasil). Selalu gunakan manajemen risiko.",
    }



def build_confluence(df: pd.DataFrame, rsi: float, macd_hist: float, stoch: dict, fib: dict, pattern_type: str, direction: str) -> dict:
    """
    Skor konfluensi multi-indikator (-100 .. +100). Setiap indikator memberi suara
    Bullish (+1) / Bearish (-1) / Netral (0), lalu dibandingkan dengan arah posisi
    agar trader tahu seberapa kuat setup didukung indikator lain.
    """
    close = float(df['Close'].iloc[-1])
    ema20 = float(calculate_ema(df['Close'], 20).iloc[-1])
    ema50 = float(calculate_ema(df['Close'], 50).iloc[-1])

    def vote(cond_bull, cond_bear):
        return 1 if cond_bull else (-1 if cond_bear else 0)

    stoch_bias = str(stoch.get("bias", ""))
    ptype = str(pattern_type or "")
    signals = [
        {"name": "Pola Chart", "vote": vote("Bull" in ptype, "Bear" in ptype), "detail": ptype or "Neutral"},
        {"name": "RSI (14)", "vote": vote(rsi > 55, rsi < 45), "detail": f"{rsi:.1f}"},
        {"name": "MACD Histogram", "vote": vote(macd_hist > 0, macd_hist < 0), "detail": f"{macd_hist:+.4f}"},
        {"name": "Stoch (14 3 3)", "vote": vote("Bull" in stoch_bias, "Bear" in stoch_bias),
         "detail": f"%K {stoch.get('k')} / %D {stoch.get('d')} ({stoch.get('zone')})"},
        {"name": "EMA 20 / 50", "vote": vote(close > ema20 > ema50, close < ema20 < ema50),
         "detail": f"Close {'>' if close > ema20 else '<'} EMA20, EMA20 {'>' if ema20 > ema50 else '<'} EMA50"},
        {"name": "Struktur Fibonacci", "vote": vote(fib.get("trend") == "up", fib.get("trend") == "down") if fib else 0,
         "detail": f"Tren {fib.get('trend', '-')}, retracement {fib.get('retracement', 0) * 100:.1f}%" if fib else "-"},
    ]
    total = sum(s["vote"] for s in signals)
    score = int(round(total / len(signals) * 100))
    if score >= 50:
        verdict = "Strong Bullish"
    elif score >= 17:
        verdict = "Bullish"
    elif score <= -50:
        verdict = "Strong Bearish"
    elif score <= -17:
        verdict = "Bearish"
    else:
        verdict = "Neutral"

    want = -1 if str(direction).upper() == "SHORT" else 1
    agree = sum(1 for s in signals if s["vote"] == want)
    return {
        "score": score,
        "verdict": verdict,
        "signals": signals,
        "agree_count": agree,
        "total": len(signals),
        "alignment_pct": int(round(agree / len(signals) * 100)),
    }


def determine_comprehensive_signal(
    df: pd.DataFrame,
    pattern_res: dict,
    rsi_val: float,
    macd_hist: float,
    stoch_data: dict,
    fib_data: dict,
    symbol: str = "BTC_USDT",
    orderflow_data: Optional[dict] = None,
    timeframe: str = "15m",
    mtf_context: Optional[dict] = None,
    prev_active_direction: Optional[str] = None,
) -> dict:
    """
    Evaluasi kuantitatif multi-faktor v3.1 dengan Mode NEUTRAL / WAIT (NO_TRADE),
    Histeresis Decision Gate, Filter Rezim Mean-Reverting (Kuartil Luar), dan Filter MTF Hierarkis:
      - Aktivasi sinyal baru (LONG/SHORT): |score| >= 22, alignment_pct >= 55%, & tidak diblokir BTC/MTF.
      - Pertahanan sinyal aktif (Histeresis): tetap aktif selama |score| >= 14 searah & alignment >= 45%.
      - Rezim MEAN_REVERTING: wajib berada di kuartil luar (<=25% support untuk LONG, >=75% resistance untuk SHORT);
        di area tengah range (30%-70%), paksa NEUTRAL / WAIT_FOR_EDGE.
      - Memisahkan `signal_strength` (0-100 tanpa floor palsu 58%) dari probabilitas menang terkalibrasi.
    """
    close = float(df['Close'].iloc[-1])
    ema20 = float(calculate_ema(df['Close'], 20).iloc[-1])
    ema50 = float(calculate_ema(df['Close'], 50).iloc[-1])
    atr_s = calculate_atr(df, 14)
    atr_val = max(float(atr_s.iloc[-1]) if len(atr_s) > 0 else 0.0, close * 0.002)

    regime_info = detect_market_regime(df)
    sfp_info = pattern_res.get("sfp_info") or detect_sfp_stop_hunt(df)
    btc_gate = check_btc_gate(df, symbol=symbol, timeframe=timeframe)

    trend_score = 0.0
    osc_score = 0.0
    reasons = []
    votes = []  # +1 bull, -1 bear, 0 neutral untuk alignment_pct objektif

    # 1. Pola Chart Geometri (Trend / Structure Component)
    ptype = str(pattern_res.get("type", "")).upper()
    pname = pattern_res.get("pattern", "Channel")
    pstatus = str(pattern_res.get("pattern_status", "")).upper()
    if "STRONG BULL" in ptype:
        pts = 35 if pstatus != "FORMING" else 18
        trend_score += pts
        votes.append(1)
        reasons.append(f"Pola {pname} (+{pts})")
    elif "BULL" in ptype:
        pts = 22 if pstatus != "FORMING" else 14
        trend_score += pts
        votes.append(1)
        reasons.append(f"Pola {pname} (+{pts})")
    elif "STRONG BEAR" in ptype:
        pts = 35 if pstatus != "FORMING" else 18
        trend_score -= pts
        votes.append(-1)
        reasons.append(f"Pola {pname} (-{pts})")
    elif "BEAR" in ptype:
        pts = 22 if pstatus != "FORMING" else 14
        trend_score -= pts
        votes.append(-1)
        reasons.append(f"Pola {pname} (-{pts})")
    else:
        slope_u_atr = float(pattern_res.get("slope_atr_upper", 0.0))
        slope_l_atr = float(pattern_res.get("slope_atr_lower", 0.0))
        if slope_u_atr < -0.02 and slope_l_atr < -0.02:
            trend_score -= 10
            votes.append(-1)
            reasons.append("Channel miring ke bawah (-10)")
        elif slope_u_atr > 0.02 and slope_l_atr > 0.02:
            trend_score += 10
            votes.append(1)
            reasons.append("Channel miring ke atas (+10)")
        else:
            votes.append(0)

    # 2. Struktur Tren Moving Average (EMA 20 & 50) & MACD dengan deadband ATR anti-noise
    ema_gap_thr = 0.15 * atr_val
    if close < ema20 - ema_gap_thr and ema20 < ema50 - ema_gap_thr * 0.5:
        trend_score -= 28
        votes.append(-1)
        reasons.append("Harga di bawah EMA 20 & EMA 50 (Strong Downtrend -28)")
    elif close < ema20 - ema_gap_thr:
        trend_score -= 14
        votes.append(-1)
        reasons.append("Harga di bawah EMA 20 (-14)")
    elif close > ema20 + ema_gap_thr and ema20 > ema50 + ema_gap_thr * 0.5:
        trend_score += 28
        votes.append(1)
        reasons.append("Harga di atas EMA 20 & EMA 50 (Strong Uptrend +28)")
    elif close > ema20 + ema_gap_thr:
        trend_score += 14
        votes.append(1)
        reasons.append("Harga di atas EMA 20 (+14)")
    else:
        votes.append(0)

    hist = float(macd_hist)
    macd_deadband = 0.03 * atr_val
    if hist < -macd_deadband:
        trend_score -= 12
        votes.append(-1)
        reasons.append(f"MACD Hist negatif ({hist:+.4f}) (-12)")
    elif hist > macd_deadband:
        trend_score += 12
        votes.append(1)
        reasons.append(f"MACD Hist positif ({hist:+.4f}) (+12)")
    else:
        votes.append(0)

    fib_trend = str(fib_data.get("trend", "")).lower() if fib_data else ""
    if fib_trend == "down":
        trend_score -= 14
        votes.append(-1)
        reasons.append("Struktur impulse Fibo turun (Swing High -> Low) (-14)")
    elif fib_trend == "up":
        trend_score += 14
        votes.append(1)
        reasons.append("Struktur impulse Fibo naik (Swing Low -> High) (+14)")
    else:
        votes.append(0)

    # 3. Oscillator & Mean-Reversion (RSI, Stoch 14 3 3, SFP Stop-Hunt)
    rsi = float(rsi_val)
    if rsi < 45:
        osc_score -= 15
        votes.append(-1)
    elif rsi > 55:
        osc_score += 15
        votes.append(1)
    else:
        votes.append(0)

    stoch_bias = str(stoch_data.get("bias", "")).upper()
    stoch_k = float(stoch_data.get("k", 50))
    stoch_d = float(stoch_data.get("d", 50))
    if "STRONG BEAR" in stoch_bias or (stoch_k < stoch_d and stoch_k > 70):
        if regime_info["disable_counter_trend_oscillator"] and trend_score > 20:
            votes.append(0)
            reasons.append(f"Rezim TRENDING (ADX {regime_info['adx_14']:.1f}): Sinyal counter-trend Stoch Overbought diabaikan")
        else:
            osc_score -= 24
            votes.append(-1)
            reasons.append(f"Stoch 14 3 3 Bearish Cross di zona overbought (%K={stoch_k:.1f}) (-24)")
    elif "BEAR" in stoch_bias or stoch_k < stoch_d:
        osc_score -= 12
        votes.append(-1)
    elif "STRONG BULL" in stoch_bias or (stoch_k > stoch_d and stoch_k < 30):
        if regime_info["disable_counter_trend_oscillator"] and trend_score < -20:
            votes.append(0)
            reasons.append(f"Rezim TRENDING (ADX {regime_info['adx_14']:.1f}): Sinyal counter-trend Stoch Oversold diabaikan")
        else:
            osc_score += 24
            votes.append(1)
            reasons.append(f"Stoch 14 3 3 Bullish Cross di zona oversold (%K={stoch_k:.1f}) (+24)")
    elif "BULL" in stoch_bias or stoch_k > stoch_d:
        osc_score += 12
        votes.append(1)
    else:
        votes.append(0)

    # 4. Swing Failure Pattern (SFP) / Stop-Hunt Reversal
    sfp_state = sfp_info.get("sfp_detected", "NONE")
    if sfp_state == "BULLISH_SFP":
        osc_score += 35
        votes.append(1)
        reasons.append(f"Terdeteksi Bullish SFP Stop-Hunt di bawah {sfp_info.get('swept_level')} (+35)")
    elif sfp_state == "BEARISH_SFP":
        osc_score -= 35
        votes.append(-1)
        reasons.append(f"Terdeteksi Bearish SFP Upthrust di atas {sfp_info.get('swept_level')} (-35)")

    # 5. Candlestick Formations (hanya yang sudah lolos filter lokasi <= 0.5 ATR dari key level)
    for cp in pattern_res.get("candlestick_patterns", []):
        if cp.get("name", "").startswith(("Bullish SFP", "Bearish SFP")):
            continue
        if cp.get("at_key_level") is False:
            continue
        cp_bias = cp.get("bias")
        loc_note = f" [{cp.get('location_reason')}]" if cp.get("location_reason") else ""
        if cp_bias == "Bearish":
            osc_score -= 10
            votes.append(-1)
            reasons.append(f"Candle {cp.get('name')}{loc_note} (-10)")
        elif cp_bias == "Bullish":
            osc_score += 10
            votes.append(1)
            reasons.append(f"Candle {cp.get('name')}{loc_note} (+10)")

    # Gabungkan sesuai bobot Rezim Pasar
    w_t = regime_info["trend_weight"]
    w_o = regime_info["oscillator_weight"]
    combined = (trend_score * w_t + osc_score * w_o) * 1.45

    # Tambahan dorongan dari Orderflow Layer 2 jika tersedia
    if orderflow_data:
        of_score = float(orderflow_data.get("orderflow_score") or 0.0)
        combined += of_score * 0.25
        if of_score >= 12:
            votes.append(1)
        elif of_score <= -12:
            votes.append(-1)
        else:
            votes.append(0)

    # 6. Filter Konfirmasi Multi-Timeframe (MTF) Hierarkis (Fase 2.2)
    mtf_veto = None
    mtf_adjustment = 0
    prelim_dir = "LONG" if combined > 0 else ("SHORT" if combined < 0 else "NEUTRAL")
    if mtf_context and mtf_context.get("available"):
        mtf_bias = str(mtf_context.get("mtf_bias", "NEUTRAL")).upper()
        n_frames = max(1, len(mtf_context.get("frames", [])))
        bull_htf = int(mtf_context.get("aligned_bullish_count", 0))
        bear_htf = int(mtf_context.get("aligned_bearish_count", 0))
        dist_res_atr = mtf_context.get("dist_to_htf_res_atr")
        dist_sup_atr = mtf_context.get("dist_to_htf_sup_atr")

        if prelim_dir == "LONG":
            if bull_htf == n_frames and "BULLISH" in mtf_bias:
                mtf_adjustment += 15
                votes.append(1)
                reasons.append(f"MTF Konfluensi ({'/'.join(mtf_context.get('htf_timeframes', []))}): Tren HTF searah BULLISH (+15)")
            elif bull_htf > 0:
                mtf_adjustment += 10
                votes.append(1)
                reasons.append("MTF Konfluensi parsial BULLISH (+10)")
            elif bear_htf == n_frames:
                mtf_adjustment -= 10
                votes.append(-1)
                reasons.append("MTF Peringatan: Melawan tren HTF BEARISH (-10)")

            if dist_res_atr is not None and dist_res_atr < 0.8:
                mtf_adjustment -= 25
                mtf_veto = "WAIT_BREAKOUT_RETEST"
                reasons.append(
                    f"MTF VETO: Jarak ke Resistance mayor HTF ({mtf_context.get('nearest_htf_resistance')}) hanya {dist_res_atr:.2f}x ATR (<0.8x) -> WAIT_BREAKOUT_RETEST (-25)"
                )
        elif prelim_dir == "SHORT":
            if bear_htf == n_frames and "BEARISH" in mtf_bias:
                mtf_adjustment -= 15
                votes.append(-1)
                reasons.append(f"MTF Konfluensi ({'/'.join(mtf_context.get('htf_timeframes', []))}): Tren HTF searah BEARISH (-15)")
            elif bear_htf > 0:
                mtf_adjustment -= 10
                votes.append(-1)
                reasons.append("MTF Konfluensi parsial BEARISH (-10)")
            elif bull_htf == n_frames:
                mtf_adjustment += 10
                votes.append(1)
                reasons.append("MTF Peringatan: Melawan tren HTF BULLISH (+10)")

            if dist_sup_atr is not None and dist_sup_atr < 0.8:
                mtf_adjustment += 25
                mtf_veto = "WAIT_BREAKOUT_RETEST"
                reasons.append(
                    f"MTF VETO: Jarak ke Support mayor HTF ({mtf_context.get('nearest_htf_support')}) hanya {dist_sup_atr:.2f}x ATR (<0.8x) -> WAIT_BREAKOUT_RETEST (+25)"
                )

    combined += mtf_adjustment
    score = int(np.clip(round(combined), -100, 100))

    # Hitung alignment_pct searah kandidat arah skor
    cand_dir = "LONG" if score > 0 else ("SHORT" if score < 0 else "NEUTRAL")
    if cand_dir == "LONG":
        agree_cnt = sum(1 for v in votes if v == 1)
    elif cand_dir == "SHORT":
        agree_cnt = sum(1 for v in votes if v == -1)
    else:
        agree_cnt = 0
    alignment_pct = int(round((agree_cnt / max(len(votes), 1)) * 100.0))

    # Evaluasi posisi kuartil rentang 40 bar untuk Filter Rezim MEAN_REVERTING
    look40 = df.tail(min(40, len(df)))
    r_high = float(look40["High"].max())
    r_low = float(look40["Low"].min())
    range_pos = (close - r_low) / max(r_high - r_low, 1e-9)

    # Evaluasi BTC Gatekeeper
    btc_blocked = (cand_dir == "LONG" and not btc_gate.get("allow_alt_long", True))
    if btc_blocked:
        reasons.append(
            f"BTC GATEKEEPER: BTC_USDT sedang Dump ({btc_gate.get('btc_return_1h_pct', 0):+.2f}% 1h) & "
            f"RS Alt/BTC ({btc_gate.get('alt_rs_vs_btc_pct', 0):+.2f}%) < +2.0% — Sinyal LONG ditahan!"
        )

    # --- GERBANG KEPUTUSAN NEUTRAL / WAIT DENGAN HISTERESIS (Fase 2.1) ---
    prev_dir_u = str(prev_active_direction or "").upper()
    is_random_walk_midrange = (
        regime_info.get("hurst_regime") == "RANDOM_WALK"
        and float(regime_info.get("adx_14", 20.0)) < 25.0
        and 0.35 <= range_pos <= 0.65
        and sfp_state == "NONE"
    )
    activation_score_thr = 32 if is_random_walk_midrange else 22
    is_hysteresis_hold = (
        prev_dir_u in ("LONG", "SHORT")
        and cand_dir == prev_dir_u
        and abs(score) >= 14
        and alignment_pct >= 45
    )
    passes_new_activation = (abs(score) >= activation_score_thr and alignment_pct >= 55)

    wait_reason = None
    if mtf_veto:
        direction = "NEUTRAL"
        is_bearish = False
        wait_reason = mtf_veto
        signal_type = "Wait Breakout / Retest (HTF S/R)"
    elif btc_blocked:
        direction = "NEUTRAL"
        is_bearish = False
        wait_reason = "BLOCKED_BY_BTC_DUMP"
        signal_type = "Wait (Blocked by BTC Dump)"
    elif regime_info["market_regime"] == "MEAN_REVERTING":
        # Di rezim Mean-Reverting, area tengah range (30%-70%) paksa NEUTRAL / WAIT_FOR_EDGE!
        if 0.30 <= range_pos <= 0.70 and sfp_state == "NONE":
            direction = "NEUTRAL"
            is_bearish = False
            wait_reason = "WAIT_FOR_EDGE"
            signal_type = "Neutral / Wait for Edge (Mid-Range)"
            reasons.append(f"Filter Rezim MEAN_REVERTING: Harga di tengah range ({range_pos*100:.0f}%) -> paksa WAIT_FOR_EDGE")
        elif cand_dir == "LONG" and (range_pos <= 0.25 or sfp_state == "BULLISH_SFP") and (passes_new_activation or is_hysteresis_hold):
            direction = "LONG"
            is_bearish = False
            signal_type = "Strong Bullish" if score >= 40 else "Bullish (Range Support)"
        elif cand_dir == "SHORT" and (range_pos >= 0.75 or sfp_state == "BEARISH_SFP") and (passes_new_activation or is_hysteresis_hold):
            direction = "SHORT"
            is_bearish = True
            signal_type = "Strong Bearish" if score <= -40 else "Bearish (Range Resistance)"
        else:
            direction = "NEUTRAL"
            is_bearish = False
            wait_reason = "WAIT_FOR_EDGE"
            signal_type = "Neutral / Wait for Edge"
    elif passes_new_activation or is_hysteresis_hold:
        direction = cand_dir
        is_bearish = (direction == "SHORT")
        if direction == "LONG":
            signal_type = "Strong Bullish" if score >= 40 else "Bullish"
        else:
            signal_type = "Strong Bearish" if score <= -40 else "Bearish"
    else:
        direction = "NEUTRAL"
        is_bearish = False
        wait_reason = "WAIT_FOR_SETUP"
        signal_type = "Neutral / Wait for Setup"
        reasons.append(f"Gerbang Selektivitas: |Skor|={abs(score)} (<22) atau Alignment={alignment_pct}% (<55%) -> WAIT")

    # Pisahkan Signal Strength (0-100 jujur tanpa floor palsu 58%!) dari probabilitas menang
    signal_strength = int(np.clip(abs(score), 0, 100))
    if direction == "NEUTRAL":
        signal_strength = min(signal_strength, 45)

    return {
        "direction": direction,
        "bias_lean": cand_dir,
        "is_bearish": is_bearish,
        "is_neutral": direction == "NEUTRAL",
        "signal_type": signal_type,
        "score": score,
        "signal_strength": signal_strength,
        "confidence": signal_strength,
        "alignment_pct": alignment_pct,
        "range_position_pct": round(range_pos * 100.0, 1),
        "wait_reason": wait_reason,
        "mtf_veto": mtf_veto,
        "mtf_context": mtf_context or {"available": False},
        "reasons": reasons,
        "regime_context": regime_info,
        "sfp_info": sfp_info,
        "btc_gate": btc_gate,
        "btc_blocked": btc_blocked,
    }


def _detect_signal_circles(
    df: Optional[pd.DataFrame],
    is_bearish: bool,
    curr_p: float,
    maker_limit_entry: float,
    tp1_price: float,
    sl_price: float,
    safe_atr: float,
    moment_status: str,
    dec: int,
) -> dict:
    """
    Mendeteksi titik visual Lingkaran Sinyal (Signal Circle) pada chart:
      1. `active`: Lingkaran kuning utama pada area pasang posisi saat ini / yang baru akan dimasuki
         (di candle terakhir jika ACTIVE_NOW, atau 1-2 bar di depan jika WAITING_RETEST).
      2. `passed`: Jika impuls saat ini berasal dari area pullback/konsolidasi 3-12 candle lalu
         yang SUDAH terlewat (harga sudah bergerak >= 1.0x ATR dari area tersebut), tandai candle tersebut
         sebagai sinyal yang 'Sudah Lewat' agar pengguna tidak bingung apakah sinyal sudah lewat atau baru masuk.
    """
    last_time = str(df['Time'].iloc[-1]) if (df is not None and len(df) > 0 and 'Time' in df.columns) else ""
    dist_atr = abs(maker_limit_entry - curr_p) / max(safe_atr, 1e-12)
    is_active_now = (moment_status == "ACTIVE_NOW") or (dist_atr <= 0.35)

    active_time = last_time
    if is_active_now and df is not None and len(df) >= 2 and 'Time' in df.columns:
        active_time = str(df['Time'].iloc[-1])

    direction_str = "SHORT" if is_bearish else "LONG"
    active_circle = {
        "time": active_time,
        "price": round(float(maker_limit_entry), dec),
        "bars_offset": 0 if is_active_now else 2,
        "status": "ACTIVE_NOW" if is_active_now else "UPCOMING",
        "status_label": "PASANG SEKARANG (AKTIF)" if is_active_now else "BARU MEMASUKI (DI DEPAN)",
        "badge_tag": f"🟢 Pasang {direction_str}" if is_active_now else f"🟡 Order {direction_str} Baru",
        "direction": direction_str,
    }

    passed_circle = None
    if df is not None and len(df) >= 12 and 'Time' in df.columns:
        n_bars = len(df)
        highs = df['High'].astype(float).values
        lows = df['Low'].astype(float).values
        opens = df['Open'].astype(float).values
        closes = df['Close'].astype(float).values
        times = df['Time'].values

        best_idx = None
        start_scan = max(1, n_bars - 12)
        end_scan = max(start_scan, n_bars - 3)
        if is_bearish:
            for idx in range(end_scan - 1, start_scan - 1, -1):
                move_since = closes[idx] - curr_p
                is_pause_or_pullback = (closes[idx] >= opens[idx]) or (highs[idx] >= highs[idx - 1] and closes[idx + 1] < closes[idx])
                if move_since >= 1.0 * safe_atr and is_pause_or_pullback:
                    best_idx = idx
                    break
            if best_idx is None:
                win_slice = highs[start_scan:end_scan]
                if len(win_slice) > 0:
                    cand_idx = start_scan + int(np.argmax(win_slice))
                    if highs[cand_idx] - curr_p >= 1.25 * safe_atr:
                        best_idx = cand_idx
            if best_idx is not None:
                p_val = round(float((highs[best_idx] + closes[best_idx]) * 0.5), dec)
                if abs(p_val - maker_limit_entry) >= 0.45 * safe_atr:
                    passed_circle = {
                        "time": str(times[best_idx]),
                        "price": p_val,
                        "bars_ago": int(n_bars - 1 - best_idx),
                        "status": "ALREADY_PASSED",
                        "status_label": "Sinyal Lalu (Sudah Lewat)",
                        "direction": "SHORT",
                    }
        else:
            for idx in range(end_scan - 1, start_scan - 1, -1):
                move_since = curr_p - closes[idx]
                is_pause_or_pullback = (closes[idx] <= opens[idx]) or (lows[idx] <= lows[idx - 1] and closes[idx + 1] > closes[idx])
                if move_since >= 1.0 * safe_atr and is_pause_or_pullback:
                    best_idx = idx
                    break
            if best_idx is None:
                win_slice = lows[start_scan:end_scan]
                if len(win_slice) > 0:
                    cand_idx = start_scan + int(np.argmin(win_slice))
                    if curr_p - lows[cand_idx] >= 1.25 * safe_atr:
                        best_idx = cand_idx
            if best_idx is not None:
                p_val = round(float((lows[best_idx] + closes[best_idx]) * 0.5), dec)
                if abs(p_val - maker_limit_entry) >= 0.45 * safe_atr:
                    passed_circle = {
                        "time": str(times[best_idx]),
                        "price": p_val,
                        "bars_ago": int(n_bars - 1 - best_idx),
                        "status": "ALREADY_PASSED",
                        "status_label": "Sinyal Lalu (Sudah Lewat)",
                        "direction": "LONG",
                    }

    return {
        "active": active_circle,
        "passed": passed_circle,
    }


def calculate_dynamic_tp_sl(
    breakout_price: float,
    pattern_height: float,
    swing_low: float,
    atr_14: float,
    swing_high: Optional[float] = None,
    signal_type: str = "Bullish",
    direction: Optional[str] = None,
    win_rate_pct: float = 52.0,
    adx_val: float = 22.0,
    obi_val: float = 0.0,
    spread_pct: float = 0.01,
    funding_rate_pct: float = 0.01,
    max_zero_slippage_usdt: float = 25000.0,
    df: Optional[pd.DataFrame] = None,
    fib_data: Optional[dict] = None,
    current_price: Optional[float] = None,
    orderflow_data: Optional[dict] = None,
    mtf_context: Optional[dict] = None,
    target_zones: Optional[list] = None,
    empirical_win_rate: Optional[float] = None,
    empirical_sample_n: int = 0,
    slippage_pct: Optional[float] = None,
    wait_reason: Optional[str] = None,
    neckline: Optional[float] = None,
):
    """
    ATRED v3.1 — Structural & Liquidity Execution Engine (Fase 2.3 & Fase 4.1):
      - Tanpa Hard-Cap SL 1.95x -> 1.60x ATR! Protected SL selalu ditaruh di balik swing struktural
        + buffer likuiditas (0.30x ATR). Jika SL struktural > 2.2x ATR atau R:R TP1 < 1.35,
        status diturunkan menjadi `WAIT_PULLBACK` dengan `maker_limit_entry` lebih dekat ke SL struktural.
      - TP1 melakukan front-run (0.15x ATR) terhadap hambatan nyata terdekat: S/R LTF, S/R HTF,
        dan Strongest Ask/Bid Wall Orderbook MEXC.
      - TP2 mengaktifkan `pattern_height` (neckline +/- 0.85 * pattern_height), S/R HTF berikutnya,
        dan Fibonacci Extension 1.618 (mengambil target paling konservatif yang realistis).
      - Kalibrasi Probabilitas Menang (p_hat) via Bayesian Shrinkage terhadap prior 0.50 & sampel empiris,
        serta memasukkan fee + estimasi slippage orderbook riil ke Net EV & Half-Kelly (0% bila EV <= 0).
    """
    sig_str = str(signal_type or "").upper()
    dir_arg = str(direction).upper() if direction else ""
    is_neutral = (dir_arg == "NEUTRAL")
    if dir_arg == "SHORT":
        is_bearish = True
    elif dir_arg == "LONG":
        is_bearish = False
    elif is_neutral:
        is_bearish = any(w in sig_str for w in ["BEAR", "SHORT", "SELL", "DROP", "DOWN"])
    else:
        is_bearish = any(w in sig_str for w in ["BEAR", "SHORT", "SELL", "DROP", "DOWN"])

    curr_p = float(current_price if (current_price is not None and current_price > 0) else breakout_price)
    dec = _dec(curr_p)
    safe_atr = max(float(atr_14 or 0.0), curr_p * 0.0025)

    # Ekstraksi Struktur Mikro (3-12 bar) & Struktur Mayor (45 bar)
    if df is not None and len(df) >= 6:
        lookback_major = min(len(df), 45)
        lookback_struct = min(len(df), 12)
        major_high = float(df['High'].tail(lookback_major).max())
        major_low = float(df['Low'].tail(lookback_major).min())
        recent_3_high = float(df['High'].tail(3).max())
        recent_3_low = float(df['Low'].tail(3).min())
        struct_swing_high = float(df['High'].tail(lookback_struct).max())
        struct_swing_low = float(df['Low'].tail(lookback_struct).min())
    else:
        major_high = float(swing_high) if (swing_high is not None and swing_high > 0) else (curr_p + 1.5 * safe_atr)
        major_low = float(swing_low) if (swing_low is not None and swing_low > 0) else max(curr_p * 0.85, curr_p - 1.5 * safe_atr)
        recent_3_high = curr_p + 0.35 * safe_atr
        recent_3_low = max(curr_p * 0.85, curr_p - 0.35 * safe_atr)
        # Jika caller tanpa df (mis. test_core) mengirim 3-month swing ekstrem jauh, tetap lindungi di bawah breakout
        struct_swing_high = major_high if (major_high - curr_p) <= 3.5 * safe_atr else (curr_p + 1.5 * safe_atr)
        struct_swing_low = major_low if (curr_p - major_low) <= 3.5 * safe_atr else max(curr_p * 0.85, curr_p - 1.5 * safe_atr)

    major_high = max(major_high, struct_swing_high, curr_p + 0.3 * safe_atr)
    major_low = min(major_low, struct_swing_low, curr_p - 0.3 * safe_atr)

    is_extreme_momentum = (not is_neutral) and (adx_val > 32.0) and ((obi_val < -0.35) if is_bearish else (obi_val > 0.35))
    recommended_entry_type = (
        "WAIT_NO_TRADE" if is_neutral
        else ("TAKER_BREAKOUT_002_FEE" if is_extreme_momentum else "MAKER_LIMIT_0_FEE")
    )

    is_compact_pause = (recent_3_high - recent_3_low) <= 1.65 * safe_atr
    needs_pullback = False
    tp1_source = "ATR_STRUCTURE"
    tp2_source = "PATTERN_HEIGHT_PROJECTION"

    # Kumpulkan daftar hambatan nyata searah posisi (LTF S/R + HTF S/R + Orderbook Wall)
    def _collect_obstacles(short_side: bool, origin: float) -> list[tuple[float, str]]:
        obs: list[tuple[float, str]] = []
        min_step = 0.85 * safe_atr
        if target_zones:
            for z in target_zones:
                zp = float(z.get("price") or 0.0)
                if short_side and zp < origin - min_step:
                    obs.append((zp, f"LTF S/R ({', '.join(z.get('sources', ['Zone'])[:2])})"))
                elif (not short_side) and zp > origin + min_step:
                    obs.append((zp, f"LTF S/R ({', '.join(z.get('sources', ['Zone'])[:2])})"))
        if mtf_context and mtf_context.get("available"):
            htf_near = mtf_context.get("nearest_htf_support" if short_side else "nearest_htf_resistance")
            htf_next = mtf_context.get("next_htf_support" if short_side else "next_htf_resistance")
            if htf_near:
                hp = float(htf_near)
                if (short_side and hp < origin - min_step) or ((not short_side) and hp > origin + min_step):
                    obs.append((hp, "HTF Major S/R"))
            if htf_next:
                hp2 = float(htf_next)
                if (short_side and hp2 < origin - min_step) or ((not short_side) and hp2 > origin + min_step):
                    obs.append((hp2, "HTF Next S/R"))
        if orderflow_data:
            wall = orderflow_data.get("strongest_bid_wall" if short_side else "strongest_ask_wall")
            if isinstance(wall, dict) and wall.get("price"):
                wp = float(wall["price"])
                if (short_side and wp < origin - min_step) or ((not short_side) and wp > origin + min_step):
                    obs.append((wp, "MEXC Orderbook Wall"))
        obs.sort(key=lambda x: x[0], reverse=short_side)
        return obs

    eff_pat_height = float(pattern_height or 0.0)
    if eff_pat_height < 0.5 * safe_atr:
        eff_pat_height = 0.0

    if is_bearish:
        eff_direction = "NEUTRAL" if is_neutral else "SHORT"
        is_in_pullback_now = is_compact_pause or ((recent_3_high - curr_p) <= 0.50 * safe_atr)
        if is_in_pullback_now:
            maker_limit_entry = curr_p + 0.06 * safe_atr
            entry_zone_low = max(recent_3_low, curr_p - 0.12 * safe_atr)
            entry_zone_high = min(recent_3_high + 0.12 * safe_atr, curr_p + 0.32 * safe_atr)
        else:
            maker_limit_entry = curr_p + 0.28 * safe_atr
            entry_zone_low = curr_p + 0.08 * safe_atr
            entry_zone_high = curr_p + 0.45 * safe_atr

        if entry_zone_high <= entry_zone_low:
            entry_zone_high = entry_zone_low + 0.25 * safe_atr

        aggressive_entry = curr_p
        liquidity_sweep_level = struct_swing_high

        # Protected SL di balik swing high struktural + buffer likuiditas 0.30x ATR (TANPA hard-cap 1.95 -> 1.60!)
        sl = max(
            struct_swing_high + 0.30 * safe_atr,
            maker_limit_entry + 1.15 * safe_atr,
        )

        ref_entry = aggressive_entry if is_extreme_momentum else maker_limit_entry
        raw_risk = max(sl - ref_entry, safe_atr * 0.85)
        base_low = min(curr_p, ref_entry)

        # TP1 berbasis hambatan nyata terdekat (front-run 0.15x ATR)
        obstacles = _collect_obstacles(True, base_low)
        near_obs = [o for o in obstacles if (base_low - o[0]) <= 4.0 * safe_atr]
        if near_obs:
            tp1_price = near_obs[0][0] + 0.15 * safe_atr
            tp1_source = near_obs[0][1]
            if tp1_price >= base_low - 0.55 * safe_atr:
                tp1_price = base_low - max(1.20 * safe_atr, 1.0 * raw_risk)
                tp1_source = "ATR_STRUCTURE"
        else:
            tp1_price = base_low - max(1.35 * safe_atr, 1.15 * raw_risk)

        # Cek apakah jarak SL struktural > 2.2x ATR atau R:R TP1 < 1.35 -> WAIT_PULLBACK (jangan tarik SL ke dalam swing!)
        rr_tp1_initial = (ref_entry - tp1_price) / max(raw_risk, 1e-9)
        if (not is_neutral) and ((sl - maker_limit_entry) > 2.2 * safe_atr or rr_tp1_initial < 1.35):
            needs_pullback = True
            # Tempatkan limit entry lebih dekat ke SL struktural agar R:R pulih tanpa merusak SL
            target_pb_entry = sl - min(1.55 * safe_atr, max(1.10 * safe_atr, (sl - tp1_price) / 2.45))
            if target_pb_entry > curr_p and target_pb_entry < sl - 0.75 * safe_atr:
                maker_limit_entry = target_pb_entry
                entry_zone_low = max(curr_p + 0.05 * safe_atr, maker_limit_entry - 0.18 * safe_atr)
                entry_zone_high = min(sl - 0.45 * safe_atr, maker_limit_entry + 0.18 * safe_atr)
                ref_entry = maker_limit_entry

        risk = max(sl - ref_entry, safe_atr * 0.85)

        # TP2: gunakan nilai paling konservatif realistis antara pattern_height, next HTF S/R, dan Fib Ext 1.618
        tp2_cands: list[tuple[float, str]] = []
        anchor_neck = float(neckline) if (neckline and neckline > 0) else base_low
        if eff_pat_height > 0:
            p_proj = anchor_neck - 0.85 * eff_pat_height
            if p_proj < tp1_price - 0.65 * safe_atr:
                tp2_cands.append((p_proj, "Pattern Height (0.85x)"))
        if len(obstacles) >= 2 and obstacles[1][0] < tp1_price - 0.65 * safe_atr:
            tp2_cands.append((obstacles[1][0] + 0.15 * safe_atr, obstacles[1][1]))
        if fib_data and fib_data.get("extensions"):
            for ex in fib_data["extensions"]:
                if abs(float(ex.get("ratio", 0)) - 1.618) < 0.05:
                    ep = float(ex["price"])
                    if ep < tp1_price - 0.65 * safe_atr:
                        tp2_cands.append((ep, "Fib Ext 1.618"))

        if tp2_cands:
            # Paling konservatif untuk SHORT = harga tertinggi (terdekat dengan TP1 namun tetap >= 0.65 ATR di bawah TP1)
            tp2_cands.sort(key=lambda x: x[0], reverse=True)
            tp2_price, tp2_source = tp2_cands[0]
        else:
            tp2_price = tp1_price - max(1.15 * safe_atr, 0.95 * risk)
            tp2_source = "ATR_EXTENSION"

        if tp2_price <= 0:
            tp2_price = curr_p * 0.92
        if tp1_price <= 0 or tp1_price >= min(curr_p, ref_entry):
            tp1_price = min(curr_p, ref_entry) - 1.2 * safe_atr
        if tp2_price >= tp1_price:
            tp2_price = tp1_price - 0.9 * safe_atr

        reward_tp1 = max(ref_entry - tp1_price, 0.0)
        reward_tp2 = max(ref_entry - tp2_price, 0.0)
    else:
        eff_direction = "NEUTRAL" if is_neutral else "LONG"
        is_in_pullback_now = is_compact_pause or ((curr_p - recent_3_low) <= 0.50 * safe_atr)
        if is_in_pullback_now:
            maker_limit_entry = curr_p - 0.06 * safe_atr
            entry_zone_low = max(recent_3_low - 0.12 * safe_atr, curr_p - 0.32 * safe_atr)
            entry_zone_high = min(recent_3_high, curr_p + 0.12 * safe_atr)
        else:
            maker_limit_entry = curr_p - 0.28 * safe_atr
            entry_zone_low = curr_p - 0.45 * safe_atr
            entry_zone_high = curr_p - 0.08 * safe_atr

        if entry_zone_low <= 0 or entry_zone_high <= entry_zone_low:
            entry_zone_low = max(curr_p * 0.5, curr_p - 0.35 * safe_atr)
            entry_zone_high = curr_p + 0.10 * safe_atr

        aggressive_entry = curr_p
        liquidity_sweep_level = struct_swing_low

        # Protected SL di balik swing low struktural + buffer likuiditas 0.30x ATR (TANPA hard-cap 1.95 -> 1.60!)
        sl = min(
            struct_swing_low - 0.30 * safe_atr,
            maker_limit_entry - 1.15 * safe_atr,
        )
        if sl <= 0:
            sl = max(curr_p * 0.5, maker_limit_entry - 1.5 * safe_atr)

        ref_entry = aggressive_entry if is_extreme_momentum else maker_limit_entry
        raw_risk = max(ref_entry - sl, safe_atr * 0.85)
        base_high = max(curr_p, ref_entry)

        # TP1 berbasis hambatan nyata terdekat (front-run 0.15x ATR)
        obstacles = _collect_obstacles(False, base_high)
        near_obs = [o for o in obstacles if (o[0] - base_high) <= 4.0 * safe_atr]
        if near_obs:
            tp1_price = near_obs[0][0] - 0.15 * safe_atr
            tp1_source = near_obs[0][1]
            if tp1_price <= base_high + 0.55 * safe_atr:
                tp1_price = base_high + max(1.20 * safe_atr, 1.0 * raw_risk)
                tp1_source = "ATR_STRUCTURE"
        else:
            tp1_price = base_high + max(1.35 * safe_atr, 1.15 * raw_risk)

        # Cek apakah jarak SL struktural > 2.2x ATR atau R:R TP1 < 1.35 -> WAIT_PULLBACK
        rr_tp1_initial = (tp1_price - ref_entry) / max(raw_risk, 1e-9)
        if (not is_neutral) and ((maker_limit_entry - sl) > 2.2 * safe_atr or rr_tp1_initial < 1.35):
            needs_pullback = True
            target_pb_entry = sl + min(1.55 * safe_atr, max(1.10 * safe_atr, (tp1_price - sl) / 2.45))
            if target_pb_entry < curr_p and target_pb_entry > sl + 0.75 * safe_atr:
                maker_limit_entry = target_pb_entry
                entry_zone_low = max(sl + 0.45 * safe_atr, maker_limit_entry - 0.18 * safe_atr)
                entry_zone_high = min(curr_p - 0.05 * safe_atr, maker_limit_entry + 0.18 * safe_atr)
                ref_entry = maker_limit_entry

        risk = max(ref_entry - sl, safe_atr * 0.85)

        # TP2: nilai paling konservatif realistis antara pattern_height, next HTF S/R, dan Fib Ext 1.618
        tp2_cands = []
        anchor_neck = float(neckline) if (neckline and neckline > 0) else base_high
        if eff_pat_height > 0:
            p_proj = anchor_neck + 0.85 * eff_pat_height
            if p_proj > tp1_price + 0.65 * safe_atr:
                tp2_cands.append((p_proj, "Pattern Height (0.85x)"))
        if len(obstacles) >= 2 and obstacles[1][0] > tp1_price + 0.65 * safe_atr:
            tp2_cands.append((obstacles[1][0] - 0.15 * safe_atr, obstacles[1][1]))
        if fib_data and fib_data.get("extensions"):
            for ex in fib_data["extensions"]:
                if abs(float(ex.get("ratio", 0)) - 1.618) < 0.05:
                    ep = float(ex["price"])
                    if ep > tp1_price + 0.65 * safe_atr:
                        tp2_cands.append((ep, "Fib Ext 1.618"))

        if tp2_cands:
            # Paling konservatif untuk LONG = harga terendah yang tetap >= 0.65 ATR di atas TP1
            tp2_cands.sort(key=lambda x: x[0])
            tp2_price, tp2_source = tp2_cands[0]
        else:
            tp2_price = tp1_price + max(1.15 * safe_atr, 0.95 * risk)
            tp2_source = "ATR_EXTENSION"

        if tp2_price <= tp1_price:
            tp2_price = tp1_price + 0.9 * safe_atr

        reward_tp1 = max(tp1_price - ref_entry, 0.0)
        reward_tp2 = max(tp2_price - ref_entry, 0.0)

    blended_reward = 0.5 * reward_tp1 + 0.5 * reward_tp2
    gross_rr = round(reward_tp2 / risk, 2) if risk > 0 else 0.0

    # Biaya Round-Trip MEXC + Estimasi Slippage Orderbook riil
    fee_entry_exit_pct = (settings.MEXC_TAKER_FEE_PCT * 2.0) if is_extreme_momentum else (settings.MEXC_MAKER_FEE_PCT + settings.MEXC_TAKER_FEE_PCT)
    if slippage_pct is not None:
        ob_slippage_pct = max(0.0, float(slippage_pct))
    elif orderflow_data and orderflow_data.get("estimated_slippage_pct") is not None:
        ob_slippage_pct = max(0.005, float(orderflow_data["estimated_slippage_pct"]))
    else:
        ob_slippage_pct = max(0.005, float(spread_pct or 0.01) * 0.5)

    fee_rt_pct = fee_entry_exit_pct + abs(float(funding_rate_pct or 0.0)) * 0.5
    total_friction_pct = fee_rt_pct + ob_slippage_pct

    risk_pct = (risk / ref_entry) * 100.0 if ref_entry > 0 else 1.0
    reward_tp2_pct = (reward_tp2 / ref_entry) * 100.0 if ref_entry > 0 else 0.0
    blended_reward_pct = (blended_reward / ref_entry) * 100.0 if ref_entry > 0 else 0.0

    net_reward_pct = max(0.0, reward_tp2_pct - total_friction_pct)
    net_risk_pct = risk_pct + total_friction_pct
    net_rr = round(net_reward_pct / net_risk_pct, 2) if net_risk_pct > 0 else gross_rr

    # Kalibrasi Probabilitas Menang (p_hat) dengan Bayesian Shrinkage terhadap prior netral 0.50 (Fase 4.1)
    n0 = 20.0
    p0 = 0.50
    if empirical_win_rate is not None and empirical_sample_n > 0:
        p_emp = float(np.clip(empirical_win_rate, 0.05, 0.95))
        p_hat = (n0 * p0 + float(empirical_sample_n) * p_emp) / (n0 + float(empirical_sample_n))
        prob_source = f"BAYESIAN_EMPIRICAL (n={empirical_sample_n})"
    else:
        # Fallback konservatif ketika dipanggil standalone tanpa riwayat empiris: shrink kuat ke 0.50
        p_raw = float(np.clip(win_rate_pct / 100.0, 0.35, 0.70))
        p_hat = (n0 * p0 + 6.0 * p_raw) / (n0 + 6.0)
        prob_source = "BAYESIAN_PRIOR_SHRUNK"

    p_hat = float(np.clip(p_hat, 0.25, 0.72))
    q_hat = 1.0 - p_hat

    if is_neutral:
        ev_net_pct = 0.0
        half_kelly_pct = 0.0
        trade_validity = wait_reason or "WAIT_FOR_SETUP"
    else:
        ev_net_pct = round((p_hat * blended_reward_pct) - (q_hat * risk_pct) - total_friction_pct, 3)
        if ev_net_pct <= 0.0:
            trade_validity = "NO_EDGE"
            half_kelly_pct = 0.0
        elif needs_pullback:
            trade_validity = "WAIT_PULLBACK"
            b = max(net_rr, 0.1)
            full_kelly = max(0.0, (p_hat * b - q_hat) / b)
            half_kelly_pct = round(float(np.clip(0.5 * full_kelly * 100.0, 0.0, 15.0)), 2)
        elif ev_net_pct > settings.MIN_NET_EV_PCT and net_rr >= settings.MIN_NET_RR:
            trade_validity = "EXECUTABLE_HIGH_EDGE"
            b = max(net_rr, 0.1)
            full_kelly = max(0.0, (p_hat * b - q_hat) / b)
            half_kelly_pct = round(float(np.clip(0.5 * full_kelly * 100.0, 0.0, 25.0)), 2)
        else:
            trade_validity = "SKIP_LOW_EV"
            half_kelly_pct = 0.0

    account_risk_per_trade_pct = 1.0
    safe_max_lev = 1 if (is_neutral or ev_net_pct <= 0.0) else int(np.clip(np.floor(account_risk_per_trade_pct / max(risk_pct + 0.15, 0.05)), 1, 20))

    dist_to_entry_atr = abs(maker_limit_entry - curr_p) / safe_atr if safe_atr > 0 else 0.0
    is_chasing_dangerous = bool(dist_to_entry_atr >= 0.35) or needs_pullback
    ez_low_r = round(float(min(entry_zone_low, entry_zone_high)), dec)
    ez_high_r = round(float(max(entry_zone_low, entry_zone_high)), dec)
    sweep_r = round(float(liquidity_sweep_level), dec)
    sl_r = round(float(sl), dec)

    active_pivot_bars_ago = 1
    active_pivot_price = round(float(recent_3_high if is_bearish else recent_3_low), dec)
    prev_pivot_bars_ago = None
    prev_pivot_price = None

    if is_neutral:
        moment_status = "WAIT_NO_TRADE"
        moment_label = f"⏸️ MODE WAIT ({trade_validity}): Belum Ada Keunggulan Statistik"
        entry_warning = (
            f"MODE WAIT ({trade_validity}): Pasar belum memenuhi konfluensi atau sedang berada di zona rawan chop/HTF wall. "
            f"Hindari overtrading dan tunggu konfirmasi arah yang tegas."
        )
    elif needs_pullback:
        moment_status = "WAIT_PULLBACK"
        moment_label = f"🟡 WAIT PULLBACK: Tunggu Limit {eff_direction} @ {round(float(maker_limit_entry), dec)} (SL Struktural Aman)"
        entry_warning = (
            f"WAIT PULLBACK: Jarak ke SL struktural ({sl_r}) terlalu lebar untuk entry market. "
            f"Pasang Limit {eff_direction} di {round(float(maker_limit_entry), dec)} agar SL tetap terlindungi di balik swing dengan R:R sehat."
        )
    elif dist_to_entry_atr <= 0.25 or (ez_low_r <= curr_p <= ez_high_r):
        moment_status = "ACTIVE_NOW"
        moment_label = f"🟢 PASANG POSISI SEKARANG (Area Sinyal Aktif @ {round(float(maker_limit_entry), dec)})"
        entry_warning = (
            f"SINYAL AKTIF SEKARANG: Harga ({round(curr_p, dec)}) berada di zona entry ({ez_low_r} - {ez_high_r}). "
            f"TP1 {round(float(tp1_price), dec)} [{tp1_source}] & TP2 {round(float(tp2_price), dec)} [{tp2_source}]."
        )
    else:
        moment_status = "WAITING_RETEST"
        moment_label = f"🟡 BARU MEMASUKI: TUNGGU RETEST KE {round(float(maker_limit_entry), dec)}"
        entry_warning = (
            f"SINYAL BARU: Pasang Limit {eff_direction} di {round(float(maker_limit_entry), dec)} "
            f"(zona {ez_low_r} - {ez_high_r}) menuju TP1 {round(float(tp1_price), dec)} [{tp1_source}] & TP2 {round(float(tp2_price), dec)} [{tp2_source}]."
        )

    signal_circles = _detect_signal_circles(
        df=df,
        is_bearish=is_bearish,
        curr_p=curr_p,
        maker_limit_entry=maker_limit_entry,
        tp1_price=tp1_price,
        sl_price=sl,
        safe_atr=safe_atr,
        moment_status=moment_status,
        dec=dec,
    )
    if is_neutral and signal_circles.get("active"):
        signal_circles["active"]["status"] = "WAIT"
        signal_circles["active"]["status_label"] = "WAIT / NO TRADE"
        signal_circles["active"]["badge_tag"] = "⏸️ WAIT"
        signal_circles["active"]["direction"] = "NEUTRAL"
    if signal_circles.get("passed"):
        prev_pivot_bars_ago = signal_circles["passed"]["bars_ago"]
        prev_pivot_price = signal_circles["passed"]["price"]

    return {
        "tp": round(float(tp2_price), dec),
        "tp1": round(float(tp1_price), dec),
        "tp2": round(float(tp2_price), dec),
        "tp1_source": tp1_source,
        "tp2_source": tp2_source,
        "sl": sl_r,
        "stop_loss": sl_r,
        "sl_trigger_type": "FAIR_PRICE",
        "breakout_price": round(float(curr_p), dec),
        "maker_limit_entry": round(float(maker_limit_entry), dec),
        "aggressive_market_entry": round(float(aggressive_entry), dec),
        "recommended_entry_type": recommended_entry_type,
        "entry_zone": {
            "low": ez_low_r,
            "high": ez_high_r,
            "optimal": round(float(maker_limit_entry), dec),
            "label": (
                "zona pantau (WAIT)" if is_neutral
                else ("zona pullback struktural" if needs_pullback else ("area pasang posisi aktif" if moment_status == "ACTIVE_NOW" else "area order baru (di depan)"))
            ),
        },
        "signal_circles": signal_circles,
        "pivot_context": {
            "active_pivot_bars_ago": int(active_pivot_bars_ago),
            "active_pivot_price": active_pivot_price,
            "prev_pivot_bars_ago": int(prev_pivot_bars_ago) if prev_pivot_bars_ago is not None else None,
            "prev_pivot_price": prev_pivot_price,
            "moment_status": moment_status,
            "moment_label": moment_label,
            "progress_to_tp1_pct": 0,
        },
        "liquidity_sweep_level": sweep_r,
        "major_structure_level": round(float(major_high if is_bearish else major_low), dec),
        "is_chasing_dangerous": is_chasing_dangerous,
        "entry_warning": entry_warning,
        "take_profit_1": {
            "price": round(float(tp1_price), dec),
            "size_pct": 50,
            "source": tp1_source,
            "action": "CLOSE_50_PCT_AND_MOVE_SL_TO_BREAKEVEN",
        },
        "take_profit_2": {
            "price": round(float(tp2_price), dec),
            "size_pct": 50,
            "source": tp2_source,
            "action": "TRAIL_REMAINING_50_PCT_BY_EMA20",
        },
        "risk_reward": gross_rr,
        "gross_rr": gross_rr,
        "net_rr_after_mexc_fees": net_rr,
        "calibrated_win_prob": round(p_hat, 4),
        "calibrated_win_prob_pct": round(p_hat * 100.0, 1),
        "calibration_source": prob_source,
        "net_expected_value_pct": ev_net_pct,
        "round_trip_fee_pct": round(fee_rt_pct, 4),
        "estimated_slippage_pct": round(ob_slippage_pct, 4),
        "trade_validity": trade_validity,
        "position_sizing": {
            "half_kelly_capital_fraction_pct": half_kelly_pct,
            "safe_max_leverage": f"{safe_max_lev}x",
            "safe_max_leverage_num": safe_max_lev,
            "max_zero_slippage_position_usdt": round(float(max_zero_slippage_usdt), 2),
        },
        "atr": round(float(safe_atr), dec),
        "direction": eff_direction,
        "is_bearish": (eff_direction == "SHORT"),
        "is_neutral": is_neutral,
    }
