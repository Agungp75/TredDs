"""
ATRED v3.0 - Layer 2: MEXC Derivatives & Orderbook Microstructure Engine
Mengolah data mikrostruktur orderbook L2 (20-level depth), Open Interest (holdVol),
Funding Rate, Fair Price vs Last Price Basis Guard, Cumulative Volume Delta (CVD),
dan Liquidity Slippage Guard.
"""
import threading
import time
import numpy as np
import pandas as pd
from app.core.config import settings
from app.core.state_store import record_oi_sample, get_oi_reference
from app.services.market_data import (
    resolve_symbol,
    fetch_live_quote,
    fetch_ohlcv,
    price_decimals,
    _client,
    _MEXC_TIMEOUT_SEC,
    is_endpoint_open,
    record_endpoint_success,
    record_endpoint_failure,
)

_orderflow_lock = threading.RLock()
_depth_cache: dict[str, tuple[dict, float]] = {}
_obi_history_cache: dict[str, list[tuple[float, float]]] = {}
_oi_history_cache: dict[str, list[tuple[float, float, float]]] = {}


def fetch_orderbook_depth(symbol: str, limit: int = 20, market_type: str = "futures") -> dict:
    """
    Mengambil 20-level Orderbook L2 (Bids & Asks):
      - Futures: MEXC Contract API v1 (/depth/{symbol}) -> fallback Spot Mirror
      - Spot   : MEXC Spot API v3 (/depth?symbol={spot}) PRIMER -> fallback Spot Mirror
    Menggunakan per-endpoint circuit breaker (3 kegagalan beruntun -> backoff 10s/20s/45s).
    """
    f_sym = resolve_symbol(symbol, "futures")
    spot_sym = resolve_symbol(symbol, "spot")
    m_type = "spot" if str(market_type or "futures").lower().startswith("spot") else "futures"
    cache_key = f"{f_sym}_{m_type}_{limit}"
    now_ts = time.time()

    with _orderflow_lock:
        if cache_key in _depth_cache:
            cached, ts = _depth_cache[cache_key]
            if now_ts - ts < 3.0:
                return cached

    bids: list[tuple[float, float]] = []
    asks: list[tuple[float, float]] = []
    source = "LIVE_OK"

    # 1. Mode Futures: MEXC Contract API v1 (/depth/{symbol}?limit=20)
    if m_type == "futures" and not is_endpoint_open("mexc_contract_depth"):
        try:
            url = f"{settings.MEXC_CONTRACT_BASE_URL}/depth/{f_sym}?limit={limit}"
            resp = _client.get(url, timeout=_MEXC_TIMEOUT_SEC)
            if resp.status_code == 200:
                payload = resp.json()
                data = payload.get("data", {})
                raw_bids = data.get("bids", [])
                raw_asks = data.get("asks", [])
                if raw_bids and raw_asks:
                    bids = [(float(b[0]), float(b[1])) for b in raw_bids[:limit] if float(b[0]) > 0]
                    asks = [(float(a[0]), float(a[1])) for a in raw_asks[:limit] if float(a[0]) > 0]
                    source = "MEXC_FUTURES_L2"
                    record_endpoint_success("mexc_contract_depth")
            elif resp.status_code >= 500:
                record_endpoint_failure("mexc_contract_depth")
        except Exception:
            record_endpoint_failure("mexc_contract_depth")

    # 2. Mode Spot: MEXC Spot API v3 (/depth?symbol={spot_sym}&limit=20) sebagai PRIMER
    if (not bids or not asks) and m_type == "spot" and not is_endpoint_open("mexc_spot_depth"):
        try:
            url = f"{settings.MEXC_SPOT_BASE_URL}/depth?symbol={spot_sym}&limit={limit}"
            resp = _client.get(url, timeout=_MEXC_TIMEOUT_SEC)
            if resp.status_code == 200:
                data = resp.json()
                raw_bids = data.get("bids", [])
                raw_asks = data.get("asks", [])
                if raw_bids and raw_asks:
                    bids = [(float(b[0]), float(b[1])) for b in raw_bids[:limit] if float(b[0]) > 0]
                    asks = [(float(a[0]), float(a[1])) for a in raw_asks[:limit] if float(a[0]) > 0]
                    source = "MEXC_SPOT_L2"
                    record_endpoint_success("mexc_spot_depth")
            elif resp.status_code >= 500:
                record_endpoint_failure("mexc_spot_depth")
        except Exception:
            record_endpoint_failure("mexc_spot_depth")

    # 3. Secondary Fallback: Live Crypto Spot Mirror API v3 (/depth?symbol=BTCUSDT&limit=20)
    if not bids or not asks:
        try:
            url = f"{settings.LIVE_CRYPTO_MIRROR_URL}/depth?symbol={spot_sym}&limit={limit}"
            resp = _client.get(url, timeout=2.5)
            if resp.status_code == 200:
                data = resp.json()
                raw_bids = data.get("bids", [])
                raw_asks = data.get("asks", [])
                if raw_bids and raw_asks:
                    bids = [(float(b[0]), float(b[1])) for b in raw_bids[:limit] if float(b[0]) > 0]
                    asks = [(float(a[0]), float(a[1])) for a in raw_asks[:limit] if float(a[0]) > 0]
                    source = "MEXC_SPOT_L2" if m_type == "spot" else "SPOT_L2_FALLBACK"
        except Exception:
            pass

    result = {
        "symbol": f_sym,
        "market_type": m_type,
        "bids": bids,
        "asks": asks,
        "levels": min(len(bids), len(asks)),
        "timestamp": now_ts,
        "source": source if (bids and asks) else "UNAVAILABLE",
    }
    if bids and asks:
        with _orderflow_lock:
            if len(_depth_cache) >= 256 and cache_key not in _depth_cache:
                _depth_cache.pop(next(iter(_depth_cache)), None)
            _depth_cache[cache_key] = (result, now_ts)
    return result


def compute_orderbook_metrics(depth_data: dict, fallback_price: float = 0.0) -> dict:
    """
    Menghitung metrik Orderbook L2 tahan spoofing:
    1. Price-Distance-Weighted + EMA-Smoothed 20-Level OBI:
       w_i = exp(-0.10 * i) / (1 + 400 * |p_i - mid| / mid)
       OBI_ema dihaluskan lintas 3-5 snapshot terakhir untuk meredam spoof wall sesaat.
    2. Top-5 Level Notional Depth (USDT), Max Zero-Slippage Position (20% x Depth_5L),
       serta Estimasi Slippage Orderbook (spread/2 + impact).
    3. Wall Detection (Strongest Bid Wall / Ask Wall).
    """
    bids = depth_data.get("bids", [])
    asks = depth_data.get("asks", [])

    if not bids or not asks:
        return {
            "orderbook_available": False,
            "obi_20_level": 0.0,
            "obi_raw": 0.0,
            "obi_status": "ORDERBOOK_UNAVAILABLE",
            "weighted_bid_vol_usdt": 0.0,
            "weighted_ask_vol_usdt": 0.0,
            "top5_bid_depth_usdt": 0.0,
            "top5_ask_depth_usdt": 0.0,
            "top5_depth_usdt": 0.0,
            "max_zero_slippage_position_usdt": 0.0,
            "estimated_slippage_pct": 0.03,
            "strongest_bid_wall": None,
            "strongest_ask_wall": None,
            "levels_analyzed": 0,
        }

    n_levels = min(20, len(bids), len(asks))
    best_bid = float(bids[0][0])
    best_ask = float(asks[0][0])
    mid_price = (best_bid + best_ask) / 2.0 if (best_bid > 0 and best_ask > 0) else max(fallback_price, 1e-9)

    rank_weights = np.array([np.exp(-0.10 * i) for i in range(n_levels)], dtype=float)
    bid_dist = np.array([abs(mid_price - bids[i][0]) / mid_price for i in range(n_levels)], dtype=float)
    ask_dist = np.array([abs(asks[i][0] - mid_price) / mid_price for i in range(n_levels)], dtype=float)

    # Pembobotan kedekatan terhadap mid-price agar spoof wall jauh dari spread tidak mendistorsi OBI
    w_bid = rank_weights / (1.0 + 400.0 * bid_dist)
    w_ask = rank_weights / (1.0 + 400.0 * ask_dist)

    bid_notionals = np.array([bids[i][0] * bids[i][1] for i in range(n_levels)], dtype=float)
    ask_notionals = np.array([asks[i][0] * asks[i][1] for i in range(n_levels)], dtype=float)

    v_bid = float(np.sum(w_bid * bid_notionals))
    v_ask = float(np.sum(w_ask * ask_notionals))
    denom = v_bid + v_ask
    obi_raw = float(np.clip((v_bid - v_ask) / denom if denom > 0 else 0.0, -1.0, 1.0))

    # EMA smoothing lintas 3-5 snapshot terakhir (anti-spoofing flash)
    sym_key = f"{depth_data.get('symbol', 'SYM')}_{depth_data.get('market_type', 'futures')}"
    now_ts = float(depth_data.get("timestamp") or time.time())
    with _orderflow_lock:
        hist = _obi_history_cache.setdefault(sym_key, [])
        hist = [(t, v) for (t, v) in hist if (now_ts - t) <= 60.0]
        hist.append((now_ts, obi_raw))
        if len(hist) > 5:
            hist = hist[-5:]
        _obi_history_cache[sym_key] = hist
        if len(_obi_history_cache) > 256:
            _obi_history_cache.pop(next(iter(_obi_history_cache)), None)

    ema_val = hist[0][1]
    alpha = 0.42
    for _, v in hist[1:]:
        ema_val = alpha * v + (1.0 - alpha) * ema_val
    obi = float(np.clip(ema_val, -1.0, 1.0))

    if obi > 0.25:
        obi_status = "HEAVY_BID_WALL_SUPPORT"
    elif obi < -0.25:
        obi_status = "HEAVY_ASK_WALL_RESISTANCE"
    else:
        obi_status = "BALANCED_BOOK"

    # Top-5 Level Notional Depth (USDT)
    n5 = min(5, n_levels)
    top5_bid_usdt = float(np.sum(bid_notionals[:n5]))
    top5_ask_usdt = float(np.sum(ask_notionals[:n5]))
    top5_avg_usdt = (top5_bid_usdt + top5_ask_usdt) / 2.0
    max_pos_usdt = top5_avg_usdt * 0.20

    # Estimasi slippage realistis (half-spread + depth impact untuk order $10k)
    spread_pct = max(0.0, (best_ask - best_bid) / mid_price * 100.0) if (best_ask >= best_bid and mid_price > 0) else 0.01
    depth_impact_pct = min(0.15, (10000.0 / max(top5_avg_usdt, 1000.0)) * 0.02)
    est_slippage_pct = round(max(0.005, spread_pct * 0.5 + depth_impact_pct), 4)

    max_bid_idx = int(np.argmax(bid_notionals))
    max_ask_idx = int(np.argmax(ask_notionals))
    dec = price_decimals(bids[0][0])

    return {
        "orderbook_available": True,
        "obi_20_level": round(obi, 4),
        "obi_raw": round(obi_raw, 4),
        "obi_snapshots_smoothed": len(hist),
        "obi_status": obi_status,
        "weighted_bid_vol_usdt": round(v_bid, 2),
        "weighted_ask_vol_usdt": round(v_ask, 2),
        "top5_bid_depth_usdt": round(top5_bid_usdt, 2),
        "top5_ask_depth_usdt": round(top5_ask_usdt, 2),
        "top5_depth_usdt": round(top5_avg_usdt, 2),
        "max_zero_slippage_position_usdt": round(max_pos_usdt, 2),
        "estimated_slippage_pct": est_slippage_pct,
        "strongest_bid_wall": {
            "price": round(bids[max_bid_idx][0], dec),
            "notional_usdt": round(float(bid_notionals[max_bid_idx]), 2),
        },
        "strongest_ask_wall": {
            "price": round(asks[max_ask_idx][0], dec),
            "notional_usdt": round(float(ask_notionals[max_ask_idx]), 2),
        },
        "levels_analyzed": n_levels,
    }


def compute_cvd_metrics(df: pd.DataFrame) -> dict:
    """
    Menghitung Cumulative Volume Delta (CVD):
      - PRIMER (True Volume Delta dari taker_buy_volume payload kline v3):
          Delta_t = 2 * V_taker_buy_t - V_total_t
          CVD_t   = sum(Delta_1..t)
        Mendeteksi absorpsi institusional sejati (mis. market buy agresif tertahan limit sell).
      - FALLBACK (hanya bila kolom TakerBuyVol tidak tersedia):
          Delta_t = Volume_t * ((Close_t - Low_t) - (High_t - Close_t)) / (High_t - Low_t + eps)
    """
    if df is None or len(df) < 10:
        return {
            "cvd_trend": "NEUTRAL",
            "cvd_divergence": "NONE",
            "cvd_slope_norm": 0.0,
            "net_delta_last_10": 0.0,
            "cvd_method": "UNAVAILABLE",
        }

    high = df["High"].values.astype(float)
    low = df["Low"].values.astype(float)
    close = df["Close"].values.astype(float)
    vol = df["Volume"].values.astype(float)

    use_true_delta = False
    if "TakerBuyVol" in df.columns:
        tb_raw = pd.to_numeric(df["TakerBuyVol"], errors="coerce").values.astype(float)
        look_check = min(20, len(tb_raw))
        valid_mask = np.isfinite(tb_raw[-look_check:]) & (tb_raw[-look_check:] >= 0.0) & (vol[-look_check:] > 0.0)
        if np.mean(valid_mask) >= 0.80:
            use_true_delta = True
            tb_clean = np.where(np.isfinite(tb_raw) & (tb_raw >= 0.0), np.minimum(tb_raw, vol), vol * 0.5)
            bar_delta = 2.0 * tb_clean - vol
            cvd_method = "TRUE_TAKER_DELTA"

    if not use_true_delta:
        eps = 1e-9
        bar_range = np.maximum(high - low, eps)
        buying_pressure = (close - low) - (high - close)
        bar_delta = vol * (buying_pressure / bar_range)
        cvd_method = "CANDLE_RANGE_APPROX"

    cvd = np.cumsum(bar_delta)

    lookback = min(16, len(df))
    recent_cvd = cvd[-lookback:]
    recent_close = close[-lookback:]

    price_change_pct = ((recent_close[-1] - recent_close[0]) / recent_close[0]) * 100.0 if recent_close[0] > 0 else 0.0
    cvd_change = float(recent_cvd[-1] - recent_cvd[0])
    avg_vol = float(np.mean(vol[-lookback:])) if np.mean(vol[-lookback:]) > 0 else 1.0
    cvd_slope_norm = cvd_change / (avg_vol * lookback)

    if cvd_slope_norm > 0.08:
        cvd_trend = "BULLISH_ACCUMULATION"
    elif cvd_slope_norm < -0.08:
        cvd_trend = "BEARISH_DISTRIBUTION"
    else:
        cvd_trend = "NEUTRAL"

    # Deteksi CVD Absorption Divergence (termasuk True Taker Absorption pada 3 bar terakhir):
    recent3_ret_pct = ((close[-1] - close[-4]) / close[-4] * 100.0) if (len(close) >= 4 and close[-4] > 0) else 0.0
    recent3_delta_norm = float(np.sum(bar_delta[-3:])) / max(avg_vol * 3.0, 1e-9)

    if price_change_pct < -0.35 and cvd_slope_norm > 0.05:
        cvd_divergence = "BULLISH_CVD_ABSORPTION"
        cvd_trend = "BULLISH_ABSORPTION"
    elif price_change_pct > 0.35 and cvd_slope_norm < -0.05:
        cvd_divergence = "BEARISH_CVD_EXHAUSTION"
        cvd_trend = "BEARISH_EXHAUSTION"
    elif use_true_delta and recent3_ret_pct < -0.25 and recent3_delta_norm > 0.22:
        cvd_divergence = "BEARISH_LIMIT_SELL_ABSORPTION"
        cvd_trend = "BEARISH_ABSORPTION"
    elif use_true_delta and recent3_ret_pct > 0.25 and recent3_delta_norm < -0.22:
        cvd_divergence = "BULLISH_LIMIT_BUY_ABSORPTION"
        cvd_trend = "BULLISH_ABSORPTION"
    else:
        cvd_divergence = "NONE"

    return {
        "cvd_trend": cvd_trend,
        "cvd_divergence": cvd_divergence,
        "cvd_slope_norm": round(float(cvd_slope_norm), 4),
        "net_delta_last_10": round(float(np.sum(bar_delta[-min(10, len(bar_delta)):])), 2),
        "cvd_method": cvd_method,
    }


def compute_oi_and_funding_regime(
    symbol: str,
    quote: dict,
    df: pd.DataFrame = None,
    market_type: str = "futures",
) -> dict:
    """
    Menghitung Matriks Open Interest & Funding Rate dengan persistensi SQLite WAL
    ber-timestamp (retensi >= 24 jam) untuk oi_change_4h_pct riil lintas restart.
    """
    f_sym = resolve_symbol(symbol, "futures")
    m_type = "spot" if str(market_type or "futures").lower().startswith("spot") else "futures"
    now_ts = time.time()

    price = float(quote.get("price") or 0.0)
    current_oi = float(quote.get("open_interest") or 0.0)
    funding_rate = float(quote.get("funding_rate") or 0.0)
    funding_rate_pct = round(funding_rate * 100.0, 4)
    deriv_avail = bool(quote.get("derivatives_available", current_oi > 0.0)) and m_type == "futures"

    if not deriv_avail:
        return {
            "derivatives_available": False,
            "open_interest": 0.0,
            "oi_change_4h_pct": 0.0,
            "oi_window_minutes": 0.0,
            "price_change_ref_pct": round(float(quote.get("change_pct") or 0.0), 2),
            "oi_regime": "SPOT_MODE" if m_type == "spot" else "OI_UNAVAILABLE",
            "oi_description": (
                "Mode Spot (tidak menggunakan kontrak derivatif/OI)"
                if m_type == "spot"
                else "Data Open Interest & Funding MEXC Futures tidak tersedia pada fallback Spot"
            ),
            "funding_rate": 0.0,
            "funding_rate_pct": 0.0,
            "funding_regime": "UNAVAILABLE",
            "squeeze_status": "UNAVAILABLE",
        }

    # Simpan sampel OI ke SQLite WAL (retensi 24+ jam) dan ambil referensi 4 jam (14400 detik)
    record_oi_sample(f_sym, price, current_oi, ts=now_ts)
    ref = get_oi_reference(f_sym, target_window_sec=4.0 * 3600.0, now_ts=now_ts)

    oldest_price = float(ref["price"]) if ref else price
    oldest_oi = float(ref["oi"]) if ref else current_oi
    oi_window_minutes = float(ref["elapsed_minutes"]) if ref else 0.0

    price_delta_pct = float(quote.get("change_pct") or 0.0)
    oi_delta_pct = 0.0

    if oldest_oi > 0 and abs(current_oi - oldest_oi) / oldest_oi > 0.0005:
        oi_delta_pct = ((current_oi - oldest_oi) / oldest_oi) * 100.0
        price_delta_pct = ((price - oldest_price) / oldest_price) * 100.0 if oldest_price > 0 else price_delta_pct

    # Matriks 4 Kuadran OI vs Harga
    if oi_delta_pct == 0.0:
        oi_regime = "OI_NEUTRAL_BASELINE"
        oi_signal_desc = f"Menunggu akumulasi snapshot Open Interest riil ({oi_window_minutes:.0f}m terekam)"
    elif price_delta_pct >= 0 and oi_delta_pct >= 0:
        oi_regime = "NEW_LONG_BUILDUP"
        oi_signal_desc = "Strong Bullish Trend (Arus Modal Baru Masuk ke Posisi Long)"
    elif price_delta_pct >= 0 and oi_delta_pct < 0:
        oi_regime = "SHORT_COVERING_RALLY"
        oi_signal_desc = "Short Covering Rally (Kenaikan karena Likuidasi/Tutup Short, Rawan Fakeout)"
    elif price_delta_pct < 0 and oi_delta_pct >= 0:
        oi_regime = "NEW_SHORT_BUILDUP"
        oi_signal_desc = "Strong Bearish Trend (Agresi Pembukaan Posisi Short Baru)"
    else:
        oi_regime = "LONG_CAPITULATION"
        oi_signal_desc = "Long Capitulation / Flush (Likuidasi Long Beruntun, Potensi Reversal)"

    # Analisis Funding Rate & Potensi Squeeze
    if funding_rate > 0.0005:  # > +0.05% per 8h
        funding_regime = "OVERCROWDED_LONG_RISK"
        squeeze_risk = "LONG_SQUEEZE_WARNING"
    elif funding_rate < -0.0002:  # < -0.02% per 8h
        if price_delta_pct > 0:
            funding_regime = "SHORT_SQUEEZE_FUEL"
            squeeze_risk = "ACTIVE_SHORT_SQUEEZE"
        else:
            funding_regime = "HEAVY_SHORT_BIAS"
            squeeze_risk = "SHORT_SQUEEZE_POTENTIAL"
    else:
        funding_regime = "NEUTRAL_FUNDING"
        squeeze_risk = "LOW_SQUEEZE_RISK"

    return {
        "derivatives_available": True,
        "open_interest": round(current_oi, 2),
        "oi_change_4h_pct": round(oi_delta_pct, 2),
        "oi_window_minutes": oi_window_minutes,
        "price_change_ref_pct": round(price_delta_pct, 2),
        "oi_regime": oi_regime,
        "oi_description": oi_signal_desc,
        "funding_rate": funding_rate,
        "funding_rate_pct": funding_rate_pct,
        "funding_regime": funding_regime,
        "squeeze_status": squeeze_risk,
    }


def analyze_mexc_derivatives(
    symbol: str,
    df: pd.DataFrame = None,
    timeframe: str = "15m",
    market_type: str = "futures",
) -> dict:
    """
    Fungsi utama Layer 2: Menggabungkan seluruh intelijen Derivatif & Orderflow MEXC.
    """
    f_sym = resolve_symbol(symbol, "futures")
    m_type = "spot" if str(market_type or "futures").lower().startswith("spot") else "futures"
    quote = fetch_live_quote(f_sym, market_type=m_type)
    if df is None or len(df) < 15:
        df = fetch_ohlcv(f_sym, interval=timeframe, limit=120, market_type=m_type)

    depth = fetch_orderbook_depth(f_sym, limit=20, market_type=m_type)
    ob_metrics = compute_orderbook_metrics(depth, fallback_price=float(quote.get("price") or 1.0))
    cvd_metrics = compute_cvd_metrics(df)
    oi_funding = compute_oi_and_funding_regime(f_sym, quote, df, market_type=m_type)

    last_price = float(quote.get("price") or 0.0)
    fair_price = float(quote.get("fair_price") or last_price)
    index_price = float(quote.get("index_price") or last_price)
    fair_last_spread_pct = round((abs(last_price - fair_price) / fair_price) * 100.0, 4) if fair_price > 0 else 0.0
    wick_warning = fair_last_spread_pct > settings.MAX_FAIR_LAST_DEVIATION_PCT

    # Hitung Skor Konfluensi Layer 2 (-100 s/d +100, serta skala 0-100 untuk Opportunity Score)
    directional_score = 0.0
    if oi_funding["oi_regime"] == "NEW_LONG_BUILDUP":
        directional_score += 30.0
    elif oi_funding["oi_regime"] == "NEW_SHORT_BUILDUP":
        directional_score -= 30.0
    elif oi_funding["oi_regime"] == "SHORT_COVERING_RALLY":
        directional_score += 10.0
    elif oi_funding["oi_regime"] == "LONG_CAPITULATION":
        directional_score += 15.0  # Potensi pantulan pasca flush

    # Kontribusi OBI (-35 s/d +35)
    directional_score += ob_metrics["obi_20_level"] * 35.0

    # Kontribusi CVD (-25 s/d +25)
    if "BULLISH" in cvd_metrics["cvd_trend"]:
        directional_score += 25.0
    elif "BEARISH" in cvd_metrics["cvd_trend"]:
        directional_score -= 25.0

    # Kontribusi Funding Squeeze (-15 s/d +20)
    if oi_funding["funding_regime"] == "SHORT_SQUEEZE_FUEL":
        directional_score += 20.0
    elif oi_funding["funding_regime"] == "OVERCROWDED_LONG_RISK":
        directional_score -= 15.0

    directional_score = float(np.clip(directional_score, -100.0, 100.0))
    bias = "BULLISH" if directional_score >= 15 else ("BEARISH" if directional_score <= -15 else "NEUTRAL")

    return {
        "symbol": f_sym,
        "spot_symbol": quote.get("spot_symbol"),
        "last_price": last_price,
        "fair_price": fair_price,
        "index_price": index_price,
        "fair_last_spread_pct": fair_last_spread_pct,
        "wick_manipulation_warning": wick_warning,
        "funding_rate": oi_funding["funding_rate"],
        "funding_rate_pct": oi_funding["funding_rate_pct"],
        "funding_regime": oi_funding["funding_regime"],
        "squeeze_status": oi_funding["squeeze_status"],
        "open_interest": oi_funding["open_interest"],
        "oi_change_4h_pct": oi_funding["oi_change_4h_pct"],
        "oi_window_minutes": oi_funding.get("oi_window_minutes", 0.0),
        "oi_regime": oi_funding["oi_regime"],
        "oi_description": oi_funding["oi_description"],
        "obi_20_level": ob_metrics["obi_20_level"],
        "obi_raw": ob_metrics.get("obi_raw", ob_metrics["obi_20_level"]),
        "obi_status": ob_metrics["obi_status"],
        "weighted_bid_vol_usdt": ob_metrics["weighted_bid_vol_usdt"],
        "weighted_ask_vol_usdt": ob_metrics["weighted_ask_vol_usdt"],
        "top5_bid_depth_usdt": ob_metrics["top5_bid_depth_usdt"],
        "top5_ask_depth_usdt": ob_metrics["top5_ask_depth_usdt"],
        "top5_depth_usdt": ob_metrics["top5_depth_usdt"],
        "max_zero_slippage_position_usdt": ob_metrics["max_zero_slippage_position_usdt"],
        "estimated_slippage_pct": ob_metrics.get("estimated_slippage_pct", 0.02),
        "strongest_bid_wall": ob_metrics["strongest_bid_wall"],
        "strongest_ask_wall": ob_metrics["strongest_ask_wall"],
        "cvd_trend": cvd_metrics["cvd_trend"],
        "cvd_divergence": cvd_metrics["cvd_divergence"],
        "cvd_slope_norm": cvd_metrics["cvd_slope_norm"],
        "net_delta_last_10": cvd_metrics["net_delta_last_10"],
        "cvd_method": cvd_metrics.get("cvd_method", "TRUE_TAKER_DELTA"),
        "orderflow_bias": bias,
        "orderflow_score": round(directional_score, 1),
        "orderflow_strength": round(min(100.0, abs(directional_score)), 1),
        "depth_source": depth.get("source", "LIVE_OK"),
        "timestamp": time.time(),
    }
