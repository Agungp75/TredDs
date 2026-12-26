import asyncio
from typing import Optional
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
import numpy as np

from app.services.chart_image_analyzer import (
    analyze_tradingview_chart_image_in_memory,
    score_analysis_similarity,
    _optional_ai_vision_enrich,
)
from app.services.market_data import DEFAULT_ASSETS, fetch_ohlcv
from app.services.similarity_engine import match_current_market_pattern
from app.services.pattern_engine import detect_chart_patterns
from app.api.routers.crypto import get_dynamic_top40_mexc_symbols, TIMEFRAME_FETCH_MAP
from app.core.quantitative import (
    calculate_rsi,
    calculate_atr,
    calculate_macd,
    analyze_stochastic,
    calculate_fibonacci,
    determine_comprehensive_signal,
    calculate_dynamic_tp_sl,
    _dec,
)

router = APIRouter(prefix="/chart-image-search", tags=["TradingView Chart Image Search (Ephemeral RAM-Only)"])

MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_MIME_PREFIXES = ("image/png", "image/jpeg", "image/jpg", "image/webp", "image/bmp")
AUTO_SEARCH_TIMEFRAMES = ["15m", "1h", "4h"]


@router.post("")
async def search_similar_charts_from_image(
    file: UploadFile = File(..., description="Screenshot analisa TradingView (diproses 100% di RAM, tidak disimpan)"),
    timeframe: str = Form("auto"),
    market_type: str = Form("future"),
    top_k: int = Form(12),
    user_note: str = Form(""),
    crop_x: Optional[float] = Form(None),
    crop_y: Optional[float] = Form(None),
    crop_w: Optional[float] = Form(None),
    crop_h: Optional[float] = Form(None),
    ai_provider: Optional[str] = Form(None),
    ai_api_key: Optional[str] = Form(None),
    ai_model: Optional[str] = Form(None),
    ai_base_url: Optional[str] = Form(None),
):
    """
    Menerima 1 gambar screenshot analisa TradingView secara ephemeral (100% in-memory,
    TIDAK PERNAH disimpan ke disk/storage), mengekstrak kurva grafik & ciri analisanya,
    lalu memindai Top-40 koin MEXC paling likuid untuk menemukan grafik serupa & analisa mirip.
    """
    content_type = (file.content_type or "").lower()
    if content_type and not any(content_type.startswith(p) for p in ALLOWED_MIME_PREFIXES):
        raise HTTPException(
            status_code=415,
            detail="Format file tidak didukung. Gunakan gambar PNG, JPG, JPEG, atau WEBP.",
        )

    raw_bytes = await file.read()
    await file.close()

    if not raw_bytes:
        raise HTTPException(status_code=400, detail="File gambar kosong.")
    if len(raw_bytes) > MAX_IMAGE_SIZE_BYTES:
        del raw_bytes
        raise HTTPException(status_code=413, detail="Ukuran gambar melebihi batas maksimal 10 MB.")

    crop_box = None
    if all(v is not None for v in (crop_x, crop_y, crop_w, crop_h)):
        crop_box = {
            "x": float(crop_x),
            "y": float(crop_y),
            "w": float(crop_w),
            "h": float(crop_h),
        }

    # 1. Ekstrak kurva & analisa dari gambar secara 100% in-memory
    try:
        img_result = await asyncio.to_thread(
            analyze_tradingview_chart_image_in_memory,
            raw_bytes,
            crop_box,
            user_note or "",
            60,
        )
    except ValueError as ve:
        del raw_bytes
        raise HTTPException(status_code=422, detail=str(ve))
    except Exception as exc:
        del raw_bytes
        raise HTTPException(status_code=500, detail=f"Gagal memproses gambar grafik: {str(exc)}")

    extracted_analysis = img_result["extracted_analysis"]
    probe_series = np.asarray(img_result["probe_values"], dtype=float)

    # 2. Opsional: Pengayaan AI Vision jika user mengonfigurasi API key multimodal (tetap RAM-only)
    ai_vision_insight = None
    if ai_api_key and ai_provider in ("gemini", "openai"):
        ai_vision_insight = await _optional_ai_vision_enrich(
            image_bytes=raw_bytes,
            mime_type=content_type or "image/png",
            cv_analysis=extracted_analysis,
            user_note=user_note or "",
            provider=ai_provider,
            api_key=ai_api_key,
            model=ai_model,
            base_url=ai_base_url,
        )
        if ai_vision_insight:
            img_result["extraction_method"] = "HYBRID_CV_AI_VISION"
            if ai_vision_insight.get("bias") in ("BULLISH", "BEARISH", "NEUTRAL"):
                extracted_analysis["inferred_bias"] = ai_vision_insight["bias"]
            if ai_vision_insight.get("pattern_name"):
                extracted_analysis["ai_pattern_name"] = ai_vision_insight["pattern_name"]

    # 3. Hapus buffer bytes gambar dari RAM segera setelah ekstraksi selesai (Zero-Save Policy)
    raw_bytes = b""
    del raw_bytes

    # 4. Pindai Top-40 koin MEXC paling likuid untuk mencari grafik serupa + analisa mirip
    requested_tf = (timeframe or "auto").lower().strip()
    m_type = "spot" if str(market_type or "future").lower().startswith("spot") else "futures"
    dynamic_symbols = await asyncio.to_thread(get_dynamic_top40_mexc_symbols)

    def _evaluate_symbol(symbol: str):
        tf_list = (
            AUTO_SEARCH_TIMEFRAMES
            if (requested_tf == "auto" or requested_tf not in TIMEFRAME_FETCH_MAP)
            else [requested_tf]
        )

        best_entry = None
        best_combined = -1.0

        for tf in tf_list:
            try:
                df = fetch_ohlcv(symbol, period=tf, market_type=m_type, force_live=True, limit=180)
                if df is None or df.empty or len(df) < 48:
                    continue

                match = match_current_market_pattern(probe_series=probe_series, df=df)
                if not match:
                    continue

                chart_sim = float(match.get("match_score", 0.0))

                # Jalankan analisa kuantitatif live untuk mencocokkan "analisa yang mirip"
                closes_s = df["Close"]
                latest_close = float(closes_s.iloc[-1])
                dec = _dec(latest_close)

                rsi_s = calculate_rsi(closes_s)
                latest_rsi = round(float(rsi_s.iloc[-1]), 1) if not rsi_s.empty else 50.0
                atr_s = calculate_atr(df)
                latest_atr = round(float(atr_s.iloc[-1]), dec) if not atr_s.empty else latest_close * 0.01
                _, _, hist_s = calculate_macd(closes_s)
                macd_hist = float(hist_s.iloc[-1]) if not hist_s.empty else 0.0

                live_pattern_res = detect_chart_patterns(df)
                stoch_data = analyze_stochastic(df, 14, 3, 3)
                fib_data = calculate_fibonacci(df, latest_atr)
                comp_sig = determine_comprehensive_signal(
                    df=df,
                    pattern_res=live_pattern_res,
                    rsi_val=latest_rsi,
                    macd_hist=macd_hist,
                    stoch_data=stoch_data,
                    fib_data=fib_data,
                    symbol=symbol,
                )

                analysis_sim, match_reasons = score_analysis_similarity(
                    image_analysis=extracted_analysis,
                    live_pattern_res=live_pattern_res,
                    live_comp_sig=comp_sig,
                    live_rsi=latest_rsi,
                    live_df_closes=closes_s.to_numpy(dtype=float),
                )

                combined = round(0.60 * chart_sim + 0.40 * analysis_sim, 4)

                if combined > best_combined:
                    swing_low = float(df["Low"].tail(20).min())
                    swing_high = float(df["High"].tail(20).max())
                    tpsl = calculate_dynamic_tp_sl(
                        breakout_price=latest_close,
                        pattern_height=live_pattern_res.get("pattern_height", latest_atr * 2),
                        swing_low=swing_low,
                        atr_14=latest_atr,
                        swing_high=swing_high,
                        signal_type=comp_sig["signal_type"],
                        direction=comp_sig["direction"],
                        win_rate_pct=float(comp_sig.get("confidence", 58)),
                        adx_val=float(comp_sig.get("regime_context", {}).get("adx_14", 22.0)),
                        df=df,
                        fib_data=fib_data,
                        current_price=latest_close,
                    )

                    coin_name = DEFAULT_ASSETS.get(symbol, {}).get("name", symbol.replace("_USDT", ""))
                    enriched = dict(match)
                    enriched.update({
                        "symbol": symbol,
                        "display_symbol": symbol.replace("_", "/") if m_type == "spot" else symbol,
                        "name": coin_name,
                        "timeframe": tf,
                        "market_type": "spot" if m_type == "spot" else "future",
                        "pattern_name": live_pattern_res.get("pattern") or extracted_analysis["pattern_name"],
                        "chart_similarity_score": round(chart_sim, 4),
                        "analysis_similarity_score": round(analysis_sim, 4),
                        "match_score": combined,
                        "similarity_score": combined,
                        "analysis_match_reasons": match_reasons,
                        "live_analysis": {
                            "direction": comp_sig["direction"],
                            "signal_type": comp_sig["signal_type"],
                            "confidence": comp_sig.get("confidence", 55),
                            "rsi": latest_rsi,
                            "pattern": live_pattern_res.get("pattern", "Konsolidasi"),
                            "sfp_detected": live_pattern_res.get("sfp_detected", "NONE"),
                            "market_regime": comp_sig.get("regime_context", {}).get("market_regime", "TRANSITIONAL"),
                            "entry": tpsl.get("maker_limit_entry", latest_close),
                            "tp1": tpsl.get("tp1", tpsl.get("tp")),
                            "sl": tpsl.get("sl"),
                            "risk_reward": f"1:{tpsl.get('net_rr_after_mexc_fees', 2.0)}",
                        },
                    })
                    best_combined = combined
                    best_entry = enriched
            except Exception:
                continue

        return best_entry

    sem = asyncio.Semaphore(10)

    async def _bounded_eval(sym: str):
        async with sem:
            return await asyncio.to_thread(_evaluate_symbol, sym)

    raw_results = await asyncio.gather(*[_bounded_eval(sym) for sym in dynamic_symbols])
    matched = [r for r in raw_results if r is not None]
    matched.sort(key=lambda item: item["match_score"], reverse=True)

    return {
        "success": True,
        "image_persisted": False,
        "storage_notice": "Gambar diproses 100% di RAM dan sudah langsung dihapus dari memori server.",
        "market_type": "spot" if m_type == "spot" else "future",
        "timeframe": requested_tf,
        "scanned_coins_count": len(dynamic_symbols),
        "probe_values": img_result["probe_values"],
        "overlay_points": img_result["overlay_points"],
        "detected_roi": img_result["detected_roi"],
        "theme_detected": img_result["theme_detected"],
        "extraction_method": img_result["extraction_method"],
        "extracted_analysis": extracted_analysis,
        "ai_vision_insight": ai_vision_insight,
        "total": len(matched),
        "results": matched[: max(8, min(20, int(top_k or 12)))],
    }
