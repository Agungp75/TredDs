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
    Regresi linier tren Support dan Resistance via Robust RANSAC/Huber Regression.
    Mengabaikan Scam Wick Outliers (|Residual_i| > 1.8 * ATR_14) dari perhitungan slope,
    tetapi mencatat titik sumbu ekstrem tersebut sebagai 'liquidity_pool_targets'.
    """
    n = len(df)
    last_close = float(df['Close'].iloc[-1]) if n > 0 else 1.0
    dec = _dec(last_close)
    atr_series = calculate_atr(df, 14)
    atr_val = float(atr_series.iloc[-1]) if len(atr_series) > 0 else (last_close * 0.01)
    outlier_thresh = 1.8 * max(atr_val, last_close * 0.002)

    liquidity_pools = []
    wick_outliers_count = 0

    if len(high_peaks) >= 2:
        high_x = high_peaks
        high_y = df['High'].iloc[high_peaks].values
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
        upper_slope, upper_intercept = 0.0, float(df['High'].max())
        
    if len(low_peaks) >= 2:
        low_x = low_peaks
        low_y = df['Low'].iloc[low_peaks].values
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
        lower_slope, lower_intercept = 0.0, float(df['Low'].min())

    x_start = 0
    x_end = max(1, n - 1)
    
    u_start = float(upper_slope * x_start + upper_intercept)
    u_end = float(upper_slope * x_end + upper_intercept)
    l_start = float(lower_slope * x_start + lower_intercept)
    l_end = float(lower_slope * x_end + lower_intercept)
    
    # Range harga keseluruhan
    max_h = float(df['High'].max())
    min_l = float(df['Low'].min())
    price_span = max(max_h - min_l, last_close * 0.001)
    min_margin = price_span * 0.015

    # Pastikan upper selalu >= lower + min_margin di kedua ujung rentang
    if u_start < l_start + min_margin:
        mid_s = (u_start + l_start) / 2
        u_start = mid_s + min_margin / 2
        l_start = mid_s - min_margin / 2
        
    if u_end < l_end + min_margin:
        mid_e = (u_end + l_end) / 2
        u_end = mid_e + min_margin / 2
        l_end = mid_e - min_margin / 2

    # Clamp batas agar garis tidak melesat jauh di luar range grafik
    u_start = min(max(u_start, min_l), max_h * 1.05)
    u_end = min(max(u_end, min_l), max_h * 1.05)
    l_start = max(min(l_start, max_h), min_l * 0.95)
    l_end = max(min(l_end, max_h), min_l * 0.95)
    
    # Validasi kepastian margin
    if u_start <= l_start:
        u_start = l_start + min_margin
    if u_end <= l_end:
        u_end = l_end + min_margin
        
    upper_line = [
        {"x": int(x_start), "price": round(u_start, dec)},
        {"x": int(x_end), "price": round(u_end, dec)}
    ]
    lower_line = [
        {"x": int(x_start), "price": round(l_start, dec)},
        {"x": int(x_end), "price": round(l_end, dec)}
    ]
    
    eff_upper_slope = (u_end - u_start) / x_end
    eff_lower_slope = (l_end - l_start) / x_end
    
    return {
        "upper_slope": float(eff_upper_slope),
        "upper_intercept": float(u_start),
        "lower_slope": float(eff_lower_slope),
        "lower_intercept": float(l_start),
        "upper_line": upper_line,
        "lower_line": lower_line,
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


def calculate_hurst_exponent(series: pd.Series, max_lag: int = 20) -> float:
    """
    Menghitung Hurst Exponent (H) menggunakan metode Rescaled Range (R/S) klasik
    pada log-return hingga 120 bar terakhir:
      - H > 0.55: Persistent / Trending Market
      - H < 0.45: Anti-persistent / Mean-Reverting (Ranging) Market
      - H ~ 0.50: Random Walk
    """
    clean = series.dropna().tail(120).values.astype(float)
    if len(clean) < 32:
        return 0.50

    returns = np.diff(np.log(np.maximum(clean, 1e-12)))
    n_ret = len(returns)
    chunk_sizes = [8, 12, 16, 24, 32, 48]
    valid_sizes = []
    rs_values = []

    for size in chunk_sizes:
        if size > n_ret // 2:
            continue
        n_chunks = n_ret // size
        chunk_rs = []
        for k in range(n_chunks):
            seg = returns[k * size:(k + 1) * size]
            s_std = float(np.std(seg, ddof=1)) if len(seg) > 1 else 0.0
            if s_std <= 1e-12:
                continue
            dev = np.cumsum(seg - np.mean(seg))
            r_range = float(np.max(dev) - np.min(dev))
            if r_range > 0:
                chunk_rs.append(r_range / s_std)
        if chunk_rs:
            valid_sizes.append(size)
            rs_values.append(float(np.mean(chunk_rs)))

    if len(valid_sizes) < 3:
        return 0.50

    poly = np.polyfit(np.log(valid_sizes), np.log(rs_values), 1)
    hurst = float(poly[0])
    return round(float(np.clip(hurst, 0.15, 0.85)), 3)


def detect_market_regime(df: pd.DataFrame) -> dict:
    """
    Deteksi Rezim Pasar Kuantitatif (ADX(14) & Hurst Exponent):
      - TRENDING (ADX > 25 & H > 0.55): Bobot 70% Trend-Following, 30% Oscillator (Matikan sinyal counter-trend RSI/Stoch!)
      - MEAN_REVERTING (ADX < 20 atau H < 0.45): Bobot 75% Mean-Reversion (SFP, Stoch, RSI, BB), 25% Trend.
      - TRANSITIONAL: Bobot seimbang 50% / 50%.
    """
    adx_info = calculate_adx(df, 14)
    adx_val = adx_info["adx"]
    hurst_val = calculate_hurst_exponent(df['Close'])

    if adx_val > 25.0 and hurst_val > 0.55:
        regime = "TRENDING"
        trend_weight = 0.70
        osc_weight = 0.30
        disable_counter_trend = True
        desc = f"Trending Kuat (ADX {adx_val:.1f}, Hurst {hurst_val:.2f}) — Prioritas 70% Trend-Following"
    elif adx_val < 20.0 or hurst_val < 0.45:
        regime = "MEAN_REVERTING"
        trend_weight = 0.25
        osc_weight = 0.75
        disable_counter_trend = False
        desc = f"Mean-Reverting / Ranging (ADX {adx_val:.1f}, Hurst {hurst_val:.2f}) — Prioritas 75% Oscillator & SFP"
    else:
        regime = "TRANSITIONAL"
        trend_weight = 0.50
        osc_weight = 0.50
        disable_counter_trend = False
        desc = f"Transisi Rezim (ADX {adx_val:.1f}, Hurst {hurst_val:.2f}) — Bobot Seimbang 50/50"

    return {
        "market_regime": regime,
        "adx_14": adx_val,
        "plus_di": adx_info["plus_di"],
        "minus_di": adx_info["minus_di"],
        "hurst_exponent": hurst_val,
        "trend_weight": trend_weight,
        "oscillator_weight": osc_weight,
        "disable_counter_trend_oscillator": disable_counter_trend,
        "description": desc,
    }


_btc_gate_cache: dict = {"data": None, "ts": 0.0}


def check_btc_gate(df: pd.DataFrame, symbol: str = "BTC_USDT") -> dict:
    """
    Filter Korelasi Induk BTC (BTC Gate) & Relative Strength (RS_Alt/BTC):
      - Mengambil & meng-cache status BTC_USDT 1h selama 30 detik.
      - Menghitung RS_Alt/BTC = Return_Alt(12 bar) - Return_BTC(12 bar).
      - Jika BTC_USDT sedang mengalami Dump keras (Return < -1.5% dan di bawah EMA-20),
        blokir sinyal LONG pada Altcoin kecuali RS_Alt/BTC > +2.0% (Decoupled Strong Leader).
    """
    from app.services.market_data import resolve_symbol, fetch_ohlcv

    f_sym = resolve_symbol(symbol, "futures")
    now_ts = time.time()

    # Hitung return 12 bar aset saat ini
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
            "btc_1h_regime": btc_state,
            "btc_return_12bar_pct": round(alt_ret_12, 2),
            "alt_rs_vs_btc_pct": 0.0,
            "btc_gate_status": "MASTER_INDEX",
            "allow_alt_long": True,
        }

    # Ambil cache BTC_USDT 1h
    btc_df = None
    if _btc_gate_cache["data"] is not None and (now_ts - _btc_gate_cache["ts"]) < 30.0:
        btc_df = _btc_gate_cache["data"]
    else:
        try:
            btc_df = fetch_ohlcv("BTC_USDT", interval="1h", limit=40)
            if btc_df is not None and len(btc_df) >= 15:
                _btc_gate_cache["data"] = btc_df
                _btc_gate_cache["ts"] = now_ts
        except Exception:
            btc_df = None

    if btc_df is None or len(btc_df) < 13:
        return {
            "btc_1h_regime": "NEUTRAL",
            "btc_return_12bar_pct": 0.0,
            "alt_rs_vs_btc_pct": round(alt_ret_12, 2),
            "btc_gate_status": "PASS",
            "allow_alt_long": True,
        }

    btc_close = float(btc_df['Close'].iloc[-1])
    btc_prev1 = float(btc_df['Close'].iloc[-2])
    btc_prev12 = float(btc_df['Close'].iloc[-13])
    btc_ema20 = float(calculate_ema(btc_df['Close'], 20).iloc[-1])

    btc_ret_1h = ((btc_close - btc_prev1) / btc_prev1) * 100.0 if btc_prev1 > 0 else 0.0
    btc_ret_12 = ((btc_close - btc_prev12) / btc_prev12) * 100.0 if btc_prev12 > 0 else 0.0
    rs_alt_btc = alt_ret_12 - btc_ret_12

    is_btc_dumping = (btc_ret_1h < -1.5 or btc_ret_12 < -3.5) and (btc_close < btc_ema20)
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
        "btc_1h_regime": btc_regime,
        "btc_return_1h_pct": round(btc_ret_1h, 2),
        "btc_return_12bar_pct": round(btc_ret_12, 2),
        "alt_rs_vs_btc_pct": round(rs_alt_btc, 2),
        "btc_gate_status": gate_status,
        "allow_alt_long": allow_long,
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

    is_short = str(direction).upper() == "SHORT"
    entry = float(tp_sl.get("maker_limit_entry") or tp_sl.get("breakout_price") or close)
    sl = float(tp_sl.get("sl") or (entry * 1.02 if is_short else entry * 0.98))
    tp = float(tp_sl.get("tp") or (entry * 0.96 if is_short else entry * 1.04))
    tp1 = float(tp_sl.get("tp1") or tp)
    entry_zone = tp_sl.get("entry_zone") or {}
    liq_sweep_lvl = tp_sl.get("liquidity_sweep_level")
    entry_warning = tp_sl.get("entry_warning")

    if is_short:
        risk = max(abs(sl - entry), 1e-9)
        reward = max(abs(entry - tp), 0.0)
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

    if score_pts <= 1:
        confidence_tier = "Rendah"
    elif score_pts <= 3:
        confidence_tier = "Sedang"
    else:
        confidence_tier = "Tinggi"

    ema_confirm_str = f"EMA 20 ({ema20:.2f}) di {'atas' if ema20 > close else 'bawah'} harga; Stoch %K {stoch_k:.0f} / %D {stoch_d:.0f}"
    invalidation_text = (
        f"Invalid jika candle {timeframe.upper()} close di {'atas' if is_short else 'bawah'} {sl:.2f}"
    )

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

    # --- Backtest Historis Strategi (EMA 20 + Stoch 14,3,3 + ATR TP/SL) ---
    stoch_k_s, stoch_d_s = calculate_stochastic(df, 14, 3, 3)
    atr_s = calculate_atr(df, 14)
    closes = df['Close'].values
    highs = df['High'].values
    lows = df['Low'].values
    ema20_vals = ema20_series.values
    k_vals = stoch_k_s.values
    d_vals = stoch_d_s.values
    atr_vals = atr_s.values

    wins = 0
    losses = 0
    rr_realized = []
    equity = [100.0]
    risk_per_trade_pct = 1.0  # 1% risiko per transaksi

    i = 20
    n_bars = len(df)
    while i < n_bars - 6:
        c_i = float(closes[i])
        e_i = float(ema20_vals[i])
        k_i = float(k_vals[i])
        d_i = float(d_vals[i])
        a_i = max(float(atr_vals[i]), c_i * 0.002)

        # Sinyal searah bias saat ini maupun sebaliknya pada histori bar
        sig_dir = None
        if c_i < e_i and k_i < d_i and k_i > 30:
            sig_dir = "SHORT"
        elif c_i > e_i and k_i > d_i and k_i < 70:
            sig_dir = "LONG"

        if sig_dir:
            sl_dist = 1.5 * a_i
            tp_dist = 2.4 * a_i
            t_sl = c_i + sl_dist if sig_dir == "SHORT" else c_i - sl_dist
            t_tp = c_i - tp_dist if sig_dir == "SHORT" else c_i + tp_dist

            outcome = None
            bars_held = 1
            for j in range(i + 1, min(i + 16, n_bars)):
                bars_held = j - i
                if sig_dir == "SHORT":
                    if highs[j] >= t_sl:
                        outcome = "LOSS"
                        break
                    if lows[j] <= t_tp:
                        outcome = "WIN"
                        break
                else:
                    if lows[j] <= t_sl:
                        outcome = "LOSS"
                        break
                    if highs[j] >= t_tp:
                        outcome = "WIN"
                        break

            fee_rt_pct = float(settings.MEXC_MAKER_FEE_PCT + settings.MEXC_TAKER_FEE_PCT)
            sl_pct = (sl_dist / c_i) * 100.0 if c_i > 0 else 1.0
            fee_in_r = (fee_rt_pct / sl_pct) if sl_pct > 0 else 0.02

            if outcome == "WIN":
                wins += 1
                trade_rr = round(max(0.0, (tp_dist / sl_dist) - fee_in_r), 2)
                rr_realized.append(trade_rr)
                equity.append(equity[-1] * (1.0 + (risk_per_trade_pct * trade_rr) / 100.0))
                i += max(2, bars_held)
                continue
            elif outcome == "LOSS":
                losses += 1
                loss_r = round(-(1.0 + fee_in_r), 2)
                rr_realized.append(loss_r)
                equity.append(equity[-1] * (1.0 + (risk_per_trade_pct * loss_r) / 100.0))
                i += max(2, bars_held)
                continue
        i += 1

    total_trades = wins + losses
    if total_trades > 0:
        win_rate = round((wins / total_trades) * 100, 1)
        avg_rr = round(float(np.mean([r for r in rr_realized if r > 0])) if wins > 0 else 0.0, 2)
        eq_arr = np.array(equity)
        peaks = np.maximum.accumulate(eq_arr)
        drawdowns = (peaks - eq_arr) / peaks * 100.0
        max_dd = round(float(np.max(drawdowns)), 2)
    else:
        win_rate = 0.0
        avg_rr = 0.0
        max_dd = 0.0

    dec = _dec(close)
    return {
        "direction_label": "Short (Bias Bearish)" if is_short else "Long (Bias Bullish)",
        "direction": "SHORT" if is_short else "LONG",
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
        "backtest": {
            "sample_bars": int(n_bars),
            "total_trades": int(total_trades),
            "has_sufficient_sample": bool(total_trades >= 3),
            "win_rate_pct": win_rate,
            "avg_rr": avg_rr,
            "max_drawdown_pct": max_dd,
            "strategy_name": "EMA 20 + Stoch (14,3,3) + ATR Band (Net Fee)",
        },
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
) -> dict:
    """
    Evaluasi kuantitatif multi-faktor v3.0 untuk menentukan arah sinyal (LONG vs SHORT):
      - Menggunakan Market Regime Detector (ADX(14) & Hurst Exponent) untuk adaptasi bobot
        Trend-Following (70/30) vs Mean-Reverting (25/75) dan mematikan sinyal counter-trend
        oscillator saat rezim Trending kuat.
      - Mengintegrasikan Swing Failure Pattern (SFP) Stop-Hunt Detector.
      - Mengintegrasikan BTC Gate & Relative Strength (RS_Alt/BTC).
    """
    close = float(df['Close'].iloc[-1])
    ema20 = float(calculate_ema(df['Close'], 20).iloc[-1])
    ema50 = float(calculate_ema(df['Close'], 50).iloc[-1])

    regime_info = detect_market_regime(df)
    sfp_info = pattern_res.get("sfp_info") or detect_sfp_stop_hunt(df)
    btc_gate = check_btc_gate(df, symbol=symbol)

    trend_score = 0.0
    osc_score = 0.0
    reasons = []

    # 1. Pola Chart Geometri (Trend / Structure Component)
    ptype = str(pattern_res.get("type", "")).upper()
    pname = pattern_res.get("pattern", "Channel")
    if "STRONG BULL" in ptype:
        trend_score += 35
        reasons.append(f"Pola {pname} (Strong Bullish +35)")
    elif "BULL" in ptype:
        trend_score += 25
        reasons.append(f"Pola {pname} (Bullish +25)")
    elif "STRONG BEAR" in ptype:
        trend_score -= 35
        reasons.append(f"Pola {pname} (Strong Bearish -35)")
    elif "BEAR" in ptype:
        trend_score -= 25
        reasons.append(f"Pola {pname} (Bearish -25)")
    else:
        upper_slope = pattern_res.get("trendlines", {}).get("upper_slope", 0)
        lower_slope = pattern_res.get("trendlines", {}).get("lower_slope", 0)
        if upper_slope < -0.0001 and lower_slope < -0.0001:
            trend_score -= 10
            reasons.append("Channel miring ke bawah (-10)")
        elif upper_slope > 0.0001 and lower_slope > 0.0001:
            trend_score += 10
            reasons.append("Channel miring ke atas (+10)")

    # 2. Struktur Tren Moving Average (EMA 20 & 50) & MACD
    if close < ema20 < ema50:
        trend_score -= 28
        reasons.append("Harga di bawah EMA 20 & EMA 50 (Strong Downtrend -28)")
    elif close < ema20:
        trend_score -= 15
        reasons.append("Harga di bawah EMA 20 (-15)")
    elif close > ema20 > ema50:
        trend_score += 28
        reasons.append("Harga di atas EMA 20 & EMA 50 (Strong Uptrend +28)")
    elif close > ema20:
        trend_score += 15
        reasons.append("Harga di atas EMA 20 (+15)")

    hist = float(macd_hist)
    if hist < 0:
        trend_score -= 12
        reasons.append(f"MACD Hist negatif ({hist:+.4f}) (-12)")
    elif hist > 0:
        trend_score += 12
        reasons.append(f"MACD Hist positif ({hist:+.4f}) (+12)")

    fib_trend = str(fib_data.get("trend", "")).lower() if fib_data else ""
    if fib_trend == "down":
        trend_score -= 15
        reasons.append("Struktur impulse Fibo turun (Swing High -> Low) (-15)")
    elif fib_trend == "up":
        trend_score += 15
        reasons.append("Struktur impulse Fibo naik (Swing Low -> High) (+15)")

    # 3. Oscillator & Mean-Reversion (RSI, Stoch 14 3 3, SFP Stop-Hunt)
    rsi = float(rsi_val)
    if rsi < 45:
        osc_score -= 15
    elif rsi > 55:
        osc_score += 15

    stoch_bias = str(stoch_data.get("bias", "")).upper()
    stoch_k = float(stoch_data.get("k", 50))
    stoch_d = float(stoch_data.get("d", 50))
    if "STRONG BEAR" in stoch_bias or (stoch_k < stoch_d and stoch_k > 70):
        # Jika TRENDING kuat ke atas, matikan sinyal counter-trend overbought
        if regime_info["disable_counter_trend_oscillator"] and trend_score > 20:
            reasons.append(f"Rezim TRENDING (ADX {regime_info['adx_14']:.1f}): Sinyal counter-trend Stoch Overbought diabaikan")
        else:
            osc_score -= 24
            reasons.append(f"Stoch 14 3 3 Bearish Cross di zona overbought (%K={stoch_k:.1f}) (-24)")
    elif "BEAR" in stoch_bias or stoch_k < stoch_d:
        osc_score -= 12
    elif "STRONG BULL" in stoch_bias or (stoch_k > stoch_d and stoch_k < 30):
        if regime_info["disable_counter_trend_oscillator"] and trend_score < -20:
            reasons.append(f"Rezim TRENDING (ADX {regime_info['adx_14']:.1f}): Sinyal counter-trend Stoch Oversold diabaikan")
        else:
            osc_score += 24
            reasons.append(f"Stoch 14 3 3 Bullish Cross di zona oversold (%K={stoch_k:.1f}) (+24)")
    elif "BULL" in stoch_bias or stoch_k > stoch_d:
        osc_score += 12

    # 4. Swing Failure Pattern (SFP) / Stop-Hunt Reversal
    sfp_state = sfp_info.get("sfp_detected", "NONE")
    if sfp_state == "BULLISH_SFP":
        osc_score += 35
        reasons.append(f"Terdeteksi Bullish SFP Stop-Hunt di bawah {sfp_info.get('swept_level')} (+35)")
    elif sfp_state == "BEARISH_SFP":
        osc_score -= 35
        reasons.append(f"Terdeteksi Bearish SFP Upthrust di atas {sfp_info.get('swept_level')} (-35)")

    # 5. Candlestick Formations
    for cp in pattern_res.get("candlestick_patterns", []):
        cp_bias = cp.get("bias")
        if cp_bias == "Bearish":
            osc_score -= 10
            reasons.append(f"Candle {cp.get('name')} (-10)")
        elif cp_bias == "Bullish":
            osc_score += 10
            reasons.append(f"Candle {cp.get('name')} (+10)")

    # Gabungkan sesuai bobot Rezim Pasar (Trending 70/30 vs Mean-Reverting 25/75 vs Transitional 50/50)
    w_t = regime_info["trend_weight"]
    w_o = regime_info["oscillator_weight"]
    combined = (trend_score * w_t + osc_score * w_o) * 1.45

    # Tambahan dorongan dari Orderflow Layer 2 jika tersedia
    if orderflow_data:
        of_score = float(orderflow_data.get("orderflow_score") or 0.0)
        combined += of_score * 0.25

    score = int(np.clip(round(combined), -100, 100))

    if score <= -12:
        direction = "SHORT"
        is_bearish = True
        signal_type = "Strong Bearish" if score <= -40 else "Bearish"
    elif score >= 12:
        direction = "LONG"
        is_bearish = False
        signal_type = "Strong Bullish" if score >= 40 else "Bullish"
    else:
        # Zona Netral (-11 .. +11): Cegah flip-flop liar tiap menit!
        # Gunakan tren struktural EMA 20 vs EMA 50 (makro), bukan micro-tick harga ke EMA 20
        if ema20 < ema50:
            direction = "SHORT"
            is_bearish = True
            signal_type = "Bearish (Struktur EMA20 < EMA50)"
        elif ema20 > ema50:
            direction = "LONG"
            is_bearish = False
            signal_type = "Bullish (Struktur EMA20 > EMA50)"
        else:
            direction = "SHORT" if close < ema20 else "LONG"
            is_bearish = (direction == "SHORT")
            signal_type = "Bearish" if is_bearish else "Bullish"

    # 6. Evaluasi BTC Gatekeeper (Blokir LONG Altcoin saat BTC Dump keras kecuali RS > +2%)
    btc_blocked = False
    if direction == "LONG" and not btc_gate.get("allow_alt_long", True):
        btc_blocked = True
        reasons.append(
            f"BTC GATEKEEPER: BTC_USDT sedang Dump ({btc_gate.get('btc_return_1h_pct', 0):+.2f}% 1h) & "
            f"RS Alt/BTC ({btc_gate.get('alt_rs_vs_btc_pct', 0):+.2f}%) < +2.0% — Sinyal LONG ditahan!"
        )

    confidence = min(95, max(58, 52 + abs(score) // 2))
    if btc_blocked:
        confidence = max(40, confidence - 20)

    return {
        "direction": direction,
        "is_bearish": is_bearish,
        "signal_type": signal_type,
        "score": score,
        "confidence": confidence,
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
    win_rate_pct: float = 56.0,
    adx_val: float = 22.0,
    obi_val: float = 0.0,
    spread_pct: float = 0.01,
    funding_rate_pct: float = 0.01,
    max_zero_slippage_usdt: float = 25000.0,
    df: Optional[pd.DataFrame] = None,
    fib_data: Optional[dict] = None,
    current_price: Optional[float] = None,
):
    """
    ATRED v3.1 - Mesin Eksekusi Anti-Telat & Anti-Stop-Hunt (0% Maker Fee):
      - Selalu mengacu pada harga aktif terbaru (`curr_p`) dan struktur mikro 3-6 candle terakhir
        agar sinyal TIDAK PERNAH telat (tidak tertinggal di pullback 8-15 candle lalu setelah harga sudah sampai TP1).
      - Saat harga sedang berkonsolidasi / retest mikro (seperti area lingkaran sinyal), entry langsung
        ditempatkan pada area aktif (`ACTIVE_NOW` - Pasang Posisi Sekarang).
      - Target `TP1` dan `TP2` dijamin matematis SELALU berada di depan `curr_p` dan `maker_limit_entry`.
    """
    sig_str = str(signal_type or "").upper()
    if direction:
        is_bearish = (str(direction).upper() == "SHORT")
    else:
        is_bearish = any(w in sig_str for w in ["BEAR", "SHORT", "SELL", "DROP", "DOWN"])

    curr_p = float(current_price if (current_price is not None and current_price > 0) else breakout_price)
    dec = _dec(curr_p)
    safe_atr = max(float(atr_14 or 0.0), curr_p * 0.0025)

    # Ekstraksi Struktur Mikro (3-6 bar untuk titik entry aktif) & Struktur Mayor (45 bar untuk konteks)
    if df is not None and len(df) >= 6:
        lookback_major = min(len(df), 45)
        major_high = float(df['High'].tail(lookback_major).max())
        major_low = float(df['Low'].tail(lookback_major).min())
        recent_3_high = float(df['High'].tail(3).max())
        recent_3_low = float(df['Low'].tail(3).min())
        recent_6_high = float(df['High'].tail(6).max())
        recent_6_low = float(df['Low'].tail(6).min())
        minor_high = recent_6_high
        minor_low = recent_6_low
    else:
        major_high = float(swing_high) if (swing_high is not None and swing_high > 0) else (curr_p + 1.5 * safe_atr)
        major_low = float(swing_low) if (swing_low is not None and swing_low > 0) else max(curr_p * 0.85, curr_p - 1.5 * safe_atr)
        recent_3_high = curr_p + 0.35 * safe_atr
        recent_3_low = max(curr_p * 0.85, curr_p - 0.35 * safe_atr)
        recent_6_high = curr_p + 0.65 * safe_atr
        recent_6_low = max(curr_p * 0.85, curr_p - 0.65 * safe_atr)
        minor_high = recent_6_high
        minor_low = recent_6_low

    major_high = max(major_high, minor_high, curr_p + 0.3 * safe_atr)
    major_low = min(major_low, minor_low, curr_p - 0.3 * safe_atr)
    struct_range = max(major_high - major_low, safe_atr * 2.0)

    # Pilih tipe entry optimal: Maker Limit (0% Fee)
    is_extreme_momentum = (adx_val > 32.0) and ((obi_val < -0.35) if is_bearish else (obi_val > 0.35))
    recommended_entry_type = "TAKER_BREAKOUT_002_FEE" if is_extreme_momentum else "MAKER_LIMIT_0_FEE"

    # Cek apakah 3 candle terakhir sedang dalam fase jeda/pullback mikro (Area Lingkaran Sinyal Aktif)
    is_compact_pause = (recent_3_high - recent_3_low) <= 1.65 * safe_atr

    if is_bearish:
        direction = "SHORT"
        is_in_pullback_now = is_compact_pause or ((recent_3_high - curr_p) <= 0.50 * safe_atr)
        if is_in_pullback_now:
            # Harga sedang berada di titik sinyal (lingkaran kuning aktif) -> Pasang posisi sekarang!
            maker_limit_entry = curr_p + 0.06 * safe_atr
            entry_zone_low = max(recent_3_low, curr_p - 0.12 * safe_atr)
            entry_zone_high = min(recent_3_high + 0.12 * safe_atr, curr_p + 0.32 * safe_atr)
        else:
            # Baru saja terjadi candle impuls besar -> tempatkan order limit di retest mikro terdekat (bukan di swing lama!)
            maker_limit_entry = curr_p + 0.28 * safe_atr
            entry_zone_low = curr_p + 0.08 * safe_atr
            entry_zone_high = curr_p + 0.45 * safe_atr

        if entry_zone_high <= entry_zone_low:
            entry_zone_high = entry_zone_low + 0.25 * safe_atr

        aggressive_entry = curr_p
        liquidity_sweep_level = recent_6_high

        # Protected Stop Loss di atas swing mikro terbaru (dibatasi agar proporsional 1.15x - 1.95x ATR)
        sl = max(
            recent_6_high + 0.30 * safe_atr,
            entry_zone_high + 0.65 * safe_atr,
            maker_limit_entry + 1.15 * safe_atr,
        )
        if (sl - maker_limit_entry) > 1.95 * safe_atr:
            sl = max(entry_zone_high + 0.65 * safe_atr, maker_limit_entry + 1.60 * safe_atr)

        ref_entry = aggressive_entry if is_extreme_momentum else maker_limit_entry
        risk = max(sl - ref_entry, safe_atr * 0.85)

        # Target Profit WAJIB di bawah min(curr_p, ref_entry) agar TP1 tidak pernah berada di harga sekarang!
        base_low = min(curr_p, ref_entry)
        tp1_price = base_low - max(1.25 * safe_atr, 1.05 * risk)
        tp2_price = min(tp1_price - 1.05 * safe_atr, base_low - max(2.35 * safe_atr, 1.95 * risk))

        if tp2_price <= 0:
            tp2_price = curr_p * 0.94
        if tp1_price <= 0 or tp1_price >= base_low:
            tp1_price = base_low - 1.2 * safe_atr

        reward_tp1 = max(ref_entry - tp1_price, 0.0)
        reward_tp2 = max(ref_entry - tp2_price, 0.0)
    else:
        direction = "LONG"
        is_in_pullback_now = is_compact_pause or ((curr_p - recent_3_low) <= 0.50 * safe_atr)
        if is_in_pullback_now:
            # Harga sedang berada di titik sinyal (lingkaran kuning aktif) -> Pasang posisi sekarang!
            maker_limit_entry = curr_p - 0.06 * safe_atr
            entry_zone_low = max(recent_3_low - 0.12 * safe_atr, curr_p - 0.32 * safe_atr)
            entry_zone_high = min(recent_3_high, curr_p + 0.12 * safe_atr)
        else:
            # Baru saja terjadi candle impuls besar -> tempatkan order limit di retest mikro terdekat
            maker_limit_entry = curr_p - 0.28 * safe_atr
            entry_zone_low = curr_p - 0.45 * safe_atr
            entry_zone_high = curr_p - 0.08 * safe_atr

        if entry_zone_low <= 0 or entry_zone_high <= entry_zone_low:
            entry_zone_low = max(curr_p * 0.5, curr_p - 0.35 * safe_atr)
            entry_zone_high = curr_p + 0.10 * safe_atr

        aggressive_entry = curr_p
        liquidity_sweep_level = recent_6_low

        # Protected Stop Loss di bawah swing mikro terbaru (dibatasi agar proporsional 1.15x - 1.95x ATR)
        sl = min(
            recent_6_low - 0.30 * safe_atr,
            entry_zone_low - 0.65 * safe_atr,
            maker_limit_entry - 1.15 * safe_atr,
        )
        if (maker_limit_entry - sl) > 1.95 * safe_atr or sl <= 0:
            sl = max(curr_p * 0.85, min(entry_zone_low - 0.65 * safe_atr, maker_limit_entry - 1.60 * safe_atr))

        ref_entry = aggressive_entry if is_extreme_momentum else maker_limit_entry
        risk = max(ref_entry - sl, safe_atr * 0.85)

        # Target Profit WAJIB di atas max(curr_p, ref_entry) agar TP1 tidak pernah berada di harga sekarang!
        base_high = max(curr_p, ref_entry)
        tp1_price = base_high + max(1.25 * safe_atr, 1.05 * risk)
        tp2_price = max(tp1_price + 1.05 * safe_atr, base_high + max(2.35 * safe_atr, 1.95 * risk))

        reward_tp1 = max(tp1_price - ref_entry, 0.0)
        reward_tp2 = max(tp2_price - ref_entry, 0.0)

    # Blended reward (50% TP1 + 50% TP2) & full TP2 reward
    blended_reward = 0.5 * reward_tp1 + 0.5 * reward_tp2
    gross_rr = round(reward_tp2 / risk, 2) if risk > 0 else 2.0

    # Kalkulasi Biaya Round-Trip MEXC:
    fee_entry_exit_pct = (settings.MEXC_TAKER_FEE_PCT * 2.0) if is_extreme_momentum else (settings.MEXC_MAKER_FEE_PCT + settings.MEXC_TAKER_FEE_PCT)
    fee_rt_pct = fee_entry_exit_pct + max(0.005, float(spread_pct or 0.01) * 0.5) + abs(float(funding_rate_pct or 0.0)) * 0.5

    risk_pct = (risk / ref_entry) * 100.0 if ref_entry > 0 else 1.0
    reward_tp2_pct = (reward_tp2 / ref_entry) * 100.0 if ref_entry > 0 else 2.0
    blended_reward_pct = (blended_reward / ref_entry) * 100.0 if ref_entry > 0 else 1.8

    net_reward_pct = max(0.0, reward_tp2_pct - fee_rt_pct)
    net_risk_pct = risk_pct + fee_rt_pct
    net_rr = round(net_reward_pct / net_risk_pct, 2) if net_risk_pct > 0 else gross_rr

    # Probabilitas menang (p) dikalibrasi konservatif (maks 68% agar EV & Kelly tidak terlalu agresif)
    p = float(np.clip(win_rate_pct / 100.0, 0.30, 0.68))
    q = 1.0 - p
    ev_net_pct = round((p * blended_reward_pct) - (q * risk_pct) - fee_rt_pct, 3)

    # Gatekeeper Eksekusi
    if ev_net_pct > settings.MIN_NET_EV_PCT and net_rr >= settings.MIN_NET_RR:
        trade_validity = "EXECUTABLE_HIGH_EDGE"
    else:
        trade_validity = "SKIP_LOW_EV"

    # Half-Kelly Criterion & Safe Max Leverage (Risiko 1.0% ekuitas per transaksi)
    b = max(net_rr, 0.1)
    full_kelly = max(0.0, (p * b - q) / b)
    half_kelly_pct = round(float(np.clip(0.5 * full_kelly * 100.0, 1.0, 25.0)), 2)

    account_risk_per_trade_pct = 1.0
    safe_max_lev = int(np.clip(np.floor(account_risk_per_trade_pct / max(risk_pct + 0.15, 0.05)), 1, 20))

    dist_to_entry_atr = abs(maker_limit_entry - curr_p) / safe_atr if safe_atr > 0 else 0.0
    is_chasing_dangerous = bool(dist_to_entry_atr >= 0.35)
    ez_low_r = round(float(entry_zone_low), dec)
    ez_high_r = round(float(entry_zone_high), dec)
    sweep_r = round(float(liquidity_sweep_level), dec)
    sl_r = round(float(sl), dec)

    active_pivot_bars_ago = 1
    active_pivot_price = round(float(recent_3_high if is_bearish else recent_3_low), dec)
    prev_pivot_bars_ago = None
    prev_pivot_price = None

    if dist_to_entry_atr <= 0.25 or (ez_low_r <= curr_p <= ez_high_r):
        moment_status = "ACTIVE_NOW"
        moment_label = f"🟢 PASANG POSISI SEKARANG (Area Sinyal Aktif @ {round(float(maker_limit_entry), dec)})"
        entry_warning = (
            f"SINYAL AKTIF SEKARANG (BELUM LEWAT): Harga saat ini ({round(curr_p, dec)}) tepat berada di titik pasang posisi "
            f"({ez_low_r} - {ez_high_r}). Target TP1 {round(float(tp1_price), dec)} & TP2 {round(float(tp2_price), dec)} berada di depan harga."
        )
    else:
        moment_status = "WAITING_RETEST"
        moment_label = f"🟡 BARU MEMASUKI: TUNGGU RETEST KE {round(float(maker_limit_entry), dec)}"
        entry_warning = (
            f"SINYAL BARU (BELUM LEWAT): Pasang Limit {direction} di {round(float(maker_limit_entry), dec)} "
            f"(zona {ez_low_r} - {ez_high_r}) dengan target ke depan TP1 {round(float(tp1_price), dec)} & TP2 {round(float(tp2_price), dec)}."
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
    if signal_circles.get("passed"):
        prev_pivot_bars_ago = signal_circles["passed"]["bars_ago"]
        prev_pivot_price = signal_circles["passed"]["price"]

    return {
        "tp": round(float(tp2_price), dec),
        "tp1": round(float(tp1_price), dec),
        "tp2": round(float(tp2_price), dec),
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
            "label": "area pasang posisi aktif" if moment_status == "ACTIVE_NOW" else "area order baru (di depan)",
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
            "action": "CLOSE_50_PCT_AND_MOVE_SL_TO_BREAKEVEN",
        },
        "take_profit_2": {
            "price": round(float(tp2_price), dec),
            "size_pct": 50,
            "action": "TRAIL_REMAINING_50_PCT_BY_EMA20",
        },
        "risk_reward": gross_rr,
        "gross_rr": gross_rr,
        "net_rr_after_mexc_fees": net_rr,
        "net_expected_value_pct": ev_net_pct,
        "round_trip_fee_pct": round(fee_rt_pct, 4),
        "trade_validity": trade_validity,
        "position_sizing": {
            "half_kelly_capital_fraction_pct": half_kelly_pct,
            "safe_max_leverage": f"{safe_max_lev}x",
            "safe_max_leverage_num": safe_max_lev,
            "max_zero_slippage_position_usdt": round(float(max_zero_slippage_usdt), 2),
        },
        "atr": round(float(safe_atr), dec),
        "direction": direction,
        "is_bearish": is_bearish,
    }
