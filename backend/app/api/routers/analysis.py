from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
import asyncio
from app.core.config import settings
from app.core.signal_orchestrator import evaluate_unified_market_setup
from app.core.state_store import get_ledger_stats
from app.core.quantitative import calculate_atr, calculate_rsi, calculate_ema, _dec
from app.services.market_data import fetch_ohlcv, resolve_symbol
from app.services.dev_analytics import get_github_metrics
from app.services.ai_summarizer import (
    generate_ai_analysis,
    verify_ai_connection,
    fetch_remote_models,
    AI_PROVIDERS,
)

router = APIRouter(prefix="/analysis", tags=["Deep Analysis (3-Layer Quant & MEXC Derivatives)"])

CRYPTO_GITHUB_REPOS = {
    "BTC_USDT": "bitcoin/bitcoin",
    "ETH_USDT": "ethereum/go-ethereum",
    "SOL_USDT": "solana-labs/solana",
    "AVAX_USDT": "ava-labs/avalanchego",
    "BNB_USDT": "bnb-chain/bsc",
    "XRP_USDT": "XRPLF/rippled",
    "ADA_USDT": "IntersectMBO/cardano-node",
    "DOGE_USDT": "dogecoin/dogecoin",
    "NEAR_USDT": "near/nearcore",
    "LINK_USDT": "smartcontractkit/chainlink",
    "DOT_USDT": "paritytech/polkadot-sdk",
    "SUI_USDT": "MystenLabs/sui",
    "APT_USDT": "aptos-labs/aptos-core",
    "UNI_USDT": "Uniswap/v3-core",
    "AAVE_USDT": "aave/aave-v3-core",
    "ATOM_USDT": "cosmos/cosmos-sdk",
    "INJ_USDT": "InjectiveLabs/injective-Chain-Releases",
}


class AIKeyTestRequest(BaseModel):
    provider: str
    api_key: str
    model: Optional[str] = None
    base_url: Optional[str] = None


class FetchModelsRequest(BaseModel):
    provider: str
    api_key: Optional[str] = None
    base_url: Optional[str] = None


class AIQueryRequest(BaseModel):
    mode: str = "scalping"  # scalping, overview, swing, investing, scenarios, chat
    custom_prompt: Optional[str] = None
    provider: Optional[str] = None
    api_key: Optional[str] = None
    model: Optional[str] = None
    base_url: Optional[str] = None
    period: Optional[str] = "15m"
    market_type: Optional[str] = "future"


def _build_htf_technical_view(base_layer_1: dict, resolved_sym: str, market_type: str, target_tf: str) -> dict:
    """
    Fase 2.2: Menyediakan konteks teknikal HTF terpisah (4H untuk Swing, 1D untuk Investing)
    agar rencana Swing & Investing tidak memakai ATR/swing skala 15 menit!
    """
    # 1. Cek apakah timeframe target sudah ada di mtf_context yang ter-cache
    mtf = base_layer_1.get("mtf_context") or {}
    for frame in mtf.get("frames", []):
        if str(frame.get("timeframe", "")).lower() == target_tf:
            return {
                **base_layer_1,
                "htf_override_timeframe": target_tf.upper(),
                "atr": frame.get("atr", base_layer_1.get("atr")),
                "rsi": frame.get("rsi", base_layer_1.get("rsi")),
                "swing_high": frame.get("swing_high", base_layer_1.get("swing_high")),
                "swing_low": frame.get("swing_low", base_layer_1.get("swing_low")),
                "htf_trend_bias": frame.get("trend_bias", "NEUTRAL"),
            }

    # 2. Jika belum ada di mtf_context, tarik OHLCV target_tf (cached via fetch_ohlcv)
    try:
        htf_df = fetch_ohlcv(resolved_sym, interval=target_tf, limit=120, force_live=False, market_type=market_type)
        if htf_df is not None and len(htf_df) >= 20:
            h_s = htf_df.iloc[:-1] if len(htf_df) >= 25 else htf_df
            c_last = float(h_s["Close"].iloc[-1])
            dec = _dec(c_last)
            ema50 = float(calculate_ema(h_s["Close"], min(50, len(h_s))).iloc[-1])
            ema200 = float(calculate_ema(h_s["Close"], min(200, len(h_s))).iloc[-1])
            trend_bias = "BULLISH" if c_last > ema50 >= ema200 else ("BEARISH" if c_last < ema50 <= ema200 else "NEUTRAL")
            return {
                **base_layer_1,
                "htf_override_timeframe": target_tf.upper(),
                "atr": round(float(calculate_atr(h_s, 14).iloc[-1]), dec),
                "rsi": round(float(calculate_rsi(h_s["Close"], 14).iloc[-1]), 2),
                "swing_high": round(float(h_s["High"].tail(40).max()), dec),
                "swing_low": round(float(h_s["Low"].tail(40).min()), dec),
                "htf_trend_bias": trend_bias,
            }
    except Exception:
        pass
    return base_layer_1


@router.get("/ai/providers")
async def get_ai_providers():
    configured_providers = {
        "gemini": bool(settings.GEMINI_API_KEY),
        "openai": bool(settings.OPENAI_API_KEY),
        "deepseek": bool(settings.DEEPSEEK_API_KEY),
        "groq": bool(settings.GROQ_API_KEY),
        "custom": False,
    }
    return {
        "providers": AI_PROVIDERS,
        "default_provider": settings.DEFAULT_AI_PROVIDER,
        "default_model": settings.DEFAULT_AI_MODEL,
        "server_configured": configured_providers,
    }


@router.get("/ledger/stats")
async def get_signal_ledger_stats(
    symbol: Optional[str] = Query(None, description="Opsional: filter simbol (misal BTC_USDT)"),
):
    """Statistik evaluasi out-of-sample Signal Ledger (Win Rate, Avg PnL, Brier Score)."""
    sym = resolve_symbol(symbol, "futures") if symbol else None
    return await asyncio.to_thread(get_ledger_stats, sym)


@router.post("/ai/test-key")
async def test_ai_key(req: AIKeyTestRequest):
    result = await verify_ai_connection(
        provider=req.provider,
        api_key=req.api_key,
        model=req.model,
        base_url=req.base_url,
    )
    if result.get("success"):
        models_data = await fetch_remote_models(
            provider=req.provider,
            api_key=req.api_key,
            base_url=req.base_url,
        )
        result["available_models"] = models_data.get("models", [])
    return result


@router.post("/ai/models")
async def get_provider_models(req: FetchModelsRequest):
    result = await fetch_remote_models(
        provider=req.provider,
        api_key=req.api_key,
        base_url=req.base_url,
    )
    return result


@router.post("/{symbol}/ai-query")
async def query_ai_analysis(symbol: str, req: AIQueryRequest):
    """
    Sinkronisasi Snapshot AI & Grafik (Fase 1.2 & 4.2):
    Memakai `evaluate_unified_market_setup` (Single Source of Truth yang sama persis
    dengan GET /api/analysis/{symbol} dan Screener Stage 2).
    """
    m_type = "spot" if str(req.market_type or "future").lower().startswith("spot") else "futures"
    resolved_sym = resolve_symbol(symbol, "futures")
    eff_period = req.period or "15m"

    bundle = await asyncio.to_thread(
        evaluate_unified_market_setup,
        resolved_sym,
        timeframe=eff_period,
        market_type=m_type,
        use_cache=True,
    )
    if bundle is None:
        raise HTTPException(status_code=404, detail="Data time-series tidak ditemukan untuk simbol ini.")

    overview = bundle["overview"]
    mexc_derivatives = bundle["mexc_derivatives"]
    layer_1 = bundle["layer_1"]

    # Untuk mode swing / investing, berikan konteks teknikal 4H / 1D terpisah (Fase 2.2)
    tech_for_ai = layer_1
    if req.mode == "swing":
        tech_for_ai = await asyncio.to_thread(_build_htf_technical_view, layer_1, resolved_sym, m_type, "4h")
    elif req.mode == "investing":
        tech_for_ai = await asyncio.to_thread(_build_htf_technical_view, layer_1, resolved_sym, m_type, "1d")

    repo_target = CRYPTO_GITHUB_REPOS.get(resolved_sym, "bitcoin/bitcoin")
    dev_data = await get_github_metrics(repo_target)

    result = await generate_ai_analysis(
        mode=req.mode,
        asset_data=overview,
        technical_data=tech_for_ai,
        dev_data=dev_data,
        macro_data=mexc_derivatives,
        custom_prompt=req.custom_prompt,
        provider=req.provider,
        api_key=req.api_key,
        model=req.model,
        base_url=req.base_url,
    )
    # Lampirkan execution_snapshot identik agar parity mudah diverifikasi
    result["execution_snapshot"] = {
        "direction": bundle["tp_sl"].get("direction"),
        "entry": bundle["tp_sl"].get("maker_limit_entry"),
        "sl": bundle["tp_sl"].get("sl"),
        "tp1": bundle["tp_sl"].get("tp1"),
        "tp2": bundle["tp_sl"].get("tp2"),
        "trade_validity": bundle["tp_sl"].get("trade_validity"),
    }
    return result


@router.get("/{symbol}")
async def get_deep_analysis(
    symbol: str,
    period: str = Query("15m", description="MEXC Timeframe: 1s, 1m, 5m, 15m, 30m, 1h, 4h, 1d"),
    light: bool = Query(False, description="Mode ringan untuk sinkronisasi grafik real-time (tanpa panggil ulang AI/GitHub)"),
    market_type: str = Query("future", description="Market type: spot | future"),
):
    """
    ATRED v3.1 3-Layer Deep Quantitative & MEXC Derivatives Engine (Single Source of Truth):
      - Menggunakan `evaluate_unified_market_setup` untuk 0% split-brain antar terminal, AI, dan screener.
    """
    m_type = "spot" if str(market_type or "future").lower().startswith("spot") else "futures"
    resolved_sym = resolve_symbol(symbol, "futures")

    bundle = await asyncio.to_thread(
        evaluate_unified_market_setup,
        resolved_sym,
        timeframe=period,
        market_type=m_type,
        use_cache=True,
    )
    if bundle is None:
        raise HTTPException(status_code=404, detail="Data time-series tidak ditemukan untuk simbol ini.")

    df = bundle["df"]
    overview = bundle["overview"]
    data_status = bundle["data_status"]
    mexc_derivatives = bundle["mexc_derivatives"]
    pattern_res = bundle["pattern_res"]
    tp_sl = bundle["tp_sl"]
    forecast = bundle["forecast"]
    regime_context = bundle["regime_context"]
    layer_1 = dict(bundle["layer_1"])

    def _format_time_value(t):
        try:
            val = float(t)
            if val > 100000:
                return int(val)
        except Exception:
            pass
        return str(t)

    ohlcv_chart_data = []
    for _, row in df.iterrows():
        ohlcv_chart_data.append({
            "time": _format_time_value(row['Time']),
            "open": float(row['Open']),
            "high": float(row['High']),
            "low": float(row['Low']),
            "close": float(row['Close']),
            "volume": float(row['Volume']),
        })

    trendlines_data = {}
    if "trendlines" in pattern_res and "upper_line" in pattern_res["trendlines"]:
        tl = pattern_res["trendlines"]
        x_start_idx = min(tl["upper_line"][0]["x"], len(df) - 1)
        x_end_idx = min(tl["upper_line"][1]["x"], len(df) - 1)

        trendlines_data = {
            "upper_line": [
                {"time": _format_time_value(df['Time'].iloc[x_start_idx]), "price": tl["upper_line"][0]["price"]},
                {"time": _format_time_value(df['Time'].iloc[x_end_idx]), "price": tl["upper_line"][1]["price"]},
            ],
            "lower_line": [
                {"time": _format_time_value(df['Time'].iloc[x_start_idx]), "price": tl["lower_line"][0]["price"]},
                {"time": _format_time_value(df['Time'].iloc[x_end_idx]), "price": tl["lower_line"][1]["price"]},
            ],
        }

    liquidity_pools_timed = []
    for lp in pattern_res.get("liquidity_pool_targets", []):
        idx = min(max(0, int(lp.get("index", 0))), len(df) - 1)
        liquidity_pools_timed.append({
            **lp,
            "time": _format_time_value(df['Time'].iloc[idx]),
        })

    layer_1["trendlines"] = trendlines_data
    layer_1["liquidity_pool_targets"] = liquidity_pools_timed

    repo_target = CRYPTO_GITHUB_REPOS.get(resolved_sym, "bitcoin/bitcoin")
    if light:
        dev_data = None
        ai_summary = None
        scalping_analysis = None
        swing_analysis = None
        investing_analysis = None
        scenarios_analysis = None
    else:
        dev_data = await get_github_metrics(repo_target)

    layer_2_legacy = {
        "dev_metrics": dev_data,
        "mexc_derivatives": mexc_derivatives,
        "on_chain": {
            "whale_concentration": f"OBI {mexc_derivatives['obi_20_level']:+.2f} ({mexc_derivatives['obi_status']})",
            "liquidity_health": f"Max No-Slip: ${mexc_derivatives['max_zero_slippage_position_usdt']:,.0f} USDT",
            "liquidity_locked": f"Depth 5L: ${mexc_derivatives['top5_depth_usdt']:,.0f} USDT",
            "circulating_supply": mexc_derivatives["oi_regime"],
            "top_10_holders": f"Funding: {mexc_derivatives['funding_rate_pct']:+.4f}%",
            "is_estimated": False,
        },
    }

    if not light:
        # Data HTF terpisah 4H untuk Swing & 1D untuk Investing (Fase 2.2)
        swing_tech, invest_tech = await asyncio.gather(
            asyncio.to_thread(_build_htf_technical_view, layer_1, resolved_sym, m_type, "4h"),
            asyncio.to_thread(_build_htf_technical_view, layer_1, resolved_sym, m_type, "1d"),
        )
        ai_summary, scalping_analysis, swing_analysis, investing_analysis, scenarios_analysis = await asyncio.gather(
            generate_ai_analysis(mode="overview", asset_data=overview, technical_data=layer_1, dev_data=dev_data, macro_data=mexc_derivatives),
            generate_ai_analysis(mode="scalping", asset_data=overview, technical_data=layer_1, dev_data=dev_data, macro_data=mexc_derivatives),
            generate_ai_analysis(mode="swing", asset_data=overview, technical_data=swing_tech, dev_data=dev_data, macro_data=mexc_derivatives),
            generate_ai_analysis(mode="investing", asset_data=overview, technical_data=invest_tech, dev_data=dev_data, macro_data=mexc_derivatives),
            generate_ai_analysis(mode="scenarios", asset_data=overview, technical_data=layer_1, dev_data=dev_data, macro_data=mexc_derivatives),
        )

    return {
        "symbol": resolved_sym,
        "exchange": "MEXC_SPOT" if m_type == "spot" else "MEXC_FUTURES_USDT_M",
        "market_type": m_type,
        "timeframe": period,
        "data_integrity": {
            "status": data_status.get("status", "LIVE_OK"),
            "data_status": data_status.get("status", "LIVE_OK"),
            "data_age_ms": data_status.get("data_age_ms", 0),
            "is_tradable": data_status.get("is_tradable", True),
            "halt_reason": data_status.get("halt_reason"),
        },
        "regime_context": regime_context,
        "mtf_context": bundle["mtf_context"],
        "layer1_technical": layer_1,
        "layer2_mexc_derivatives": mexc_derivatives,
        "execution_plan": tp_sl,
        "forecast": forecast,
        # Backward-compatible keys for Frontend components
        "overview": overview,
        "data_status": data_status,
        "ohlcv": ohlcv_chart_data,
        "layer_1_technical": layer_1,
        "layer_2_dev_onchain": layer_2_legacy,
        "layer_3_macro": mexc_derivatives,
        "ai_summary": ai_summary,
        "ai_options": {
            "scalping": scalping_analysis,
            "swing": swing_analysis,
            "investing": investing_analysis,
            "scenarios": scenarios_analysis,
        },
    }
