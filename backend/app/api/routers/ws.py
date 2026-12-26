from fastapi import APIRouter, WebSocket, WebSocketDisconnect
import asyncio
import json
import random
import threading
import time
from app.core.config import settings
from app.services.market_data import DEFAULT_ASSETS, fetch_live_quote, price_decimals, resolve_symbol

router = APIRouter(prefix="/ws", tags=["WebSocket"])


class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in list(self.active_connections):
            try:
                await connection.send_json(message)
            except Exception:
                self.disconnect(connection)


manager = ConnectionManager()

# Simpan harga live terakhir di level memori server (thread-safe)
_ws_price_lock = threading.RLock()
_last_known_prices = {}


def get_current_real_tick(symbol: str, force_fresh: bool = False, market_type: str = "futures") -> dict:
    """
    Mengambil data tick pasar riil MEXC USDT-M / Spot tanpa micro-tick buatan.
    Jika force_fresh=True, bypass cache bulk dan ambil harga terbaru langsung dari bursa.
    """
    norm_symbol = resolve_symbol(symbol, "futures")
    m_type = "spot" if str(market_type or "futures").lower().startswith("spot") else "futures"
    quote = fetch_live_quote(norm_symbol, force_fresh=force_fresh, market_type=m_type)
    base_price = float(quote.get("price") or 0.0)
    with _ws_price_lock:
        prev_known = _last_known_prices.get(norm_symbol, base_price)
        decimals = price_decimals(base_price)
        new_price = round(base_price, decimals)
        _last_known_prices[norm_symbol] = new_price

    direction = "up" if new_price > prev_known else ("down" if new_price < prev_known else "neutral")

    return {
        "type": "TICK",
        "symbol": norm_symbol,
        "market_type": m_type,
        "name": quote.get("name", norm_symbol),
        "asset_type": "crypto",
        "price": new_price,
        "lastPrice": new_price,
        "fairPrice": round(float(quote.get("fair_price") or new_price), decimals),
        "indexPrice": round(float(quote.get("index_price") or new_price), decimals),
        "fundingRate": float(quote.get("funding_rate") or 0.0),
        "openInterest": float(quote.get("open_interest") or 0.0),
        "derivatives_available": bool(quote.get("derivatives_available", False)),
        "spread_pct": float(quote.get("spread_pct") or 0.0),
        "change": quote.get("change", 0.0),
        "change_pct": quote.get("change_pct", 0.0),
        "direction": direction,
        "high_24h": quote.get("high_24h", new_price),
        "low_24h": quote.get("low_24h", new_price),
        "volume": quote.get("volume", 0.0),
        "timestamp": time.time(),
        "last_updated": quote.get("last_updated"),
        "data_source": quote.get("data_source", "mexc_futures"),
        "data_status": quote.get("data_status", "LIVE_OK"),
        "is_tradable": quote.get("is_tradable", True),
        "data_age_ms": quote.get("data_age_ms", 0),
    }


@router.websocket("/ticks")
async def websocket_ticks(websocket: WebSocket):
    """
    WebSocket endpoint untuk real-time price tick streaming
    khusus Kripto MEXC USDT-M Perpetual & Spot (non-blocking asyncio).
    """
    await manager.connect(websocket)
    subscribed_symbol = websocket.query_params.get("symbol") or "BTC_USDT"
    subscribed_symbol = resolve_symbol(subscribed_symbol, "futures")
    subscribed_market_type = websocket.query_params.get("market_type") or "futures"

    try:
        symbols = list(DEFAULT_ASSETS.keys())[:10]

        async def _fetch_snap(sym: str):
            try:
                q = await asyncio.to_thread(fetch_live_quote, sym, False, subscribed_market_type)
                return sym, {
                    "price": q["price"],
                    "lastPrice": q.get("last_price", q["price"]),
                    "fairPrice": q.get("fair_price", q["price"]),
                    "indexPrice": q.get("index_price", q["price"]),
                    "fundingRate": q.get("funding_rate", 0.0),
                    "openInterest": q.get("open_interest", 0.0),
                    "spread_pct": q.get("spread_pct", 0.0),
                    "change": q.get("change", 0.0),
                    "change_pct": q["change_pct"],
                    "high_24h": q.get("high_24h"),
                    "low_24h": q.get("low_24h"),
                    "volume": q.get("volume"),
                    "last_updated": q.get("last_updated"),
                    "data_source": q.get("data_source", "mexc_futures"),
                    "data_status": q.get("data_status", "LIVE_OK"),
                    "is_tradable": q.get("is_tradable", True),
                    "timestamp": time.time(),
                }
            except Exception:
                return sym, None

        snap_pairs = await asyncio.gather(*[_fetch_snap(s) for s in symbols])
        initial_snapshot = {sym: payload for sym, payload in snap_pairs if payload is not None}

        await websocket.send_json({
            "type": "CONNECTION_ESTABLISHED",
            "message": f"Connected to ATRED v3.0 MEXC Real-Time Stream ({settings.MEXC_WS_URL})",
            "exchange": "MEXC_SPOT" if str(subscribed_market_type).lower().startswith("spot") else "MEXC_USDT_M",
            "subscribed_symbol": subscribed_symbol,
            "snapshot": initial_snapshot,
        })

        index = 0
        alerted_symbols = {}
        priority_symbols = [
            "BTC_USDT", "ETH_USDT", "SOL_USDT", "BNB_USDT",
            "XRP_USDT", "DOGE_USDT", "SUI_USDT", "PEPE_USDT",
        ]
        all_syms = list(DEFAULT_ASSETS.keys())

        while True:
            # Cek apakah klien mengirimkan pesan SUBSCRIBE untuk simbol yang sedang dibuka di chart
            try:
                raw_msg = await asyncio.wait_for(websocket.receive_text(), timeout=0.05)
                if raw_msg:
                    msg_obj = json.loads(raw_msg)
                    if isinstance(msg_obj, dict):
                        if msg_obj.get("symbol"):
                            subscribed_symbol = resolve_symbol(str(msg_obj["symbol"]), "futures")
                        if msg_obj.get("market_type"):
                            subscribed_market_type = str(msg_obj["market_type"])
            except asyncio.TimeoutError:
                pass
            except WebSocketDisconnect:
                raise
            except Exception:
                pass

            # 1. Selalu kirim tick REAL-TIME (force_fresh=True) untuk simbol yang sedang dibuka user!
            active_tick = None
            if subscribed_symbol:
                try:
                    active_tick = await asyncio.to_thread(
                        get_current_real_tick, subscribed_symbol, True, subscribed_market_type
                    )
                    await websocket.send_json(active_tick)
                except WebSocketDisconnect:
                    raise
                except Exception:
                    pass

            # 2. Kirim juga 1 simbol rotasi untuk menyegarkan daftar di screener/navbar
            if random.random() < 0.6:
                symbol = random.choice(priority_symbols)
            else:
                symbol = all_syms[index % len(all_syms)]
            index += 1

            if symbol != subscribed_symbol or active_tick is None:
                tick_payload = await asyncio.to_thread(
                    get_current_real_tick, symbol, False, subscribed_market_type
                )
                await websocket.send_json(tick_payload)
            else:
                tick_payload = active_tick

            # Kirim alert HANYA jika terjadi pergerakan harian nyata yang signifikan (>= 4%)
            now_ts = time.time()
            chg_pct = abs(float(tick_payload.get("change_pct") or 0.0))
            if (
                tick_payload.get("is_tradable", True)
                and chg_pct >= 4.0
                and now_ts - alerted_symbols.get(symbol, 0) > 120
            ):
                alerted_symbols[symbol] = now_ts
                arah = "Bullish Surge" if tick_payload.get("change_pct", 0) > 0 else "Bearish Dump"
                await websocket.send_json({
                    "type": "ALERT",
                    "symbol": symbol,
                    "event": "MEXC_VOLATILITY_MOVE",
                    "message": (
                        f"{arah} ({tick_payload['change_pct']:+.2f}% 24h) pada {symbol} "
                        f"@ {tick_payload['price']} | Fair: {tick_payload['fairPrice']}"
                    ),
                    "score": min(96, int(70 + chg_pct * 2.5)),
                    "price": tick_payload["price"],
                    "fairPrice": tick_payload["fairPrice"],
                    "fundingRate": tick_payload["fundingRate"],
                    "data_source": tick_payload.get("data_source"),
                    "timestamp": now_ts,
                })

            await asyncio.sleep(0.75)

    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)
