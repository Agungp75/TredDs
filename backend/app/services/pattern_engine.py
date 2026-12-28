import numpy as np
import pandas as pd
from app.core.quantitative import (
    detect_pivots,
    calculate_trendlines,
    detect_sfp_stop_hunt,
    calculate_atr,
    calculate_bollinger_bands,
)


def _validate_double_bottom(
    df: pd.DataFrame,
    low_peaks: np.ndarray,
    atr_val: float,
) -> dict | None:
    """
    Validasi 4 syarat ketat Double Bottom (W-Pattern):
      1. Dua lembah terakhir sejajar dalam toleransi max(1.5%, 0.75 * ATR) & jarak >= 4 bar.
      2. Tren pendahulu turun >= 2.5 * ATR sebelum lembah pertama.
      3. Kedalaman neckline (puncak tengah di antara 2 lembah) >= 1.8 * ATR.
      4. Status bertingkat:
         - Batal otomatis jika close setelah lembah ke-2 menembus ke bawah lembah - 0.25 * ATR.
         - CONFIRMED (confidence 84%): candle close menembus neckline + volume > 1.2x SMA20.
         - FORMING (confidence 58%): harga memantul di atas lembah ke-2 tetapi belum menembus neckline.
    """
    if len(low_peaks) < 2 or atr_val <= 0:
        return None

    idx1, idx2 = int(low_peaks[-2]), int(low_peaks[-1])
    if (idx2 - idx1) < 4:
        return None

    low1 = float(df["Low"].iloc[idx1])
    low2 = float(df["Low"].iloc[idx2])
    if low1 <= 0 or low2 <= 0:
        return None

    tol = max(low1 * 0.015, 0.75 * atr_val)
    if abs(low1 - low2) > tol:
        return None

    # 1. Tren pendahulu (turun >= 2.5 * ATR sebelum lembah pertama & puncak awal > neckline + 0.5 ATR agar bukan box datar)
    prior_start = max(0, idx1 - 25)
    prior_high = float(df["High"].iloc[prior_start:idx1 + 1].max())
    if (prior_high - low1) < 2.5 * atr_val:
        return None

    # 2. Kedalaman neckline di antara kedua lembah (>= 1.8 * ATR)
    neckline = float(df["High"].iloc[idx1:idx2 + 1].max())
    base_low = min(low1, low2)
    height = neckline - base_low
    if height < 1.8 * atr_val:
        return None
    if prior_high < neckline + 0.5 * atr_val:
        return None

    # 3. Auto-invalidation jika harga jebol di bawah lembah kedua
    post_closes = df["Close"].iloc[idx2:].astype(float)
    if len(post_closes) > 0 and float(post_closes.min()) < (base_low - 0.25 * atr_val):
        return None

    latest_close = float(df["Close"].iloc[-1])
    vol_sma = float(df["Volume"].tail(20).mean()) if len(df) >= 5 else float(df["Volume"].mean())
    latest_vol = float(df["Volume"].iloc[-1])
    vol_confirmed = vol_sma > 0 and (latest_vol > 1.2 * vol_sma)

    if latest_close > neckline and vol_confirmed:
        status = "CONFIRMED"
        confidence = 84
        sig_type = "Strong Bullish"
        val_score = 92
    elif latest_close > neckline:
        status = "CONFIRMED_LOW_VOL"
        confidence = 74
        sig_type = "Bullish"
        val_score = 78
    else:
        status = "FORMING"
        confidence = 58
        sig_type = "Bullish"
        val_score = 62

    return {
        "pattern": f"Double Bottom (W-Pattern • {status})",
        "type": sig_type,
        "confidence": confidence,
        "status": status,
        "pivot_index": idx2,
        "validation_score": val_score,
        "neckline": round(neckline, 6),
        "pattern_height": float(height),
    }


def _validate_double_top(
    df: pd.DataFrame,
    high_peaks: np.ndarray,
    atr_val: float,
) -> dict | None:
    """
    Validasi 4 syarat ketat Double Top (M-Pattern) simetris dengan Double Bottom.
    """
    if len(high_peaks) < 2 or atr_val <= 0:
        return None

    idx1, idx2 = int(high_peaks[-2]), int(high_peaks[-1])
    if (idx2 - idx1) < 4:
        return None

    high1 = float(df["High"].iloc[idx1])
    high2 = float(df["High"].iloc[idx2])
    if high1 <= 0 or high2 <= 0:
        return None

    tol = max(high1 * 0.015, 0.75 * atr_val)
    if abs(high1 - high2) > tol:
        return None

    # 1. Tren pendahulu (naik >= 2.5 * ATR sebelum puncak pertama & dasar awal < neckline - 0.5 ATR agar bukan box datar)
    prior_start = max(0, idx1 - 25)
    prior_low = float(df["Low"].iloc[prior_start:idx1 + 1].min())
    if (high1 - prior_low) < 2.5 * atr_val:
        return None

    # 2. Kedalaman neckline (lembah tengah) >= 1.8 * ATR
    neckline = float(df["Low"].iloc[idx1:idx2 + 1].min())
    base_high = max(high1, high2)
    height = base_high - neckline
    if height < 1.8 * atr_val:
        return None
    if prior_low > neckline - 0.5 * atr_val:
        return None

    # 3. Auto-invalidation jika harga menembus di atas puncak kedua
    post_closes = df["Close"].iloc[idx2:].astype(float)
    if len(post_closes) > 0 and float(post_closes.max()) > (base_high + 0.25 * atr_val):
        return None

    latest_close = float(df["Close"].iloc[-1])
    vol_sma = float(df["Volume"].tail(20).mean()) if len(df) >= 5 else float(df["Volume"].mean())
    latest_vol = float(df["Volume"].iloc[-1])
    vol_confirmed = vol_sma > 0 and (latest_vol > 1.2 * vol_sma)

    if latest_close < neckline and vol_confirmed:
        status = "CONFIRMED"
        confidence = 84
        sig_type = "Strong Bearish"
        val_score = 92
    elif latest_close < neckline:
        status = "CONFIRMED_LOW_VOL"
        confidence = 74
        sig_type = "Bearish"
        val_score = 78
    else:
        status = "FORMING"
        confidence = 58
        sig_type = "Bearish"
        val_score = 62

    return {
        "pattern": f"Double Top (M-Pattern • {status})",
        "type": sig_type,
        "confidence": confidence,
        "status": status,
        "pivot_index": idx2,
        "validation_score": val_score,
        "neckline": round(neckline, 6),
        "pattern_height": float(height),
    }


def detect_chart_patterns(df: pd.DataFrame):
    """
    Mendeteksi pola geometrik grafik (Triangles, Channel, Double Bottom/Top)
    menggunakan:
      - RANSAC/Huber Robust Trendlines pada jendela struktural aktif (40-80 bar).
      - Normalisasi kemiringan skala-invarian berbasis ATR: Slope_ATR = m / ATR_14.
      - Validasi 4 syarat ketat Double Top/Bottom + pemilihan kandidat tanpa bias bearish.
      - Deteksi Swing Failure Pattern (SFP) & pola candlestick tersaring lokasi (<= 0.5 ATR dari S/R/BB).
    """
    if len(df) < 15:
        return {
            "pattern": "Analyzing",
            "type": "Neutral",
            "confidence": 50,
            "pattern_status": "DEVELOPING",
            "neckline": None,
            "trendlines": {},
            "candlestick_patterns": [],
            "pattern_height": 0.0,
            "sfp_detected": "NONE",
            "sfp_info": {},
            "wick_outliers_ignored": 0,
            "liquidity_pool_targets": [],
        }

    atr_s = calculate_atr(df, 14)
    avg_price = float(df["Close"].mean())
    atr_val = max(float(atr_s.iloc[-1]) if len(atr_s) > 0 else 0.0, avg_price * 0.001)

    high_peaks, low_peaks = detect_pivots(df, distance=max(3, min(8, len(df) // 20)))
    trendlines = calculate_trendlines(df, high_peaks, low_peaks)
    sfp_info = detect_sfp_stop_hunt(df)

    # Normalisasi kemiringan berbasis ATR (skala-invarian di 1m, 15m, 4h, 1d!)
    upper_slope = float(trendlines["upper_slope"])
    lower_slope = float(trendlines["lower_slope"])
    slope_upper_atr = upper_slope / atr_val
    slope_lower_atr = lower_slope / atr_val

    default_height = float(df["High"].tail(35).max() - df["Low"].tail(35).min())
    candidates: list[dict] = []

    # 1. Kandidat Triangle / Channel berbasis Slope_ATR
    flat_thr = 0.015
    trend_thr = 0.025
    parallel_thr = 0.020

    if slope_upper_atr < -trend_thr and slope_lower_atr > trend_thr:
        candidates.append({
            "pattern": "Symmetrical Triangle",
            "type": "Consolidation / Breakout",
            "confidence": 76,
            "status": "FORMING",
            "pivot_index": len(df) - 1,
            "validation_score": 66,
            "neckline": None,
            "pattern_height": default_height,
        })
    elif abs(slope_upper_atr) <= flat_thr and slope_lower_atr > trend_thr:
        candidates.append({
            "pattern": "Ascending Triangle",
            "type": "Bullish",
            "confidence": 80,
            "status": "FORMING",
            "pivot_index": len(df) - 1,
            "validation_score": 72,
            "neckline": round(float(trendlines["upper_line"][-1]["price"]), 6),
            "pattern_height": default_height,
        })
    elif slope_upper_atr < -trend_thr and abs(slope_lower_atr) <= flat_thr:
        candidates.append({
            "pattern": "Descending Triangle",
            "type": "Bearish",
            "confidence": 78,
            "status": "FORMING",
            "pivot_index": len(df) - 1,
            "validation_score": 72,
            "neckline": round(float(trendlines["lower_line"][-1]["price"]), 6),
            "pattern_height": default_height,
        })
    elif abs(slope_upper_atr - slope_lower_atr) <= parallel_thr:
        if slope_upper_atr > trend_thr:
            candidates.append({
                "pattern": "Bull Flag / Upward Channel",
                "type": "Bullish",
                "confidence": 72,
                "status": "ACTIVE",
                "pivot_index": len(df) - 1,
                "validation_score": 64,
                "neckline": None,
                "pattern_height": default_height,
            })
        elif slope_upper_atr < -trend_thr:
            candidates.append({
                "pattern": "Bear Flag / Downward Channel",
                "type": "Bearish",
                "confidence": 72,
                "status": "ACTIVE",
                "pivot_index": len(df) - 1,
                "validation_score": 64,
                "neckline": None,
                "pattern_height": default_height,
            })
        else:
            candidates.append({
                "pattern": "Horizontal Channel / Accumulation",
                "type": "Neutral",
                "confidence": 60,
                "status": "RANGING",
                "pivot_index": len(df) - 1,
                "validation_score": 50,
                "neckline": None,
                "pattern_height": default_height,
            })

    # 2. Kandidat Double Bottom & Double Top (Anti-Timpa: kedua kandidat masuk daftar & diadu objektif!)
    db_cand = _validate_double_bottom(df, low_peaks, atr_val)
    if db_cand is not None:
        candidates.append(db_cand)

    dt_cand = _validate_double_top(df, high_peaks, atr_val)
    if dt_cand is not None:
        candidates.append(dt_cand)

    # Pilih kandidat terbaik berdasarkan (tier konfirmasi, skor validasi, pivot terbaru)
    if candidates:
        # Jika keduanya Double Bottom & Double Top ada dan skor sama, pivot_index terbaru menang!
        candidates.sort(
            key=lambda c: (
                1 if c["status"] == "CONFIRMED" else 0,
                c["validation_score"],
                c["pivot_index"],
            ),
            reverse=True,
        )
        chosen = candidates[0]
    else:
        chosen = {
            "pattern": "Channel / Range",
            "type": "Neutral",
            "confidence": 55,
            "status": "RANGING",
            "pivot_index": len(df) - 1,
            "validation_score": 45,
            "neckline": None,
            "pattern_height": default_height,
        }

    pattern = chosen["pattern"]
    signal_type = chosen["type"]
    confidence = chosen["confidence"]
    pattern_status = chosen["status"]
    neckline = chosen["neckline"]
    pattern_height = float(chosen["pattern_height"] or default_height)

    # 3. Pola Candlestick tersaring lokasi + SFP Stop-Hunt
    candle_patterns = detect_candlestick_patterns(df, trendlines=trendlines, atr_val=atr_val)
    sfp_state = sfp_info.get("sfp_detected", "NONE")
    if sfp_state == "BULLISH_SFP":
        candle_patterns.insert(0, {
            "name": "Bullish SFP (Stop-Hunt)",
            "bias": "Bullish",
            "at_key_level": True,
            "location_reason": f"Sweep di bawah swing {sfp_info.get('swept_level')}",
            "desc": f"Sapuan likuiditas Stop-Loss di bawah {sfp_info.get('swept_level')} diikuti penutupan kembali di atas support (Vol {sfp_info.get('volume_ratio', 1.0)}x).",
        })
        if signal_type == "Neutral":
            signal_type = "Strong Bullish"
            confidence = max(confidence, 82)
    elif sfp_state == "BEARISH_SFP":
        candle_patterns.insert(0, {
            "name": "Bearish SFP (Upthrust Sweep)",
            "bias": "Bearish",
            "at_key_level": True,
            "location_reason": f"Sweep di atas swing {sfp_info.get('swept_level')}",
            "desc": f"Sapuan likuiditas di atas {sfp_info.get('swept_level')} diikuti penolakan keras ke bawah resistance (Vol {sfp_info.get('volume_ratio', 1.0)}x).",
        })
        if signal_type == "Neutral":
            signal_type = "Strong Bearish"
            confidence = max(confidence, 82)

    return {
        "pattern": pattern,
        "type": signal_type,
        "confidence": int(confidence),
        "pattern_status": pattern_status,
        "neckline": neckline,
        "slope_atr_upper": round(float(slope_upper_atr), 4),
        "slope_atr_lower": round(float(slope_lower_atr), 4),
        "trendlines": trendlines,
        "candlestick_patterns": candle_patterns,
        "pattern_height": round(pattern_height, 6),
        "sfp_detected": sfp_state,
        "sfp_info": sfp_info,
        "wick_outliers_ignored": trendlines.get("wick_outliers_ignored", 0),
        "liquidity_pool_targets": trendlines.get("liquidity_pool_targets", []),
    }


def detect_candlestick_patterns(
    df: pd.DataFrame,
    trendlines: dict = None,
    atr_val: float = None,
) -> list[dict]:
    """
    Deteksi pola candlestick dengan Filter Lokasi (Fase 3.1):
    Hanya mengembalikan pola Hammer / Shooting Star / Engulfing apabila terbentuk
    dalam radius <= 0.5 * ATR dari zona S/R (Swing High/Low 20 bar), Trendline,
    atau pita luar Bollinger Bands (20, 2).
    """
    patterns = []
    if len(df) < 5:
        return patterns

    latest = df.iloc[-1]
    prev = df.iloc[-2]
    latest_close = float(latest["Close"])
    latest_high = float(latest["High"])
    latest_low = float(latest["Low"])
    latest_open = float(latest["Open"])

    if atr_val is None or atr_val <= 0:
        atr_s = calculate_atr(df, 14)
        atr_val = max(float(atr_s.iloc[-1]) if len(atr_s) > 0 else 0.0, latest_close * 0.002)

    radius = 0.5 * atr_val

    # Kumpulkan level referensi lokasi kunci (S/R, Bollinger outer bands, Trendlines)
    bb_upper_s, _, bb_lower_s = calculate_bollinger_bands(df["Close"], 20, 2.0)
    bb_up = float(bb_upper_s.iloc[-1]) if not pd.isna(bb_upper_s.iloc[-1]) else None
    bb_lo = float(bb_lower_s.iloc[-1]) if not pd.isna(bb_lower_s.iloc[-1]) else None

    look = df.iloc[max(0, len(df) - 21):-1]
    swing_high_20 = float(look["High"].max()) if len(look) > 0 else latest_high
    swing_low_20 = float(look["Low"].min()) if len(look) > 0 else latest_low

    tl_upper = None
    tl_lower = None
    if trendlines and trendlines.get("upper_line") and trendlines.get("lower_line"):
        tl_upper = float(trendlines["upper_line"][-1]["price"])
        tl_lower = float(trendlines["lower_line"][-1]["price"])

    def _near_support() -> str | None:
        if abs(latest_low - swing_low_20) <= radius or abs(latest_close - swing_low_20) <= radius:
            return "Dekat Swing Support"
        if bb_lo is not None and (latest_low <= bb_lo + radius):
            return "Di Pita Bawah Bollinger"
        if tl_lower is not None and abs(latest_low - tl_lower) <= radius:
            return "Menyentuh Trendline Support"
        return None

    def _near_resistance() -> str | None:
        if abs(latest_high - swing_high_20) <= radius or abs(latest_close - swing_high_20) <= radius:
            return "Dekat Swing Resistance"
        if bb_up is not None and (latest_high >= bb_up - radius):
            return "Di Pita Atas Bollinger"
        if tl_upper is not None and abs(latest_high - tl_upper) <= radius:
            return "Menyentuh Trendline Resistance"
        return None

    body = abs(latest_close - latest_open)
    candle_range = latest_high - latest_low
    upper_wick = latest_high - max(latest_close, latest_open)
    lower_wick = min(latest_close, latest_open) - latest_low

    # 1. Hammer — wajib di area Support / BB Bawah / Trendline Bawah
    if candle_range > 0 and lower_wick >= 2 * max(body, candle_range * 0.05) and upper_wick <= 0.25 * candle_range:
        loc = _near_support()
        if loc:
            patterns.append({
                "name": "Hammer",
                "bias": "Bullish",
                "at_key_level": True,
                "location_reason": loc,
                "desc": f"Penolakan harga rendah yang kuat ({loc}), mengindikasikan potensi reversal naik.",
            })

    # 2. Shooting Star — wajib di area Resistance / BB Atas / Trendline Atas
    if candle_range > 0 and upper_wick >= 2 * max(body, candle_range * 0.05) and lower_wick <= 0.25 * candle_range:
        loc = _near_resistance()
        if loc:
            patterns.append({
                "name": "Shooting Star",
                "bias": "Bearish",
                "at_key_level": True,
                "location_reason": loc,
                "desc": f"Penolakan harga tinggi ({loc}), sinyal potensi koreksi ke bawah.",
            })

    # 3. Bullish Engulfing — wajib di area Support / BB Bawah / Trendline Bawah
    if float(prev["Close"]) < float(prev["Open"]) and latest_close > latest_open:
        if latest_open <= float(prev["Close"]) and latest_close >= float(prev["Open"]):
            loc = _near_support()
            if loc:
                patterns.append({
                    "name": "Bullish Engulfing",
                    "bias": "Bullish",
                    "at_key_level": True,
                    "location_reason": loc,
                    "desc": f"Candle hijau menelan candle merah sebelumnya tepat di {loc}.",
                })

    # 4. Bearish Engulfing — wajib di area Resistance / BB Atas / Trendline Atas
    if float(prev["Close"]) > float(prev["Open"]) and latest_close < latest_open:
        if latest_open >= float(prev["Close"]) and latest_close <= float(prev["Open"]):
            loc = _near_resistance()
            if loc:
                patterns.append({
                    "name": "Bearish Engulfing",
                    "bias": "Bearish",
                    "at_key_level": True,
                    "location_reason": loc,
                    "desc": f"Candle merah menelan candle hijau sebelumnya tepat di {loc}.",
                })

    # 5. Doji (netral)
    if candle_range > 0 and (body / candle_range) < 0.1:
        loc = _near_support() or _near_resistance()
        if loc:
            patterns.append({
                "name": "Doji",
                "bias": "Neutral",
                "at_key_level": True,
                "location_reason": loc,
                "desc": f"Keseimbangan buyer & seller di {loc}, tanda potensi transisi.",
            })

    return patterns
