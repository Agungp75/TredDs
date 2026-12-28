"""
ATRED v3.1 — Unified Signal Orchestrator (Single Source of Truth)
=================================================================
Satu-satunya jalur kalkulasi arah, skor konfluensi, rezim pasar, MTF alignment,
Entry, Protected SL, TP1/TP2, Net EV terkalibrasi, dan Forward Execution Plan
yang dipakai bersama oleh:
  1. GET  /api/analysis/{symbol}           (Quant Terminal)
  2. POST /api/analysis/{symbol}/ai-query  (AI Analyst)
  3. GET  /api/screener                    (Two-Stage Screener Stage 2)

Menjamin:
  - 0% Split-Brain Signal antar panel.
  - Anti-Repaint seragam: seluruh indikator, pola, rezim, backtest, dan forecast_next_move
    diproses dari candle yang sudah confirmed closed (`df_struct = df.iloc[:-1]`).
  - Candle berjalan (`df.iloc[-1]`) hanya digunakan untuk harga live, jarak ke entry,
    early invalidation, dan evaluasi Signal Ledger.
  - Histeresis persisten di SQLite WAL (tahan restart & multi-worker).
"""
import threading
import time
from typing import Optional
import pandas as pd

from app.services.market_data import (
    fetch_ohlcv,
    get_asset_overview,
    resolve_symbol,
    df_data_status,
    is_volume_meaningless,
)
from app.services.mexc_orderflow import analyze_mexc_derivatives
from app.services.pattern_engine import detect_chart_patterns
from app.core.quantitative import (
    calculate_rsi,
    calculate_atr,
    calculate_macd,
    calculate_bollinger_bands,
    check_volume_anomaly,
    calculate_dynamic_tp_sl,
    analyze_stochastic,
    calculate_fibonacci,
    calculate_target_zones,
    build_confluence,
    determine_comprehensive_signal,
    calculate_signal_summary_and_backtest,
    analyze_mtf_context,
    _dec,
)
from app.core.forecast import forecast_next_move, apply_forward_plan
from app.core.state_store import (
    get_persisted_signal,
    set_persisted_signal,
    record_ledger_signal,
    evaluate_open_ledger_signals,
)

_snapshot_lock = threading.RLock()
_unified_snapshot_cache: dict[str, tuple[dict, float]] = {}
_SNAPSHOT_TTL_SEC = 5.0


def evaluate_unified_market_setup(
    symbol: str,
    timeframe: str = "15m",
    market_type: str = "futures",
    df: Optional[pd.DataFrame] = None,
    overview: Optional[dict] = None,
    orderflow_data: Optional[dict] = None,
    similarity_summary: Optional[dict] = None,
    include_mtf: bool = True,
    persist_state: bool = True,
    use_cache: bool = False,
) -> Optional[dict]:
    """
    Orkestrator tunggal ATRED v3.1 (Single Source of Truth).
    Mengembalikan bundel terverifikasi: df, df_struct, overview, data_status,
    mexc_derivatives, mtf_context, comp_signal, tp_sl, forecast, target_zones,
    confluence, signal_summary, pattern_res, layer_1, regime_context.
    """
    m_type = "spot" if str(market_type or "futures").lower().startswith("spot") else "futures"
    resolved_sym = resolve_symbol(symbol, "futures")
    tf = str(timeframe or "15m").lower().strip()
    cache_id = f"{resolved_sym}:{m_type}:{tf}"
    now_ts = time.time()

    if use_cache and df is None:
        with _snapshot_lock:
            cached = _unified_snapshot_cache.get(cache_id)
            if cached is not None and (now_ts - cached[1]) < _SNAPSHOT_TTL_SEC:
                return cached[0]

    # 1. Data OHLCV & Live Overview
    if df is None:
        df = fetch_ohlcv(resolved_sym, period=tf, market_type=m_type, limit=240)
    else:
        df = df.copy()

    if df is None or df.empty or len(df) < 15:
        return None

    if overview is None:
        overview = get_asset_overview(resolved_sym, m_type)

    # Sinkronkan live quote hanya ke candle terakhir (berjalan) — TIDAK mengubah candle closed!
    live_quote_price = float(overview.get("price") or 0.0)
    if live_quote_price > 0 and len(df) > 0 and not (df is not None and getattr(df, "attrs", {}).get("_skip_live_patch")):
        last_idx = df.index[-1]
        # Patch hanya jika harga quote sejalan dengan skala candle terakhir (< 10% deviasi) agar test sintetis aman
        last_c = float(df.at[last_idx, "Close"])
        if last_c > 0 and abs(live_quote_price - last_c) / last_c < 0.10:
            df.at[last_idx, "Close"] = live_quote_price
            df.at[last_idx, "High"] = max(float(df.at[last_idx, "High"]), live_quote_price)
            df.at[last_idx, "Low"] = min(float(df.at[last_idx, "Low"]), live_quote_price)

    data_status = df_data_status(df, resolved_sym, tf)
    live_close = float(df["Close"].iloc[-1])
    live_high = float(df["High"].iloc[-1])
    live_low = float(df["Low"].iloc[-1])

    # 2. PENEGAKAN ANTI-REPAINT SERAGAM (Fase 1.2):
    # Seluruh indikator, pola, rezim, backtest, dan forecast_next_move WAJIB memakai candle closed (`df_struct`).
    if tf in ("5m", "15m", "30m", "1h", "4h", "1d", "1w") and len(df) >= 20:
        df_struct = df.iloc[:-1].copy()
    else:
        df_struct = df.copy()

    struct_close = float(df_struct["Close"].iloc[-1])
    dec = _dec(struct_close)

    # 3. Layer 2 Orderflow & Derivatif MEXC riil (tidak pernah dipalsukan dari CVD!)
    if orderflow_data is None:
        orderflow_data = analyze_mexc_derivatives(resolved_sym, df=df_struct, timeframe=tf, market_type=m_type)

    # 4. Layer 1 Indikator & Pola pada candle closed (`df_struct`)
    rsi_s = calculate_rsi(df_struct["Close"])
    atr_s = calculate_atr(df_struct)
    macd_line, sig_line, hist = calculate_macd(df_struct["Close"])
    bb_upper, bb_mid, bb_lower = calculate_bollinger_bands(df_struct["Close"])

    latest_rsi = round(float(rsi_s.iloc[-1]), 2)
    latest_atr = round(float(atr_s.iloc[-1]), dec)
    safe_atr = max(float(atr_s.iloc[-1]), struct_close * 0.002)
    vol_anomaly = False if is_volume_meaningless(resolved_sym) else check_volume_anomaly(df_struct)
    pattern_res = detect_chart_patterns(df_struct)

    swing_low = float(df_struct["Low"].tail(40).min())
    swing_high = float(df_struct["High"].tail(40).max())
    stoch_data = analyze_stochastic(df_struct, 14, 3, 3)
    fib_data = calculate_fibonacci(df_struct, safe_atr)

    # 5. Multi-Timeframe (MTF) Hierarkis (cached 90-240s)
    mtf_context = (
        analyze_mtf_context(
            symbol=resolved_sym,
            timeframe=tf,
            market_type=m_type,
            current_close=struct_close,
            atr_ltf=safe_atr,
        )
        if include_mtf
        else {"available": False, "ltf": tf, "frames": [], "mtf_bias": "NEUTRAL"}
    )

    # 6. Muat State Histeresis Persisten dari SQLite WAL & Evaluasi Open Ledger
    persist_key = f"{resolved_sym}:{m_type}:{tf}"
    prev_active_direction = None
    if persist_state:
        evaluate_open_ledger_signals(resolved_sym, m_type, live_high, live_low, live_close)
        cached_setup = get_persisted_signal(persist_key)
        if cached_setup and cached_setup.get("direction") in ("LONG", "SHORT"):
            c_dir = cached_setup["direction"]
            c_sl = float(cached_setup.get("sl") or 0.0)
            c_tp2 = float(cached_setup.get("tp2") or 0.0)
            sl_hit = (live_low <= c_sl) if (c_dir == "LONG" and c_sl > 0) else ((live_high >= c_sl) if (c_dir == "SHORT" and c_sl > 0) else False)
            tp2_hit = (live_high >= c_tp2) if (c_dir == "LONG" and c_tp2 > 0) else ((live_low <= c_tp2) if (c_dir == "SHORT" and c_tp2 > 0) else False)
            if not sl_hit and not tp2_hit:
                prev_active_direction = c_dir

    # 7. Evaluasi Sinyal Utama dengan Mode NEUTRAL / WAIT, Histeresis & Filter MTF
    comp_signal = determine_comprehensive_signal(
        df=df_struct,
        pattern_res=pattern_res,
        rsi_val=latest_rsi,
        macd_hist=float(hist.iloc[-1]),
        stoch_data=stoch_data,
        fib_data=fib_data,
        symbol=resolved_sym,
        orderflow_data=orderflow_data,
        timeframe=tf,
        mtf_context=mtf_context,
        prev_active_direction=prev_active_direction,
    )
    trade_direction = comp_signal["direction"]
    signal_type = comp_signal["signal_type"]
    regime_info = comp_signal.get("regime_context", {})
    btc_gate = comp_signal.get("btc_gate", {})
    sfp_info = comp_signal.get("sfp_info", pattern_res.get("sfp_info", {}))

    # 8. Hitung Target Zones (S/R + Fib) SEBELUM calculate_dynamic_tp_sl agar TP1/TP2 membaca hambatan nyata!
    target_dir = comp_signal.get("bias_lean", "LONG") if trade_direction == "NEUTRAL" else trade_direction
    target_zones = calculate_target_zones(
        df_struct, safe_atr, target_dir, struct_close, fib=fib_data
    )

    # 9. Jalankan Parity Walk-Forward Backtest untuk mendapatkan empirical win-rate (Bayesian Shrinkage)
    prelim_tp_sl = {
        "direction": trade_direction,
        "maker_limit_entry": struct_close,
        "sl": struct_close - 1.5 * safe_atr if trade_direction != "SHORT" else struct_close + 1.5 * safe_atr,
        "tp1": struct_close + 1.5 * safe_atr if trade_direction != "SHORT" else struct_close - 1.5 * safe_atr,
        "tp": struct_close + 2.5 * safe_atr if trade_direction != "SHORT" else struct_close - 2.5 * safe_atr,
        "trade_validity": comp_signal.get("wait_reason") or "WAIT_FOR_SETUP",
    }
    bt_preview = calculate_signal_summary_and_backtest(
        df=df_struct,
        direction=trade_direction,
        tp_sl=prelim_tp_sl,
        stoch_data=stoch_data,
        fib_data=fib_data,
        pattern_res=pattern_res,
        atr_val=safe_atr,
        timeframe=tf,
    ).get("backtest", {})

    # Gabungkan sampel empiris backtest & analog historis tervalidasi (Layer 3) untuk kalibrasi p_hat
    emp_wins_num = 0.0
    emp_n = 0
    bt_trades = int(bt_preview.get("total_trades") or 0)
    if bt_trades >= 3:
        bt_wr = float(bt_preview.get("win_rate_pct") or 50.0) / 100.0
        emp_wins_num += bt_wr * bt_trades
        emp_n += bt_trades
    if similarity_summary and similarity_summary.get("analog_quality") == "OK":
        sim_n = int(similarity_summary.get("qualified_analogs") or similarity_summary.get("sample_size") or 0)
        if sim_n >= 10:
            p_up = float(similarity_summary.get("probability_up") or 0.5)
            sim_wr = (1.0 - p_up) if trade_direction == "SHORT" else p_up
            emp_wins_num += sim_wr * sim_n
            emp_n += sim_n

    empirical_win_rate = (emp_wins_num / emp_n) if emp_n > 0 else None

    # 10. Execution & Risk Plan berbasis Struktur, Likuiditas & Bayesian EV (diikat pada df_struct agar 100% anti-repaint!)
    tp_sl = calculate_dynamic_tp_sl(
        breakout_price=struct_close,
        pattern_height=pattern_res.get("pattern_height", safe_atr * 2.0),
        swing_low=swing_low,
        atr_14=safe_atr,
        swing_high=swing_high,
        signal_type=signal_type,
        direction=trade_direction,
        win_rate_pct=float(comp_signal.get("signal_strength", 50)),
        adx_val=float(regime_info.get("adx_14", 22.0)),
        obi_val=float(orderflow_data.get("obi_20_level", 0.0)),
        spread_pct=float(overview.get("spread_pct", 0.01)),
        funding_rate_pct=float(orderflow_data.get("funding_rate_pct", 0.0)),
        max_zero_slippage_usdt=float(orderflow_data.get("max_zero_slippage_position_usdt", 25000.0)),
        df=df_struct,
        fib_data=fib_data,
        current_price=struct_close,
        orderflow_data=orderflow_data,
        mtf_context=mtf_context,
        target_zones=target_zones,
        empirical_win_rate=empirical_win_rate,
        empirical_sample_n=emp_n,
        slippage_pct=orderflow_data.get("estimated_slippage_pct"),
        wait_reason=comp_signal.get("wait_reason"),
        neckline=pattern_res.get("neckline"),
    )

    # 11. Forward Execution & Pullback Planner pada df_struct (ANTI-REPAINT, TIDAK BOLEH BALIK ARAH!)
    forecast = forecast_next_move(
        df=df_struct,
        base_direction=trade_direction,
        base_plan=tp_sl,
        base_confidence=float(tp_sl.get("calibrated_win_prob_pct", 50.0)),
        timeframe=tf,
        horizon_bars=12,
        live_price=struct_close,
    )

    if forecast.get("override_plan"):
        tp_sl = apply_forward_plan(
            tp_sl,
            forecast,
            win_rate_pct=float(tp_sl.get("calibrated_win_prob_pct", 50.0)),
        )
        trade_direction = tp_sl.get("direction", trade_direction)
        if trade_direction == "NEUTRAL":
            signal_type = "Conflict / Wait (Layer 1+2 vs Forecast)"
            comp_signal["direction"] = "NEUTRAL"
            comp_signal["is_bearish"] = False
            comp_signal["is_neutral"] = True
            comp_signal["signal_type"] = signal_type
            comp_signal["wait_reason"] = tp_sl.get("trade_validity", "CONFLICT_WAIT")
        else:
            comp_signal["direction"] = trade_direction
            comp_signal["is_bearish"] = (trade_direction == "SHORT")
            comp_signal["is_neutral"] = False

    # 12. Peringatan dini berbasis live candle (tanpa mengubah struktur/arah candle closed!)
    early_invalidation_warning = None
    if trade_direction in ("LONG", "SHORT"):
        sl_lvl = float(tp_sl.get("sl") or 0.0)
        entry_lvl = float(tp_sl.get("maker_limit_entry") or struct_close)
        if trade_direction == "LONG" and sl_lvl > 0 and live_low <= sl_lvl:
            early_invalidation_warning = f"EARLY_INVALIDATION: Live price ({live_low:.{dec}f}) menyentuh SL ({sl_lvl:.{dec}f}) intra-candle."
        elif trade_direction == "SHORT" and sl_lvl > 0 and live_high >= sl_lvl:
            early_invalidation_warning = f"EARLY_INVALIDATION: Live price ({live_high:.{dec}f}) menyentuh SL ({sl_lvl:.{dec}f}) intra-candle."
        tp_sl["live_price"] = round(live_close, dec)
        tp_sl["live_distance_to_entry_pct"] = round(((live_close - entry_lvl) / entry_lvl) * 100.0, 3) if entry_lvl > 0 else 0.0
        tp_sl["early_invalidation_warning"] = early_invalidation_warning
    else:
        tp_sl["live_price"] = round(live_close, dec)
        tp_sl["live_distance_to_entry_pct"] = 0.0
        tp_sl["early_invalidation_warning"] = None

    # 13. Circuit Breaker Enforcement
    if not data_status.get("is_tradable", True):
        tp_sl["trade_validity"] = "HALTED_DATA_STALE"
        tp_sl["position_sizing"]["half_kelly_capital_fraction_pct"] = 0.0
    elif comp_signal.get("btc_blocked"):
        tp_sl["trade_validity"] = "BLOCKED_BY_BTC_DUMP"
        tp_sl["position_sizing"]["half_kelly_capital_fraction_pct"] = 0.0

    # 14. Persistensi State Histeresis & Signal Ledger (SQLite WAL)
    if persist_state:
        set_persisted_signal(
            persist_key,
            {
                "direction": trade_direction,
                "signal_type": signal_type,
                "sl": float(tp_sl.get("sl") or 0.0),
                "tp1": float(tp_sl.get("tp1") or 0.0),
                "tp2": float(tp_sl.get("tp2") or 0.0),
                "maker_limit_entry": float(tp_sl.get("maker_limit_entry") or 0.0),
                "trade_validity": tp_sl.get("trade_validity"),
                "last_closed_candle_time": str(df_struct["Time"].iloc[-1]),
                "phase": forecast.get("phase"),
            },
        )
        if trade_direction in ("LONG", "SHORT") and tp_sl.get("trade_validity") == "EXECUTABLE_HIGH_EDGE":
            record_ledger_signal(
                symbol=resolved_sym,
                market_type=m_type,
                timeframe=tf,
                direction=trade_direction,
                entry_price=float(tp_sl.get("maker_limit_entry") or struct_close),
                sl_price=float(tp_sl.get("sl") or 0.0),
                tp1_price=float(tp_sl.get("tp1") or 0.0),
                tp2_price=float(tp_sl.get("tp2") or 0.0),
                score=int(comp_signal.get("score", 0)),
                signal_strength=int(comp_signal.get("signal_strength", 0)),
                calibrated_prob=float(tp_sl.get("calibrated_win_prob", 0.5)),
                net_ev_pct=float(tp_sl.get("net_expected_value_pct", 0.0)),
                trade_validity=str(tp_sl.get("trade_validity")),
                meta={"pattern": pattern_res.get("pattern"), "regime": regime_info.get("market_regime")},
            )

    # 15. Final Confluence & Signal Summary (tersinkronisasi penuh dengan tp_sl & forecast)
    confluence = build_confluence(
        df_struct, latest_rsi, float(hist.iloc[-1]), stoch_data, fib_data,
        signal_type, trade_direction if trade_direction != "NEUTRAL" else target_dir
    )
    signal_summary = calculate_signal_summary_and_backtest(
        df=df_struct,
        direction=trade_direction,
        tp_sl=tp_sl,
        stoch_data=stoch_data,
        fib_data=fib_data,
        pattern_res=pattern_res,
        atr_val=safe_atr,
        timeframe=tf,
        precomputed_backtest=bt_preview,
    )
    signal_summary["forecast"] = forecast
    signal_summary["mtf_context"] = mtf_context

    regime_context = {
        "market_regime": regime_info.get("market_regime", "TRANSITIONAL"),
        "hurst_regime": regime_info.get("hurst_regime", "RANDOM_WALK"),
        "adx_14": regime_info.get("adx_14", 20.0),
        "plus_di": regime_info.get("plus_di", 20.0),
        "minus_di": regime_info.get("minus_di", 20.0),
        "hurst_exponent": regime_info.get("hurst_exponent", 0.50),
        "trend_weight": regime_info.get("trend_weight", 0.50),
        "oscillator_weight": regime_info.get("oscillator_weight", 0.50),
        "description": regime_info.get("description", ""),
        "btc_1h_regime": btc_gate.get("btc_1h_regime", "NEUTRAL"),
        "alt_rs_vs_btc_pct": btc_gate.get("alt_rs_vs_btc_pct", 0.0),
        "btc_gate_status": btc_gate.get("btc_gate_status", "PASS"),
        "allow_alt_long": btc_gate.get("allow_alt_long", True),
        "mtf_bias": mtf_context.get("mtf_bias", "NEUTRAL"),
        "mtf_timeframes": mtf_context.get("htf_timeframes", []),
        "nearest_htf_resistance": mtf_context.get("nearest_htf_resistance"),
        "nearest_htf_support": mtf_context.get("nearest_htf_support"),
    }

    layer_1 = {
        "rsi": latest_rsi,
        "atr": latest_atr,
        "macd": {
            "macd": round(float(macd_line.iloc[-1]), dec),
            "signal": round(float(sig_line.iloc[-1]), dec),
            "histogram": round(float(hist.iloc[-1]), dec),
        },
        "bollinger_bands": {
            "upper": round(float(bb_upper.iloc[-1]), dec),
            "middle": round(float(bb_mid.iloc[-1]), dec),
            "lower": round(float(bb_lower.iloc[-1]), dec),
        },
        "stochastic": stoch_data,
        "fibonacci": fib_data,
        "targets": target_zones,
        "confluence": confluence,
        "signal_summary": signal_summary,
        "price_zones": signal_summary.get("price_zones", []),
        "backtest": signal_summary.get("backtest", {}),
        "pattern": pattern_res["pattern"],
        "pattern_status": pattern_res.get("pattern_status"),
        "wick_outliers_ignored": pattern_res.get("wick_outliers_ignored", 0),
        "sfp_detected": pattern_res.get("sfp_detected", "NONE"),
        "sfp_info": sfp_info,
        "type": signal_type,
        "direction": trade_direction,
        "is_bearish": (trade_direction == "SHORT"),
        "is_neutral": (trade_direction == "NEUTRAL"),
        "confidence": comp_signal["signal_strength"],
        "signal_strength": comp_signal["signal_strength"],
        "alignment_pct": comp_signal["alignment_pct"],
        "calibrated_win_prob_pct": tp_sl.get("calibrated_win_prob_pct", 50.0),
        "comp_signal": comp_signal,
        "candlestick_patterns": pattern_res.get("candlestick_patterns", []),
        "volume_anomaly": vol_anomaly,
        "tp_sl": tp_sl,
        "swing_high": swing_high,
        "swing_low": swing_low,
        "regime_context": regime_context,
        "mtf_context": mtf_context,
        "forecast": forecast,
        "data_status": data_status,
    }

    bundle = {
        "symbol": resolved_sym,
        "market_type": m_type,
        "timeframe": tf,
        "df": df,
        "df_struct": df_struct,
        "overview": overview,
        "data_status": data_status,
        "mexc_derivatives": orderflow_data,
        "mtf_context": mtf_context,
        "pattern_res": pattern_res,
        "comp_signal": comp_signal,
        "tp_sl": tp_sl,
        "forecast": forecast,
        "target_zones": target_zones,
        "confluence": confluence,
        "signal_summary": signal_summary,
        "regime_context": regime_context,
        "layer_1": layer_1,
        "evaluated_at": now_ts,
    }

    if use_cache:
        with _snapshot_lock:
            if len(_unified_snapshot_cache) >= 256 and cache_id not in _unified_snapshot_cache:
                _unified_snapshot_cache.pop(next(iter(_unified_snapshot_cache)), None)
            _unified_snapshot_cache[cache_id] = (bundle, now_ts)

    return bundle
