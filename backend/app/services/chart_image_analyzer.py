"""
TradingView Chart Image Analyzer & Ephemeral Similarity Search Engine
=====================================================================
Menganalisis tangkapan layar (screenshot) grafik analisa dari TradingView
secara 100% in-memory (RAM only — TIDAK PERNAH menulis atau menyimpan gambar
ke disk/database) untuk:
  1. Mengekstrak kurva pergerakan harga (candlestick / line chart) menjadi
     vektor normalisasi 60-titik (`probe_values`) + koordinat overlay.
  2. Mendeteksi elemen analisa teknikal yang ada di gambar:
     - Pola geometri (Double Bottom, Double Top, Triangle, H&S, Breakout, dsb.)
     - Struktur tren (Uptrend HH/HL, Downtrend LH/LL, Squeeze/Kompresi, Reversal)
     - Tekanan lilin terakhir (rasio pixel bullish vs bearish di 25% sisi kanan)
     - Anotasi garis trader (Trendline naik/turun, garis Support/Resistance horizontal,
       serta TradingView Long/Short Risk-Reward Position Tool)
  3. Memindai pasar MEXC real-time (Spot / Future) untuk menemukan koin dengan
     **grafik serupa** (Multi-Component Shape Matching) sekaligus **analisa yang mirip**
     (kecocokan bias arah, pola struktur, rezim pasar, dan posisi S/R).
  4. Opsional: Jika pengguna mengonfigurasi API Key AI multimodal (Gemini/OpenAI),
     narasi analisa gambar diperkaya oleh AI Vision (tetap 100% ephemeral di RAM).
"""

from __future__ import annotations

import base64
import json
from typing import Any, Optional

import cv2
import httpx
import numpy as np
from scipy.signal import find_peaks

from app.services.similarity_engine import classify_pattern_shape
from app.services.ai_summarizer import resolve_api_credentials


def _detect_background_color(img_bgr: np.ndarray) -> tuple[np.ndarray, bool]:
    """
    Menentukan warna latar belakang dominan (BGR) dan apakah tema gelap (dark mode).
    Menggunakan median piksel pada area tengah gambar (sebagian besar area chart adalah background).
    """
    h, w = img_bgr.shape[:2]
    sample = img_bgr[int(h * 0.1): int(h * 0.9), int(w * 0.08): int(w * 0.88)]
    if sample.size == 0:
        sample = img_bgr
    bg_bgr = np.median(sample.reshape(-1, 3), axis=0).astype(np.float32)
    luminance = float(0.114 * bg_bgr[0] + 0.587 * bg_bgr[1] + 0.299 * bg_bgr[2])
    is_dark = luminance < 128.0
    return bg_bgr, is_dark


def _build_candle_masks(roi_bgr: np.ndarray, is_dark: bool) -> tuple[np.ndarray, np.ndarray]:
    """
    Mendeteksi piksel candlestick bullish (hijau/teal TradingView) dan bearish (merah/coral TradingView)
    dalam ruang warna HSV.
    """
    hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
    h_ch, s_ch, v_ch = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

    min_sat = 38 if is_dark else 45
    min_val = 45 if is_dark else 40

    # Bullish: Teal (#26a69a -> H~87), Green (#089981 -> H~84, #00c853 -> H~72, lime -> H~45)
    bull_mask = (
        (h_ch >= 42) & (h_ch <= 102) &
        (s_ch >= min_sat) & (v_ch >= min_val)
    ).astype(np.uint8) * 255

    # Bearish: Red/Coral (#ef5350 -> H~1, #f23645 -> H~177, pink-red -> H~165..179)
    bear_mask = (
        ((h_ch <= 14) | (h_ch >= 164)) &
        (s_ch >= min_sat) & (v_ch >= min_val)
    ).astype(np.uint8) * 255

    return bull_mask, bear_mask


def _detect_and_filter_position_tools(
    bull_mask: np.ndarray,
    bear_mask: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, str]:
    """
    Mendeteksi TradingView Long/Short Position Tool (kotak besar hijau & merah semi-transparan)
    agar:
      1. Bias trade plan user (LONG / SHORT) langsung dikenali.
      2. Kotak besar tersebut tidak merusak ekstraksi garis harga candlestick.
    """
    h, w = bull_mask.shape[:2]
    min_box_w = max(18, int(w * 0.08))
    min_box_h = max(12, int(h * 0.05))

    bull_boxes = []
    bear_boxes = []
    bull_clean = bull_mask.copy()
    bear_clean = bear_mask.copy()

    for mask_src, mask_dst, box_list in (
        (bull_mask, bull_clean, bull_boxes),
        (bear_mask, bear_clean, bear_boxes),
    ):
        num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask_src, connectivity=8)
        for lbl in range(1, num_labels):
            bx = int(stats[lbl, cv2.CC_STAT_LEFT])
            by = int(stats[lbl, cv2.CC_STAT_TOP])
            bw = int(stats[lbl, cv2.CC_STAT_WIDTH])
            bh = int(stats[lbl, cv2.CC_STAT_HEIGHT])
            area = int(stats[lbl, cv2.CC_STAT_AREA])
            fill_ratio = area / float(max(1, bw * bh))

            # Kotak besar padat (Long/Short risk-reward box TradingView)
            if bw >= min_box_w and bh >= min_box_h and fill_ratio >= 0.58:
                box_list.append((bx, by, bw, bh, by + bh * 0.5))
                mask_dst[labels == lbl] = 0

    position_tool = "NONE"
    # Cocokkan kotak hijau & kotak merah yang sejajar secara horizontal
    for gx, gy, gw, gh, gcy in bull_boxes:
        for rx, ry, rw, rh, rcy in bear_boxes:
            x_overlap = min(gx + gw, rx + rw) - max(gx, rx)
            if x_overlap > min(gw, rw) * 0.45:
                if gcy < rcy:
                    position_tool = "LONG_SETUP_TOOL"
                else:
                    position_tool = "SHORT_SETUP_TOOL"
                break
        if position_tool != "NONE":
            break

    return bull_clean, bear_clean, position_tool


def _remove_bottom_volume_bars(candle_mask: np.ndarray) -> np.ndarray:
    """
    Membuang histogram volume yang menempel di sisi paling bawah panel utama TradingView
    supaya ekstraksi kurva harga tidak tertarik turun ke dasar chart.
    """
    h, w = candle_mask.shape[:2]
    cleaned = candle_mask.copy()
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(candle_mask, connectivity=8)

    removed_pixels = 0
    total_pixels = int(np.count_nonzero(candle_mask))

    for lbl in range(1, num_labels):
        by = int(stats[lbl, cv2.CC_STAT_TOP])
        bh = int(stats[lbl, cv2.CC_STAT_HEIGHT])
        bw = int(stats[lbl, cv2.CC_STAT_WIDTH])
        bottom_y = by + bh

        # Komponen yang menyentuh batas bawah (3% terakhir) dan tingginya terbatas (< 28% tinggi chart)
        if bottom_y >= h - max(4, int(h * 0.03)) and bh < int(h * 0.28) and bw < int(w * 0.45):
            area = int(stats[lbl, cv2.CC_STAT_AREA])
            if total_pixels - (removed_pixels + area) > max(40, int(total_pixels * 0.30)):
                cleaned[labels == lbl] = 0
                removed_pixels += area

    return cleaned


def _auto_detect_chart_roi(img_bgr: np.ndarray, bg_bgr: np.ndarray, is_dark: bool) -> tuple[int, int, int, int]:
    """
    Mendeteksi secara otomatis kotak panel grafik candlestick utama (x1, y1, x2, y2)
    dari screenshot TradingView dengan memangkas toolbar atas, sidebar kiri,
    sumbu harga kanan, sumbu waktu bawah, serta sub-panel indikator bawah (RSI/MACD).
    """
    h, w = img_bgr.shape[:2]

    # Pemangkasan awal konservatif untuk UI chrome TradingView bila screenshot full window
    x1 = int(w * 0.035) if w >= 600 else 0
    x2 = int(w * 0.90) if w >= 500 else w
    y1 = int(h * 0.065) if h >= 380 else 0
    y2 = int(h * 0.92) if h >= 350 else h

    # Cek apakah ada garis pemisah sub-panel horizontal di separuh bawah (RSI/MACD/Stoch)
    # Pada TradingView, garis pemisah pane melintang lurus penuh dari kiri ke kanan
    sub = img_bgr[y1:y2, x1:x2]
    sh, sw = sub.shape[:2]
    if sh > 160 and sw > 160:
        gray = cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY)
        row_std = np.std(gray, axis=1)
        row_mean = np.mean(gray, axis=1)
        bg_gray = float(0.114 * bg_bgr[0] + 0.587 * bg_bgr[1] + 0.299 * bg_bgr[2])

        # Cari garis pembatas horizontal datar antara 45% - 85% tinggi panel
        search_start = int(sh * 0.48)
        search_end = int(sh * 0.86)
        divider_y = None
        for ry in range(search_start, search_end):
            # Garis pemisah TradingView memiliki std sangat kecil (seragam) namun berbeda kontras dari background
            if row_std[ry] < 6.5 and abs(float(row_mean[ry]) - bg_gray) > 8.0:
                # Pastikan bukan garis di dalam area kosong tanpa candle di atasnya
                divider_y = ry
                break

        if divider_y is not None and divider_y > int(sh * 0.48):
            # Pastikan di atas garis pembatas memang ada piksel candlestick yang cukup
            upper_sub = sub[:divider_y, :]
            b_m, r_m = _build_candle_masks(upper_sub, is_dark)
            if int(np.count_nonzero(b_m | r_m)) > 120:
                y2 = y1 + divider_y - 2

    # Cek garis vertikal sumbu harga di sisi kanan (biasanya di 82% - 96% lebar gambar)
    sub2 = img_bgr[y1:y2, x1:w]
    sh2, sw2 = sub2.shape[:2]
    if sw2 > 220 and sh2 > 100:
        gray2 = cv2.cvtColor(sub2, cv2.COLOR_BGR2GRAY)
        col_std = np.std(gray2, axis=0)
        col_mean = np.mean(gray2, axis=0)
        bg_gray = float(0.114 * bg_bgr[0] + 0.587 * bg_bgr[1] + 0.299 * bg_bgr[2])
        for cx in range(int(sw2 * 0.80), int(sw2 * 0.96)):
            if col_std[cx] < 7.0 and abs(float(col_mean[cx]) - bg_gray) > 8.0:
                x2 = min(x2, x1 + cx - 2)
                break

    # Pastikan ukuran ROI valid
    if x2 - x1 < 40:
        x1, x2 = 0, w
    if y2 - y1 < 40:
        y1, y2 = 0, h

    return x1, y1, x2, y2


def _extract_annotations(
    roi_bgr: np.ndarray,
    bg_bgr: np.ndarray,
    candle_mask: np.ndarray,
    is_dark: bool,
) -> dict[str, Any]:
    """
    Mendeteksi garis anotasi analisa milik user pada TradingView (trendline miring,
    garis horizontal Support/Resistance, channel) yang bukan bagian dari candlestick.
    """
    h, w = roi_bgr.shape[:2]
    hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
    h_ch, s_ch, v_ch = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

    # Piksel warna khas garis analisa TradingView: biru, cyan, kuning, oranye, ungu, atau putih terang
    colored_draw = (
        ((h_ch >= 15) & (h_ch <= 41) & (s_ch >= 60) & (v_ch >= 80)) |    # kuning/oranye
        ((h_ch >= 103) & (h_ch <= 163) & (s_ch >= 55) & (v_ch >= 65))    # biru/ungu/magenta
    )

    # Garis terang kontras tinggi (misal trendline putih/abu terang pada dark theme)
    diff_bg = np.linalg.norm(roi_bgr.astype(np.float32) - bg_bgr.reshape(1, 1, 3), axis=2)
    bright_line = (diff_bg > (115.0 if is_dark else 105.0)) & (s_ch < 35)

    ann_mask = ((colored_draw | bright_line).astype(np.uint8) * 255)
    # Kurangi area candlestick yang sedikit didilatasi agar tidak salah baca sumbu lilin sebagai trendline
    kernel = np.ones((3, 3), np.uint8)
    candle_dil = cv2.dilate(candle_mask, kernel, iterations=1)
    ann_mask[candle_dil > 0] = 0

    min_line_len = max(25, int(w * 0.12))
    lines = cv2.HoughLinesP(
        ann_mask,
        rho=1,
        theta=np.pi / 180.0,
        threshold=30,
        minLineLength=min_line_len,
        maxLineGap=max(8, int(w * 0.025)),
    )

    horiz_levels: list[float] = []
    asc_lines = 0
    desc_lines = 0

    if lines is not None:
        for line in lines[:, 0]:
            lx1, ly1, lx2, ly2 = int(line[0]), int(line[1]), int(line[2]), int(line[3])
            dx = lx2 - lx1
            dy = ly2 - ly1
            if dx == 0:
                continue
            # Pastikan mengalir dari kiri ke kanan
            if dx < 0:
                dx = -dx
                dy = -dy
            angle_deg = float(np.degrees(np.arctan2(-dy, dx)))  # positif = naik ke kanan
            length = float(np.hypot(dx, dy))

            if abs(angle_deg) <= 4.5 and length >= w * 0.16:
                norm_y = 1.0 - ((ly1 + ly2) / 2.0) / float(max(1, h))
                # Hindari duplikat garis yang sangat berdekatan
                if not any(abs(norm_y - prev) < 0.04 for prev in horiz_levels):
                    horiz_levels.append(round(norm_y, 3))
            elif 6.0 <= angle_deg <= 65.0 and length >= w * 0.12:
                asc_lines += 1
            elif -65.0 <= angle_deg <= -6.0 and length >= w * 0.12:
                desc_lines += 1

    horiz_levels.sort()
    return {
        "horizontal_sr_count": len(horiz_levels),
        "horizontal_sr_levels": horiz_levels[:6],
        "ascending_trendlines": min(asc_lines, 10),
        "descending_trendlines": min(desc_lines, 10),
    }


def _extract_curve_from_mask(
    mask: np.ndarray,
    target_len: int = 60,
) -> tuple[Optional[np.ndarray], Optional[np.ndarray], tuple[int, int]]:
    """
    Mengekstrak lintasan harga 1D yang bersih dari mask biner (candlestick atau foreground).
    Mengembalikan:
      - probe_norm [0..1] panjang target_len (0=bawah/murah, 1=atas/mahal)
      - y_rel_positions [0..1] panjang target_len (koordinat Y relatif ROI untuk overlay visual)
      - (active_x1, active_x2) rentang X aktif tempat grafik berada
    """
    h, w = mask.shape[:2]
    col_counts = np.count_nonzero(mask, axis=0)
    active_cols = np.where(col_counts >= 2)[0]
    if len(active_cols) < 12:
        return None, None, (0, w - 1)

    # Cari rentang X utama (mengabaikan noise 1-2 piksel di pinggir)
    x_start = int(np.percentile(active_cols, 1))
    x_end = int(np.percentile(active_cols, 99))
    if x_end - x_start < 15:
        x_start, x_end = int(active_cols[0]), int(active_cols[-1])

    span_w = max(1, x_end - x_start + 1)
    bin_edges = np.linspace(x_start, x_end + 1, target_len + 1).astype(int)

    ys_raw = np.full(target_len, np.nan, dtype=float)
    for b_idx in range(target_len):
        c1 = max(0, bin_edges[b_idx])
        c2 = min(w, max(c1 + 1, bin_edges[b_idx + 1]))
        patch = mask[:, c1:c2]
        py, _ = np.where(patch > 0)
        if len(py) >= 2:
            # Gunakan trimmed median (persentil 20..80) untuk mengabaikan sumbu wick panjang atau noise atas/bawah
            lo_q = np.percentile(py, 20)
            hi_q = np.percentile(py, 80)
            core = py[(py >= lo_q) & (py <= hi_q)]
            ys_raw[b_idx] = float(np.median(core)) if len(core) > 0 else float(np.median(py))

    valid_idx = np.where(~np.isnan(ys_raw))[0]
    if len(valid_idx) < 8:
        return None, None, (x_start, x_end)

    # Interpolasi linear untuk celah kosong
    all_idx = np.arange(target_len)
    ys_interp = np.interp(all_idx, valid_idx, ys_raw[valid_idx])

    # Penghalusan ringan 3-titik untuk menghilangkan jitter piksel sambil menjaga puncak & lembah tajam
    kernel = np.array([0.20, 0.60, 0.20], dtype=float)
    ys_smooth = np.convolve(ys_interp, kernel, mode="same")
    ys_smooth[0] = ys_interp[0]
    ys_smooth[-1] = ys_interp[-1]

    y_rel = np.clip(ys_smooth / float(max(1, h)), 0.0, 1.0)
    # Invert Y agar harga tinggi -> nilai 1.0, harga rendah -> nilai 0.0
    price_raw = 1.0 - y_rel
    p_min, p_max = float(price_raw.min()), float(price_raw.max())
    if p_max - p_min < 1e-6:
        probe_norm = np.full(target_len, 0.5, dtype=float)
    else:
        probe_norm = (price_raw - p_min) / (p_max - p_min)

    return probe_norm, y_rel, (x_start, x_end)


def _fallback_foreground_mask(roi_bgr: np.ndarray, bg_bgr: np.ndarray) -> np.ndarray:
    """
    Fallback jika user menggunakan tema candlestick non-standar (misal hitam/putih,
    biru/kuning, atau line chart) sehingga mask hijau/merah kosong.
    """
    h, w = roi_bgr.shape[:2]
    diff = np.linalg.norm(roi_bgr.astype(np.float32) - bg_bgr.reshape(1, 1, 3), axis=2)
    mask = (diff > 34.0).astype(np.uint8) * 255

    # Singkirkan garis grid horizontal/vertikal tipis yang membentang >70% lebar/tinggi
    row_density = np.mean(mask > 0, axis=1)
    mask[row_density > 0.68, :] = 0
    col_density = np.mean(mask > 0, axis=0)
    mask[:, col_density > 0.68] = 0

    return mask


def _analyze_extracted_structure(
    probe: np.ndarray,
    bull_mask: np.ndarray,
    bear_mask: np.ndarray,
    active_x: tuple[int, int],
    annotations: dict[str, Any],
    position_tool: str,
    user_note: str = "",
) -> dict[str, Any]:
    """
    Menyusun profil analisa teknikal lengkap dari gambar TradingView user
    (struktur harga, kompresi volatilitas, momentum lilin terakhir, anotasi, dan bias arah).
    """
    n = len(probe)
    pattern_name = classify_pattern_shape(probe)

    # 1. Regresi tren linier & kemiringan segmen akhir
    x = np.linspace(0.0, 1.0, n)
    slope_all = float(np.polyfit(x, probe, 1)[0])
    recent_len = max(8, n // 4)
    slope_recent = float(np.polyfit(np.linspace(0.0, 1.0, recent_len), probe[-recent_len:], 1)[0])
    net_change = float(probe[-1] - probe[0])

    # 2. Rasio kompresi (deteksi squeeze / segitiga / akumulasi)
    half = n // 2
    range_first = float(probe[:half].max() - probe[:half].min())
    range_second = float(probe[half:].max() - probe[half:].min())
    compression_ratio = round(range_second / max(range_first, 1e-6), 2)

    # 3. Struktur swing (HH/HL vs LH/LL)
    peaks, _ = find_peaks(probe, prominence=0.10, distance=4)
    valleys, _ = find_peaks(1.0 - probe, prominence=0.10, distance=4)

    higher_highs = len(peaks) >= 2 and probe[peaks[-1]] > probe[peaks[-2]] + 0.04
    higher_lows = len(valleys) >= 2 and probe[valleys[-1]] > probe[valleys[-2]] + 0.04
    lower_highs = len(peaks) >= 2 and probe[peaks[-1]] < probe[peaks[-2]] - 0.04
    lower_lows = len(valleys) >= 2 and probe[valleys[-1]] < probe[valleys[-2]] - 0.04

    if compression_ratio < 0.72 and range_first > 0.35:
        market_structure = "COMPRESSION_SQUEEZE"
        structure_label = "Kompresi / Squeeze Menjelang Breakout"
    elif higher_highs and higher_lows:
        market_structure = "UPTREND_HH_HL"
        structure_label = "Uptrend Sehat (Higher High & Higher Low)"
    elif lower_highs and lower_lows:
        market_structure = "DOWNTREND_LH_LL"
        structure_label = "Downtrend Struktural (Lower High & Lower Low)"
    elif "Double Bottom" in pattern_name or "Inverse Head" in pattern_name or (len(valleys) >= 2 and slope_recent > 0.18):
        market_structure = "BASE_REVERSAL_BULL"
        structure_label = "Pembentukan Dasar / Reversal Naik"
    elif "Double Top" in pattern_name or "Head & Shoulders" in pattern_name or (len(peaks) >= 2 and slope_recent < -0.18):
        market_structure = "TOP_REVERSAL_BEAR"
        structure_label = "Distribusi Puncak / Reversal Turun"
    elif abs(slope_all) < 0.22:
        market_structure = "CONSOLIDATION_RANGE"
        structure_label = "Konsolidasi Sideways / Range S&R"
    elif slope_all > 0:
        market_structure = "BULLISH_IMPULSE"
        structure_label = "Momentum Naik (Bullish Impulse)"
    else:
        market_structure = "BEARISH_IMPULSE"
        structure_label = "Momentum Turun (Bearish Impulse)"

    # 4. Keseimbangan piksel lilin bullish vs bearish di 25% sisi kanan grafik
    ax1, ax2 = active_x
    recent_x1 = max(ax1, int(ax1 + (ax2 - ax1) * 0.72))
    bull_recent_px = int(np.count_nonzero(bull_mask[:, recent_x1: ax2 + 1]))
    bear_recent_px = int(np.count_nonzero(bear_mask[:, recent_x1: ax2 + 1]))
    total_recent_px = bull_recent_px + bear_recent_px
    bull_ratio = round(bull_recent_px / float(total_recent_px), 3) if total_recent_px >= 20 else 0.5

    # 5. Skor bias arah gabungan (Grafik + Lilin Akhir + Anotasi + Position Tool + Catatan User)
    bias_score = 0.0
    bias_score += np.clip(slope_recent * 45.0, -30.0, 30.0)
    bias_score += np.clip(slope_all * 20.0, -18.0, 18.0)
    bias_score += (bull_ratio - 0.5) * 28.0

    if higher_lows:
        bias_score += 12.0
    if lower_highs:
        bias_score -= 12.0
    if "Double Bottom" in pattern_name or "Inverse Head" in pattern_name or "Segitiga Naik" in pattern_name or "Tren Naik" in pattern_name:
        bias_score += 18.0
    if "Double Top" in pattern_name or ("Head & Shoulders" in pattern_name and "Inverse" not in pattern_name) or "Segitiga Turun" in pattern_name or "Tren Turun" in pattern_name:
        bias_score -= 18.0

    if position_tool == "LONG_SETUP_TOOL":
        bias_score += 35.0
    elif position_tool == "SHORT_SETUP_TOOL":
        bias_score -= 35.0

    if annotations["ascending_trendlines"] > annotations["descending_trendlines"]:
        bias_score += 8.0
    elif annotations["descending_trendlines"] > annotations["ascending_trendlines"]:
        bias_score -= 8.0

    # Pengaruh opsional dari catatan analisa user (jika diisi)
    note_l = (user_note or "").lower()
    if any(k in note_l for k in ("long", "buy", "bull", "breakout", "support", "demand", "pantul", "double bottom", "rebound")):
        bias_score += 20.0
    if any(k in note_l for k in ("short", "sell", "bear", "breakdown", "resistance", "supply", "reject", "double top")):
        bias_score -= 20.0

    if bias_score >= 12.0:
        inferred_bias = "BULLISH"
    elif bias_score <= -12.0:
        inferred_bias = "BEARISH"
    else:
        inferred_bias = "NEUTRAL"

    bias_confidence = int(np.clip(52 + abs(bias_score) * 0.65, 50, 96))

    # Posisi harga terakhir relatif terhadap rentang grafik (dekat support bawah / tengah / resistance atas)
    end_pos = float(probe[-1])
    if end_pos <= 0.30:
        zone_position = "NEAR_SUPPORT_ZONE"
        zone_label = "Dekat Zona Support / Demand Bawah"
    elif end_pos >= 0.70:
        zone_position = "NEAR_RESISTANCE_BREAKOUT"
        zone_label = "Dekat Zona Resistance / Area Breakout Atas"
    else:
        zone_position = "MID_RANGE_EQUILIBRIUM"
        zone_label = "Area Tengah / Mid-Channel"

    # Ringkasan deskriptif analisa yang berhasil dibaca dari gambar TradingView
    highlights = [
        f"Formasi utama terdeteksi: {pattern_name}",
        f"Struktur pasar: {structure_label}",
        f"Posisi harga akhir: {zone_label}",
    ]
    if position_tool == "LONG_SETUP_TOOL":
        highlights.append("Terdeteksi TradingView Long Position Tool (Target di atas, SL di bawah)")
    elif position_tool == "SHORT_SETUP_TOOL":
        highlights.append("Terdeteksi TradingView Short Position Tool (Target di bawah, SL di atas)")
    if annotations["horizontal_sr_count"] > 0:
        highlights.append(f"Terdeteksi {annotations['horizontal_sr_count']} garis horizontal Support/Resistance")
    if annotations["ascending_trendlines"] > 0 or annotations["descending_trendlines"] > 0:
        highlights.append(
            f"Terdeteksi garis trendline analisa ({annotations['ascending_trendlines']} naik, {annotations['descending_trendlines']} turun)"
        )
    if total_recent_px >= 20:
        highlights.append(f"Dominasi lilin 25% terakhir: {round(bull_ratio * 100)}% Bullish vs {round((1 - bull_ratio) * 100)}% Bearish")

    return {
        "pattern_name": pattern_name,
        "market_structure": market_structure,
        "structure_label": structure_label,
        "inferred_bias": inferred_bias,
        "bias_confidence": bias_confidence,
        "zone_position": zone_position,
        "zone_label": zone_label,
        "trend_slope": round(slope_all, 3),
        "recent_slope": round(slope_recent, 3),
        "net_change_norm": round(net_change, 3),
        "compression_ratio": compression_ratio,
        "recent_bull_candle_pct": round(bull_ratio * 100.0, 1),
        "peaks_count": int(len(peaks)),
        "valleys_count": int(len(valleys)),
        "position_tool": position_tool,
        "annotations": annotations,
        "highlights": highlights,
    }


async def _optional_ai_vision_enrich(
    image_bytes: bytes,
    mime_type: str,
    cv_analysis: dict[str, Any],
    user_note: str = "",
    provider: Optional[str] = None,
    api_key: Optional[str] = None,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """
    Opsional: Jika pengguna memiliki API key Gemini / OpenAI aktif, perkuat pembacaan
    screenshot analisa TradingView dengan Multimodal Vision (tetap 100% in-memory,
    tidak disimpan ke disk).
    """
    if not api_key:
        return None
    prov, key, target_model, target_base = resolve_api_credentials(provider, api_key, model, base_url)
    if not key or prov not in ("gemini", "openai"):
        return None

    b64_img = base64.b64encode(image_bytes).decode("ascii")
    prompt = (
        "Kamu adalah analis teknikal kuantitatif TradingView. Lihat screenshot grafik analisa ini. "
        f"Catatan user (opsional): '{user_note or '-'}'. "
        f"Deteksi CV awal: pola='{cv_analysis['pattern_name']}', bias='{cv_analysis['inferred_bias']}'. "
        "Kembalikan JSON ringkas SAJA tanpa markdown dengan format persis: "
        '{"pattern_name": "...", "bias": "BULLISH|BEARISH|NEUTRAL", '
        '"setup_type": "...", "key_observation": "1-2 kalimat bahasa Indonesia menjelaskan inti analisa pada gambar"}.'
    )

    from app.services.ai_summarizer import _validate_base_url
    ok_url, _ = _validate_base_url(prov, target_base)
    if not ok_url:
        return None

    try:
        async with httpx.AsyncClient(timeout=14.0) as client:
            if prov == "gemini":
                clean_model = (target_model or "gemini-2.5-flash").replace("models/", "").strip()
                url = f"{target_base}/models/{clean_model}:generateContent"
                body = {
                    "contents": [{
                        "parts": [
                            {"text": prompt},
                            {"inline_data": {"mime_type": mime_type or "image/png", "data": b64_img}},
                        ]
                    }],
                    "generationConfig": {"temperature": 0.15, "maxOutputTokens": 260},
                }
                resp = await client.post(
                    url,
                    json=body,
                    headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                )
                if resp.status_code != 200:
                    return None
                raw_text = (
                    resp.json()
                    .get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                )
            else:
                url = f"{target_base.rstrip('/')}/chat/completions"
                body = {
                    "model": target_model or "gpt-4o-mini",
                    "messages": [{
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": f"data:{mime_type or 'image/png'};base64,{b64_img}"}},
                        ],
                    }],
                    "temperature": 0.15,
                    "max_tokens": 260,
                }
                resp = await client.post(
                    url,
                    json=body,
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                )
                if resp.status_code != 200:
                    return None
                raw_text = resp.json().get("choices", [{}])[0].get("message", {}).get("content", "")

            cleaned = raw_text.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict):
                return parsed
    except Exception:
        return None
    return None


def analyze_tradingview_chart_image_in_memory(
    image_bytes: bytes,
    crop_box: Optional[dict[str, float]] = None,
    user_note: str = "",
    target_len: int = 60,
) -> dict[str, Any]:
    """
    Memproses bytes gambar screenshot TradingView secara 100% di RAM (tanpa simpan file).
    Mengembalikan kurva harga normalisasi (`probe_values`), titik overlay gambar asli,
    ROI terdeteksi, serta hasil ekstraksi analisa teknikal.
    """
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    del arr

    if img_bgr is None or img_bgr.size == 0:
        raise ValueError("Format gambar tidak valid atau file rusak. Gunakan PNG, JPG, atau WEBP.")

    orig_h, orig_w = img_bgr.shape[:2]
    if orig_h < 40 or orig_w < 60:
        raise ValueError("Resolusi gambar terlalu kecil untuk dibaca sebagai grafik TradingView.")

    # Resize hanya untuk pemrosesan cepat di RAM (maks lebar 1280px)
    scale = min(1.0, 1280.0 / float(orig_w))
    if scale < 1.0:
        img_proc = cv2.resize(img_bgr, (int(orig_w * scale), int(orig_h * scale)), interpolation=cv2.INTER_AREA)
    else:
        img_proc = img_bgr
    del img_bgr

    ph, pw = img_proc.shape[:2]
    bg_bgr, is_dark = _detect_background_color(img_proc)

    # Tentukan area grafik (Crop manual dari user jika ada, atau auto-detect TradingView pane)
    if crop_box and all(k in crop_box for k in ("x", "y", "w", "h")):
        cx1 = int(np.clip(crop_box["x"], 0.0, 0.95) * pw)
        cy1 = int(np.clip(crop_box["y"], 0.0, 0.95) * ph)
        cx2 = int(np.clip(crop_box["x"] + crop_box["w"], 0.05, 1.0) * pw)
        cy2 = int(np.clip(crop_box["y"] + crop_box["h"], 0.05, 1.0) * ph)
        if (cx2 - cx1) >= 40 and (cy2 - cy1) >= 40:
            x1, y1, x2, y2 = cx1, cy1, cx2, cy2
        else:
            x1, y1, x2, y2 = _auto_detect_chart_roi(img_proc, bg_bgr, is_dark)
    else:
        x1, y1, x2, y2 = _auto_detect_chart_roi(img_proc, bg_bgr, is_dark)

    roi_bgr = img_proc[y1:y2, x1:x2]
    rh, rw = roi_bgr.shape[:2]

    # 1. Mask candlestick hijau/merah & deteksi TradingView Long/Short Position Tool
    bull_raw, bear_raw = _build_candle_masks(roi_bgr, is_dark)
    bull_clean, bear_clean, position_tool = _detect_and_filter_position_tools(bull_raw, bear_raw)
    candle_mask = cv2.bitwise_or(bull_clean, bear_clean)
    candle_mask = _remove_bottom_volume_bars(candle_mask)

    # 2. Ekstrak kurva harga utama
    probe_norm, y_rel, active_x = _extract_curve_from_mask(candle_mask, target_len=target_len)
    extraction_method = "TRADINGVIEW_CANDLESTICK_CV"

    # Fallback jika tema chart kustom / monokrom / line chart
    if probe_norm is None:
        fg_mask = _fallback_foreground_mask(roi_bgr, bg_bgr)
        fg_mask = _remove_bottom_volume_bars(fg_mask)
        probe_norm, y_rel, active_x = _extract_curve_from_mask(fg_mask, target_len=target_len)
        extraction_method = "CONTRAST_FOREGROUND_CV"

    if probe_norm is None or y_rel is None:
        raise ValueError(
            "Sistem tidak menemukan pola grafik/candlestick yang jelas pada gambar ini. "
            "Coba potong (crop) langsung ke area grafik TradingView."
        )

    # 3. Ekstrak anotasi garis analisa (Support/Resistance & Trendline)
    annotations = _extract_annotations(roi_bgr, bg_bgr, candle_mask, is_dark)

    # 4. Bangun profil analisa teknikal lengkap dari gambar
    analysis = _analyze_extracted_structure(
        probe=probe_norm,
        bull_mask=bull_clean,
        bear_mask=bear_clean,
        active_x=active_x,
        annotations=annotations,
        position_tool=position_tool,
        user_note=user_note,
    )

    # 5. Koordinat overlay kurva pada gambar asli (normalisasi 0..1) untuk preview verifikasi user
    ax1, ax2 = active_x
    xs_roi = np.linspace(ax1, ax2, target_len)
    overlay_points = []
    for k in range(target_len):
        ox = float((x1 + xs_roi[k]) / float(pw))
        oy = float((y1 + y_rel[k] * rh) / float(ph))
        overlay_points.append({"x": round(ox, 4), "y": round(oy, 4)})

    detected_roi_norm = {
        "x": round(x1 / float(pw), 4),
        "y": round(y1 / float(ph), 4),
        "w": round((x2 - x1) / float(pw), 4),
        "h": round((y2 - y1) / float(ph), 4),
    }

    # Bersihkan referensi array gambar segera dari RAM
    del img_proc, roi_bgr, bull_raw, bear_raw, bull_clean, bear_clean, candle_mask

    return {
        "probe_values": [round(float(v), 4) for v in probe_norm],
        "overlay_points": overlay_points,
        "detected_roi": detected_roi_norm,
        "theme_detected": "DARK" if is_dark else "LIGHT",
        "extraction_method": extraction_method,
        "extracted_analysis": analysis,
        "image_persisted": False,
    }


def score_analysis_similarity(
    image_analysis: dict[str, Any],
    live_pattern_res: dict[str, Any],
    live_comp_sig: dict[str, Any],
    live_rsi: float,
    live_df_closes: np.ndarray,
) -> tuple[float, list[str]]:
    """
    Menghitung skor kemiripan ANALISA (0..1) antara analisa gambar TradingView user
    dengan kondisi analisa kuantitatif real-time sebuah koin di pasar MEXC.
    Mengembalikan: (analysis_score, list_alasan_kecocokan)
    """
    score = 0.0
    reasons: list[str] = []

    img_bias = image_analysis.get("inferred_bias", "NEUTRAL")
    live_dir = str(live_comp_sig.get("direction", "LONG")).upper()
    live_bias = "BULLISH" if live_dir == "LONG" else "BEARISH"

    # 1. Kecocokan Bias Arah (bobot 35%)
    if img_bias == live_bias:
        score += 0.35
        reasons.append(f"Bias arah selaras ({live_bias})")
    elif img_bias == "NEUTRAL":
        score += 0.22
        reasons.append(f"Setup netral cocok dengan momentum {live_bias}")
    else:
        score += 0.06

    # 2. Kecocokan Keluarga Pola Geometri (bobot 25%)
    img_pat = str(image_analysis.get("pattern_name", "")).lower()
    live_pat = str(live_pattern_res.get("pattern", "")).lower()

    def _pattern_family(p: str) -> str:
        if any(k in p for k in ("segitiga", "triangle", "wedge", "pennant")):
            return "TRIANGLE_SQUEEZE"
        if any(k in p for k in ("double bottom", "triple bottom", "inverse head")):
            return "BULL_REVERSAL"
        if any(k in p for k in ("double top", "triple top", "head & shoulders")):
            return "BEAR_REVERSAL"
        if any(k in p for k in ("breakout", "tren naik", "ascending", "bull")):
            return "BULL_TREND"
        if any(k in p for k in ("breakdown", "tren turun", "descending", "bear")):
            return "BEAR_TREND"
        return "CHANNEL_RANGE"

    if _pattern_family(img_pat) == _pattern_family(live_pat):
        score += 0.25
        reasons.append(f"Struktur pola serupa ({live_pattern_res.get('pattern', 'Channel')})")
    else:
        score += 0.09

    # 3. Kecocokan Rezim Pasar & Kompresi (bobot 20%)
    img_struct = image_analysis.get("market_structure", "")
    live_regime = str(live_comp_sig.get("regime_context", {}).get("market_regime", "TRANSITIONAL")).upper()
    if (img_struct in ("UPTREND_HH_HL", "DOWNTREND_LH_LL", "BULLISH_IMPULSE", "BEARISH_IMPULSE") and "TREND" in live_regime):
        score += 0.20
        reasons.append(f"Rezim tren cocok ({live_regime})")
    elif (img_struct in ("COMPRESSION_SQUEEZE", "CONSOLIDATION_RANGE", "BASE_REVERSAL_BULL", "TOP_REVERSAL_BEAR") and ("RANG" in live_regime or "TRANSIT" in live_regime)):
        score += 0.20
        reasons.append(f"Rezim konsolidasi/transisi cocok ({live_regime})")
    else:
        score += 0.10

    # 4. Kecocokan Zona Harga / Momentum RSI (bobot 20%)
    img_zone = image_analysis.get("zone_position", "MID_RANGE_EQUILIBRIUM")
    if len(live_df_closes) >= 20:
        hi = float(np.max(live_df_closes[-60:]))
        lo = float(np.min(live_df_closes[-60:]))
        pos = (float(live_df_closes[-1]) - lo) / max(hi - lo, 1e-9)
    else:
        pos = 0.5

    if img_zone == "NEAR_SUPPORT_ZONE" and (pos <= 0.38 or live_rsi <= 46):
        score += 0.20
        reasons.append(f"Posisi dekat Support / Oversold (RSI {live_rsi:.0f})")
    elif img_zone == "NEAR_RESISTANCE_BREAKOUT" and (pos >= 0.62 or live_rsi >= 54):
        score += 0.20
        reasons.append(f"Posisi dekat Resistance / Breakout (RSI {live_rsi:.0f})")
    elif img_zone == "MID_RANGE_EQUILIBRIUM" and 0.28 <= pos <= 0.72:
        score += 0.18
        reasons.append(f"Harga di area keseimbangan channel (RSI {live_rsi:.0f})")
    else:
        score += 0.08

    if live_pattern_res.get("sfp_detected") and live_pattern_res.get("sfp_detected") != "NONE":
        reasons.append(f"Sinyal {live_pattern_res['sfp_detected'].replace('_', ' ')}")

    return round(float(np.clip(score, 0.0, 1.0)), 4), reasons[:4]
