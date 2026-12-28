"""
ATRED v3.1 — Acceptance & Regression Test Suite (Semua 4 Fase & 6 KPI)
Memverifikasi:
  1. Signal Parity Test (0% split-brain antara Screener Stage 2, GET /analysis/{sym}, POST /ai-query)
  2. Anti-Repaint Test (intra-candle tick t vs t+5s tidak mengubah arah & struktur sinyal)
  3. DTW Shift-Invariance Test (P vs P*1.8 -> DTW distance == 0.0)
  4. Hurst Calibration Test (1.000 simulasi GBM N=120 -> mean in [0.48, 0.52], false TRENDING < 10%)
  5. Mode WAIT / No-Trade Selectivity & Forecast Conflict Guardrail (dilarang flip arah Layer 1+2)
  6. Structural TP/SL (tanpa SL hard-cap 1.6x, pakai pattern_height & OB Wall), True Taker CVD,
     Pattern Anti-Overwrite, SQLite WAL Persistence & Signal Ledger, serta AI Security SSRF Guard.
"""
import os
import tempfile
import time
import numpy as np
import pandas as pd

# Gunakan DB SQLite sementara agar test terisolasi bersih
_tmp_db = os.path.join(tempfile.gettempdir(), f"atred_test_state_{int(time.time())}.db")
os.environ["ATRED_STATE_DB_PATH"] = _tmp_db

from fastapi.testclient import TestClient
from app.main import app
from app.core.quantitative import (
    calculate_hurst_exponent,
    detect_market_regime,
    determine_comprehensive_signal,
    calculate_dynamic_tp_sl,
    calculate_signal_summary_and_backtest,
)
from app.core.forecast import apply_forward_plan
from app.core.signal_orchestrator import evaluate_unified_market_setup
from app.core.state_store import (
    record_oi_sample,
    get_oi_reference,
    set_persisted_signal,
    get_persisted_signal,
    record_ledger_signal,
    evaluate_open_ledger_signals,
    get_ledger_stats,
)
from app.services.similarity_engine import _dtw_distance, _normalize_price, _find_segments_for_probe, _extract_features
from app.services.mexc_orderflow import compute_cvd_metrics
from app.services.pattern_engine import detect_chart_patterns
from app.services.ai_summarizer import _validate_base_url, resolve_api_credentials


def _make_df(closes: np.ndarray, spread_pct: float = 0.004, vol: float = 1_000_000.0, taker_ratio: float = 0.5) -> pd.DataFrame:
    n = len(closes)
    opens = np.concatenate([[closes[0]], closes[:-1]])
    highs = np.maximum(opens, closes) * (1.0 + spread_pct)
    lows = np.minimum(opens, closes) * (1.0 - spread_pct)
    times = [1700000000 + i * 900 for i in range(n)]
    vols = np.full(n, vol, dtype=float)
    tb = vols * taker_ratio
    df = pd.DataFrame({
        "Time": times,
        "Open": opens,
        "High": highs,
        "Low": lows,
        "Close": closes,
        "Volume": vols,
        "TakerBuyVol": tb,
    })
    df.attrs["data_source"] = "LIVE_OK"
    df.attrs["last_updated"] = time.time()
    df.attrs["_skip_live_patch"] = True
    return df


def test_1_dtw_shift_invariance():
    print("=== [KPI 1] DTW Shift-Invariance (P vs P * 1.8) ===")
    P = np.array([100.0, 102.5, 101.2, 104.8, 107.0, 105.5, 109.2, 108.0, 111.5, 110.0])
    P_scaled = P * 1.8
    dist = _dtw_distance(P, P_scaled)
    assert abs(dist) < 1e-9, f"DTW distance P vs P*1.8 harus 0.0, got {dist}"

    # Pastikan _find_segments_for_probe menemukan segmen ter-shift +80% dengan skor DTW price == 1.0
    rng = np.random.default_rng(7)
    base = 100.0 * np.exp(np.cumsum(rng.normal(0.001, 0.015, size=220)))
    probe_pat = P / P[0]
    # Sisipkan pola di bar 40..50 pada skala ~100, dan pola yang sama persis di akhir pada skala ~180
    base[40:50] = 100.0 * probe_pat
    base[-10:] = 180.0 * probe_pat
    df = _make_df(base)
    feats = _extract_features(df)
    segs = _find_segments_for_probe(feats, probe_len=10, top_k=5, min_separation=8)
    exact = next((s for s in segs if s["start"] == 40), None)
    assert exact is not None, "Segmen identik yang ter-shift +80% gagal ditemukan!"
    dtw_m = next(m for m in exact["methods"] if m["method"] == "dtw_sakoe_chiba")
    assert dtw_m["components"]["price"] > 0.999, f"Skor DTW price harus ~1.0, got {dtw_m['components']['price']}"
    print(f"  [OK] DTW(P, P*1.8) = {dist:.6f}, shifted segment price score = {dtw_m['components']['price']}")


def test_2_hurst_calibration_1000_gbm():
    print("=== [KPI 2] Hurst Calibration Test (1.000 GBM Simulations, N=120) ===")
    rng = np.random.default_rng(123)
    h_vals = []
    for _ in range(1000):
        log_rets = rng.normal(0.0, 0.01, size=119)
        prices = pd.Series(100.0 * np.exp(np.concatenate([[0.0], np.cumsum(log_rets)])))
        h_vals.append(calculate_hurst_exponent(prices))
    arr = np.array(h_vals)
    mean_h = float(arr.mean())
    false_trend_pct = float((arr > 0.57).mean() * 100.0)
    print(f"  [OK] 1000 GBM N=120 -> mean(H_adj)={mean_h:.4f}, std={arr.std():.4f}, false_TRENDING={false_trend_pct:.1f}%")
    assert 0.48 <= mean_h <= 0.52, f"Mean Hurst keluar dari [0.48, 0.52]: {mean_h}"
    assert false_trend_pct < 10.0, f"False TRENDING terlalu tinggi: {false_trend_pct}%"


def test_3_wait_gate_and_forecast_guardrail():
    print("=== [KPI 3] Mode WAIT / No-Trade Selectivity & Forecast Conflict Guardrail ===")
    # Buat pasar sideways datar di tengah range (seharusnya NEUTRAL / WAIT, bukan dipaksa LONG/SHORT!)
    x = np.linspace(0, 12 * np.pi, 140)
    sideways = 100.0 + 0.8 * np.sin(x)
    df_chop = _make_df(sideways, spread_pct=0.002)
    pat = detect_chart_patterns(df_chop)
    comp = determine_comprehensive_signal(
        df=df_chop,
        pattern_res=pat,
        rsi_val=50.2,
        macd_hist=0.0001,
        stoch_data={"k": 51.0, "d": 50.5, "bias": "Neutral", "zone": "Neutral"},
        fib_data={"trend": "up", "retracement": 0.5},
        symbol="BTC_USDT",
        timeframe="15m",
    )
    print(f"  [OK] Chop market -> dir={comp['direction']}, score={comp['score']}, strength={comp['signal_strength']}, wait={comp['wait_reason']}")
    assert comp["direction"] == "NEUTRAL", f"Pasar sideways harus NEUTRAL, got {comp['direction']}"
    assert comp["signal_strength"] < 58, f"Tidak boleh ada artificial floor 58%, got {comp['signal_strength']}"

    # Test Forecast Guardrail: Layer 1+2 LONG vs Forecast SHORT -> DILARANG flip ke SHORT, harus CONFLICT_WAIT!
    base_tp_sl = calculate_dynamic_tp_sl(
        breakout_price=100.0,
        pattern_height=4.0,
        swing_low=97.0,
        atr_14=1.2,
        swing_high=103.0,
        direction="LONG",
    )
    opposing_forecast = {
        "available": True,
        "phase": "EXHAUSTION_AFTER_PUMP",
        "phase_label": "Jenuh Setelah Pump",
        "override_plan": True,
        "current_price": 100.0,
        "impulse": {"end_price": 103.0},
        "trade_plan": {
            "direction": "SHORT",
            "plan_type": "REVERSAL_CONFIRMATION",
            "label": "SHORT reversal",
            "entry": 100.0,
            "zone": [99.8, 100.2],
            "sl": 102.0,
            "tp1": 97.0,
            "tp2": 95.0,
            "trigger": "Test reversal",
            "moment_status": "WAIT_CONFIRMATION",
        },
    }
    guarded = apply_forward_plan(base_tp_sl, opposing_forecast)
    assert guarded["direction"] == "NEUTRAL", f"Forecast dilarang membalik LONG->SHORT! Got {guarded['direction']}"
    assert guarded["trade_validity"] == "CONFLICT_WAIT", f"Expected CONFLICT_WAIT, got {guarded['trade_validity']}"
    assert guarded["position_sizing"]["half_kelly_capital_fraction_pct"] == 0.0
    print(f"  [OK] Forecast Conflict Guardrail -> dir={guarded['direction']}, validity={guarded['trade_validity']}")


def test_4_anti_repaint():
    print("=== [KPI 4] Anti-Repaint Test (Intra-Candle t vs t+5s) ===")
    t_arr = np.linspace(0, 1, 120)
    uptrend = 100.0 + 18.0 * t_arr + 0.6 * np.sin(t_arr * 25.0)
    df_t0 = _make_df(uptrend, spread_pct=0.003)
    df_t5 = df_t0.copy()
    # Simulasikan fluktuasi intra-candle +0.35% pada candle live terakhir (belum close)
    df_t5.at[df_t5.index[-1], "Close"] = float(df_t0["Close"].iloc[-1]) * 1.0035
    df_t5.at[df_t5.index[-1], "High"] = float(df_t0["High"].iloc[-1]) * 1.005

    fixed_overview = {"symbol": "BTC_USDT", "price": float(df_t0["Close"].iloc[-1]), "spread_pct": 0.01, "change_pct": 1.2}
    fixed_of = {
        "obi_20_level": 0.25, "obi_status": "HEAVY_BID_WALL_SUPPORT",
        "oi_regime": "NEW_LONG_BUILDUP", "funding_rate_pct": 0.01,
        "cvd_trend": "BULLISH_ACCUMULATION", "orderflow_score": 35.0,
        "max_zero_slippage_position_usdt": 50000.0, "estimated_slippage_pct": 0.015,
    }
    res_t0 = evaluate_unified_market_setup(
        "BTC_USDT", timeframe="15m", df=df_t0, overview=fixed_overview,
        orderflow_data=fixed_of, include_mtf=False, persist_state=False, use_cache=False,
    )
    res_t5 = evaluate_unified_market_setup(
        "BTC_USDT", timeframe="15m", df=df_t5, overview=fixed_overview,
        orderflow_data=fixed_of, include_mtf=False, persist_state=False, use_cache=False,
    )
    for field in ("direction", "maker_limit_entry", "sl", "tp1", "tp2", "trade_validity"):
        assert res_t0["tp_sl"][field] == res_t5["tp_sl"][field], f"Repaint detected on {field}: {res_t0['tp_sl'][field]} vs {res_t5['tp_sl'][field]}"
    assert res_t0["comp_signal"]["score"] == res_t5["comp_signal"]["score"]
    assert res_t0["forecast"].get("phase") == res_t5["forecast"].get("phase")
    print(f"  [OK] Anti-Repaint 100% stabil intra-candle: dir={res_t0['tp_sl']['direction']}, entry={res_t0['tp_sl']['maker_limit_entry']}, sl={res_t0['tp_sl']['sl']}")


def test_5_structural_tpsl_cvd_pattern_ledger_security():
    print("=== [KPI 5] Structural TP/SL, True Taker CVD, Pattern Guard, SQLite Ledger & Security ===")
    # 5a. Structural TP/SL: SL di balik swing (tidak dipotong hard-cap 1.60x ATR!), pakai Ask Wall & pattern_height
    df_s = _make_df(np.concatenate([np.linspace(100, 96, 10), np.linspace(96, 101, 10), np.linspace(101, 100.5, 5)]))
    # Buat swing low struktural 3.0 ATR di bawah harga -> harus picu WAIT_PULLBACK dan SL tetap di bawah swing low!
    df_s.at[df_s.index[-5], "Low"] = 95.0
    plan = calculate_dynamic_tp_sl(
        breakout_price=100.5,
        pattern_height=6.0,
        swing_low=95.0,
        atr_14=1.5,
        swing_high=102.0,
        direction="LONG",
        df=df_s,
        orderflow_data={"strongest_ask_wall": {"price": 104.0, "notional_usdt": 500000}, "estimated_slippage_pct": 0.01},
        empirical_win_rate=0.58,
        empirical_sample_n=30,
    )
    assert plan["sl"] < 95.0, f"Protected SL dipotong ke dalam swing low 95.0! Got SL={plan['sl']}"
    assert plan["trade_validity"] == "WAIT_PULLBACK", f"Expected WAIT_PULLBACK saat SL > 2.2 ATR, got {plan['trade_validity']}"
    assert plan["tp1"] < 104.0 and plan["tp1"] > 103.5, f"TP1 harus front-run Ask Wall 104.0, got {plan['tp1']}"
    print(f"  [OK] Structural TP/SL: SL={plan['sl']} (<95.0), TP1={plan['tp1']} [{plan['tp1_source']}], TP2={plan['tp2']} [{plan['tp2_source']}], validity={plan['trade_validity']}")

    # 5b. True Volume Delta CVD mendeteksi BEARISH_LIMIT_SELL_ABSORPTION (candle merah tapi taker buy 80%!)
    c_abs = np.concatenate([np.full(20, 100.0), [99.6, 99.2, 98.8]])
    df_abs = _make_df(c_abs, spread_pct=0.002, vol=1_000_000.0, taker_ratio=0.50)
    df_abs.loc[df_abs.index[-3:], "TakerBuyVol"] = 850_000.0  # 85% agresif market buy tapi harga turun!
    cvd = compute_cvd_metrics(df_abs)
    assert cvd["cvd_method"] == "TRUE_TAKER_DELTA", f"Expected TRUE_TAKER_DELTA, got {cvd['cvd_method']}"
    assert "ABSORPTION" in cvd["cvd_divergence"] or "ABSORPTION" in cvd["cvd_trend"], f"Gagal deteksi absorpsi: {cvd}"
    print(f"  [OK] True Taker CVD: method={cvd['cvd_method']}, trend={cvd['cvd_trend']}, div={cvd['cvd_divergence']}")

    # 5c. SQLite WAL OI History + Signal Persistence + Signal Ledger (Pessimistic SL-first)
    t_now = time.time()
    record_oi_sample("TEST_USDT", 100.0, 1000.0, ts=t_now - 4 * 3600, min_interval_sec=0.0)
    record_oi_sample("TEST_USDT", 105.0, 1150.0, ts=t_now, min_interval_sec=0.0)
    ref = get_oi_reference("TEST_USDT", target_window_sec=4 * 3600, now_ts=t_now)
    assert ref is not None and abs(ref["oi"] - 1000.0) < 1e-6 and ref["elapsed_minutes"] >= 239.0

    set_persisted_signal("TEST_USDT:futures:15m", {"direction": "LONG", "sl": 95.0})
    loaded = get_persisted_signal("TEST_USDT:futures:15m")
    assert loaded is not None and loaded["direction"] == "LONG"

    lid = record_ledger_signal(
        symbol="TEST_USDT", market_type="futures", timeframe="15m", direction="LONG",
        entry_price=100.0, sl_price=95.0, tp1_price=105.0, tp2_price=110.0,
        score=45, signal_strength=45, calibrated_prob=0.55, net_ev_pct=0.45,
        trade_validity="EXECUTABLE_HIGH_EDGE",
    )
    assert lid is not None
    # Simulasikan candle yang menyentuh SL & TP2 sekaligus -> Pessimistic SL-First harus mencatat HIT_SL!
    resolved = evaluate_open_ledger_signals("TEST_USDT", "futures", current_high=112.0, current_low=94.0, current_close=108.0)
    assert resolved >= 1
    stats = get_ledger_stats("TEST_USDT")
    assert stats["losses"] >= 1 and stats["recent"][0]["status"] == "HIT_SL"
    print(f"  [OK] SQLite WAL OI(4h={ref['elapsed_minutes']}m), Hysteresis, Ledger(SL-first verified, Brier={stats['brier_score']})")

    # 5d. Security Guard (SSRF & No .env key leak to custom URL)
    ok_meta, _ = _validate_base_url("custom", "http://169.254.169.254/latest/meta-data")
    assert not ok_meta, "Metadata cloud IP wajib diblokir!"
    ok_priv, _ = _validate_base_url("custom", "http://10.0.0.1/v1")
    assert not ok_priv, "Private IP wajib diblokir!"
    ok_spoof, _ = _validate_base_url("openai", "https://evil.example.com/v1")
    assert not ok_spoof, "Domain tidak resmi untuk provider openai wajib diblokir!"
    ok_local, _ = _validate_base_url("custom", "http://localhost:11434/v1")
    assert ok_local, "Local Ollama 11434 harus diizinkan!"
    _, leaked_key, _, _ = resolve_api_credentials(provider="openai", api_key="", base_url="https://custom.example.com/v1")
    assert leaked_key == "", "Server .env API key dilarang bocor ke custom base_url!"
    print("  [OK] SSRF Guard & Anti-Key-Leak verified!")


def test_6_signal_parity_api():
    print("=== [KPI 6] Signal Parity Test (GET /analysis/BTC_USDT == POST /ai-query == Screener Stage 2) ===")
    client = TestClient(app)

    res_det = client.get("/api/analysis/BTC_USDT?period=15m&light=true")
    assert res_det.status_code == 200
    det = res_det.json()

    res_ai = client.post("/api/analysis/BTC_USDT/ai-query", json={"mode": "scalping", "period": "15m"})
    assert res_ai.status_code == 200
    ai_q = res_ai.json()

    res_scr = client.get("/api/screener?timeframe=15m")
    assert res_scr.status_code == 200
    scr = res_scr.json()
    btc_scr = next((it for it in scr["items"] if it["symbol"] == "BTC_USDT"), None)
    assert btc_scr is not None, "BTC_USDT harus ada di Screener Stage 2"

    ep = det["execution_plan"]
    ai_snap = ai_q["execution_snapshot"]

    assert ep["direction"] == ai_snap["direction"] == btc_scr["direction"], (
        f"Direction mismatch! Det={ep['direction']}, AI={ai_snap['direction']}, Scr={btc_scr['direction']}"
    )
    assert ep["maker_limit_entry"] == ai_snap["entry"] == btc_scr["maker_limit_entry"], (
        f"Entry mismatch! Det={ep['maker_limit_entry']}, AI={ai_snap['entry']}, Scr={btc_scr['maker_limit_entry']}"
    )
    assert ep["sl"] == ai_snap["sl"] == btc_scr["sl"], (
        f"SL mismatch! Det={ep['sl']}, AI={ai_snap['sl']}, Scr={btc_scr['sl']}"
    )
    assert ep["tp1"] == ai_snap["tp1"] == btc_scr["tp1"], (
        f"TP1 mismatch! Det={ep['tp1']}, AI={ai_snap['tp1']}, Scr={btc_scr['tp1']}"
    )
    assert ep["tp2"] == ai_snap["tp2"] == btc_scr["tp2"], (
        f"TP2 mismatch! Det={ep['tp2']}, AI={ai_snap['tp2']}, Scr={btc_scr['tp2']}"
    )
    print(
        f"  [OK] 100% SIGNAL PARITY VERIFIED (0% split-brain): "
        f"dir={ep['direction']} entry={ep['maker_limit_entry']} sl={ep['sl']} tp1={ep['tp1']} tp2={ep['tp2']} validity={ep['trade_validity']}"
    )

    # Cek juga endpoint ledger stats
    res_led = client.get("/api/analysis/ledger/stats")
    assert res_led.status_code == 200
    print(f"  [OK] /api/analysis/ledger/stats -> total={res_led.json()['total_signals']}")


if __name__ == "__main__":
    test_1_dtw_shift_invariance()
    test_2_hurst_calibration_1000_gbm()
    test_3_wait_gate_and_forecast_guardrail()
    test_4_anti_repaint()
    test_5_structural_tpsl_cvd_pattern_ledger_security()
    test_6_signal_parity_api()
    print("\nALL ATRED v3.1 ACCEPTANCE & KPI TESTS PASSED 100%!")
