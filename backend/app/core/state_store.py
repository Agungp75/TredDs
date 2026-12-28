"""
ATRED v3.1 — Persistent SQLite WAL State & Signal Ledger Store
Menyimpan:
  1. oi_history         : Sampel Open Interest ber-timestamp (retensi >= 24 jam) untuk oi_change_4h_pct riil.
  2. signal_persistence : State histeresis sinyal aktif lintas worker & restart server.
  3. signal_ledger      : Jurnal sinyal out-of-sample (OPEN / HIT_TP1 / HIT_TP2 / HIT_SL / EXPIRED)
                          untuk evaluasi & kalibrasi probabilitas empiris (Brier Score, Win Rate).
"""
import json
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Optional

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_DEFAULT_DB_PATH = _BACKEND_DIR / "cache" / "atred_state.db"

_db_lock = threading.RLock()
_conn_cache: dict[str, sqlite3.Connection] = {}


def _get_db_path() -> str:
    env_path = os.getenv("ATRED_STATE_DB_PATH", "").strip()
    target = Path(env_path) if env_path else _DEFAULT_DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    return str(target)


def _get_conn() -> sqlite3.Connection:
    db_path = _get_db_path()
    with _db_lock:
        conn = _conn_cache.get(db_path)
        if conn is not None:
            return conn
        conn = sqlite3.connect(db_path, timeout=5.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=3000;")
        _init_schema(conn)
        _conn_cache[db_path] = conn
        return conn


def _init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS oi_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            ts REAL NOT NULL,
            price REAL NOT NULL,
            oi REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_oi_symbol_ts ON oi_history(symbol, ts);

        CREATE TABLE IF NOT EXISTS signal_persistence (
            cache_key TEXT PRIMARY KEY,
            payload_json TEXT NOT NULL,
            updated_at REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS signal_ledger (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            market_type TEXT NOT NULL,
            timeframe TEXT NOT NULL,
            direction TEXT NOT NULL,
            entry_price REAL NOT NULL,
            sl_price REAL NOT NULL,
            tp1_price REAL NOT NULL,
            tp2_price REAL NOT NULL,
            score INTEGER NOT NULL,
            signal_strength INTEGER NOT NULL,
            calibrated_prob REAL NOT NULL,
            net_ev_pct REAL NOT NULL,
            trade_validity TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'OPEN',
            created_at REAL NOT NULL,
            resolved_at REAL,
            exit_price REAL,
            pnl_pct REAL,
            meta_json TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_ledger_sym_status ON signal_ledger(symbol, market_type, status, created_at);
        """
    )
    conn.commit()


# ---------------------------------------------------------------------------
# 1. Open Interest History (24h+ Retention)
# ---------------------------------------------------------------------------
def record_oi_sample(
    symbol: str,
    price: float,
    oi: float,
    ts: Optional[float] = None,
    min_interval_sec: float = 15.0,
    retention_sec: float = 26.0 * 3600.0,
) -> None:
    if oi <= 0 or price <= 0:
        return
    now_ts = float(ts if ts is not None else time.time())
    with _db_lock:
        try:
            conn = _get_conn()
            row = conn.execute(
                "SELECT ts FROM oi_history WHERE symbol = ? ORDER BY ts DESC LIMIT 1",
                (symbol,),
            ).fetchone()
            if row is not None and (now_ts - float(row["ts"])) < min_interval_sec:
                return
            conn.execute(
                "INSERT INTO oi_history (symbol, ts, price, oi) VALUES (?, ?, ?, ?)",
                (symbol, now_ts, float(price), float(oi)),
            )
            cutoff = now_ts - retention_sec
            conn.execute("DELETE FROM oi_history WHERE symbol = ? AND ts < ?", (symbol, cutoff))
            conn.commit()
        except Exception:
            pass


def get_oi_reference(
    symbol: str,
    target_window_sec: float = 4.0 * 3600.0,
    now_ts: Optional[float] = None,
) -> Optional[dict]:
    """
    Mengambil sampel OI yang paling dekat dengan `now_ts - target_window_sec`
    (atau sampel paling tua yang tersedia dalam 24 jam terakhir bila riwayat < 4 jam).
    """
    now_val = float(now_ts if now_ts is not None else time.time())
    target_ts = now_val - target_window_sec
    with _db_lock:
        try:
            conn = _get_conn()
            # Cari sampel terbaru yang <= target_ts (tepat >= 4 jam lalu)
            row = conn.execute(
                "SELECT ts, price, oi FROM oi_history WHERE symbol = ? AND ts <= ? ORDER BY ts DESC LIMIT 1",
                (symbol, target_ts),
            ).fetchone()
            if row is None:
                # Belum ada riwayat 4 jam penuh -> ambil sampel paling awal yang tersedia
                row = conn.execute(
                    "SELECT ts, price, oi FROM oi_history WHERE symbol = ? ORDER BY ts ASC LIMIT 1",
                    (symbol,),
                ).fetchone()
            if row is None:
                return None
            ref_ts = float(row["ts"])
            return {
                "ts": ref_ts,
                "price": float(row["price"]),
                "oi": float(row["oi"]),
                "elapsed_minutes": round(max(0.0, (now_val - ref_ts) / 60.0), 1),
            }
        except Exception:
            return None


# ---------------------------------------------------------------------------
# 2. Persistent Hysteresis Signal Cache
# ---------------------------------------------------------------------------
def get_persisted_signal(cache_key: str, max_age_sec: float = 6.0 * 3600.0) -> Optional[dict]:
    now_ts = time.time()
    with _db_lock:
        try:
            conn = _get_conn()
            row = conn.execute(
                "SELECT payload_json, updated_at FROM signal_persistence WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            if row is None:
                return None
            if (now_ts - float(row["updated_at"])) > max_age_sec:
                return None
            return json.loads(row["payload_json"])
        except Exception:
            return None


def set_persisted_signal(cache_key: str, payload: dict) -> None:
    now_ts = time.time()
    with _db_lock:
        try:
            conn = _get_conn()
            conn.execute(
                """
                INSERT INTO signal_persistence (cache_key, payload_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (cache_key, json.dumps(payload, default=str), now_ts),
            )
            conn.commit()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# 3. Out-of-Sample Signal Ledger
# ---------------------------------------------------------------------------
def record_ledger_signal(
    symbol: str,
    market_type: str,
    timeframe: str,
    direction: str,
    entry_price: float,
    sl_price: float,
    tp1_price: float,
    tp2_price: float,
    score: int,
    signal_strength: int,
    calibrated_prob: float,
    net_ev_pct: float,
    trade_validity: str,
    meta: Optional[dict] = None,
    dedup_window_sec: float = 900.0,
) -> Optional[int]:
    """
    Mencatat sinyal aktif yang layak eksekusi (LONG/SHORT) ke signal_ledger
    dengan deduplikasi agar tidak membuat baris ganda untuk setup yang sama.
    """
    if direction not in ("LONG", "SHORT") or entry_price <= 0 or sl_price <= 0 or tp1_price <= 0:
        return None
    if trade_validity != "EXECUTABLE_HIGH_EDGE":
        return None

    now_ts = time.time()
    with _db_lock:
        try:
            conn = _get_conn()
            existing = conn.execute(
                """
                SELECT id, direction, created_at FROM signal_ledger
                WHERE symbol = ? AND market_type = ? AND timeframe = ? AND status = 'OPEN'
                ORDER BY created_at DESC LIMIT 1
                """,
                (symbol, market_type, timeframe),
            ).fetchone()
            if existing is not None:
                if existing["direction"] == direction and (now_ts - float(existing["created_at"])) < dedup_window_sec:
                    return int(existing["id"])
            cur = conn.execute(
                """
                INSERT INTO signal_ledger (
                    symbol, market_type, timeframe, direction,
                    entry_price, sl_price, tp1_price, tp2_price,
                    score, signal_strength, calibrated_prob, net_ev_pct,
                    trade_validity, status, created_at, meta_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?, ?)
                """,
                (
                    symbol,
                    market_type,
                    timeframe,
                    direction,
                    float(entry_price),
                    float(sl_price),
                    float(tp1_price),
                    float(tp2_price),
                    int(score),
                    int(signal_strength),
                    float(calibrated_prob),
                    float(net_ev_pct),
                    str(trade_validity),
                    now_ts,
                    json.dumps(meta or {}, default=str),
                ),
            )
            conn.commit()
            return int(cur.lastrowid)
        except Exception:
            return None


def evaluate_open_ledger_signals(
    symbol: str,
    market_type: str,
    current_high: float,
    current_low: float,
    current_close: float,
    now_ts: Optional[float] = None,
    max_age_sec: float = 24.0 * 3600.0,
) -> int:
    """
    Mengevaluasi sinyal OPEN terhadap pergerakan harga terbaru dengan
    pessimistic intrabar tie-breaking (bila SL & TP sama-sama tersentuh, SL dihitung dulu).
    """
    if current_close <= 0:
        return 0
    ts_now = float(now_ts if now_ts is not None else time.time())
    resolved_count = 0
    with _db_lock:
        try:
            conn = _get_conn()
            rows = conn.execute(
                """
                SELECT id, direction, entry_price, sl_price, tp1_price, tp2_price, created_at
                FROM signal_ledger
                WHERE symbol = ? AND market_type = ? AND status = 'OPEN'
                """,
                (symbol, market_type),
            ).fetchall()

            for r in rows:
                d = r["direction"]
                entry = float(r["entry_price"])
                sl = float(r["sl_price"])
                tp1 = float(r["tp1_price"])
                tp2 = float(r["tp2_price"])
                created = float(r["created_at"])

                if d == "LONG":
                    hit_sl = current_low <= sl
                    hit_tp2 = current_high >= tp2
                    hit_tp1 = current_high >= tp1
                else:
                    hit_sl = current_high >= sl
                    hit_tp2 = current_low <= tp2
                    hit_tp1 = current_low <= tp1

                new_status = None
                exit_p = None
                if hit_sl:
                    # Pessimistic tie-breaking: SL selalu menang bila kena dalam bar sama
                    new_status = "HIT_SL"
                    exit_p = sl
                elif hit_tp2:
                    new_status = "HIT_TP2"
                    exit_p = tp2
                elif hit_tp1:
                    new_status = "HIT_TP1"
                    exit_p = tp1
                elif (ts_now - created) >= max_age_sec:
                    new_status = "EXPIRED"
                    exit_p = current_close

                if new_status is not None and exit_p is not None and entry > 0:
                    pnl_pct = ((exit_p - entry) / entry * 100.0) if d == "LONG" else ((entry - exit_p) / entry * 100.0)
                    conn.execute(
                        """
                        UPDATE signal_ledger
                        SET status = ?, resolved_at = ?, exit_price = ?, pnl_pct = ?
                        WHERE id = ?
                        """,
                        (new_status, ts_now, float(exit_p), round(pnl_pct, 3), int(r["id"])),
                    )
                    resolved_count += 1
            if resolved_count > 0:
                conn.commit()
        except Exception:
            pass
    return resolved_count


def get_ledger_stats(symbol: Optional[str] = None, limit_recent: int = 20) -> dict:
    """Statistik evaluasi out-of-sample Signal Ledger (Win Rate, Avg PnL, Brier Score)."""
    with _db_lock:
        try:
            conn = _get_conn()
            if symbol:
                rows = conn.execute(
                    "SELECT * FROM signal_ledger WHERE symbol = ? ORDER BY created_at DESC LIMIT 500",
                    (symbol,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM signal_ledger ORDER BY created_at DESC LIMIT 500"
                ).fetchall()

            total = len(rows)
            open_cnt = 0
            wins = 0
            losses = 0
            pnls = []
            brier_terms = []
            recent = []

            for idx, r in enumerate(rows):
                st = r["status"]
                if st == "OPEN":
                    open_cnt += 1
                else:
                    pnl = float(r["pnl_pct"] or 0.0)
                    pnls.append(pnl)
                    is_win = 1.0 if (st in ("HIT_TP1", "HIT_TP2") or (st == "EXPIRED" and pnl > 0)) else 0.0
                    if is_win >= 0.5:
                        wins += 1
                    else:
                        losses += 1
                    p_hat = float(r["calibrated_prob"] or 0.5)
                    brier_terms.append((p_hat - is_win) ** 2)

                if idx < limit_recent:
                    recent.append({
                        "id": int(r["id"]),
                        "symbol": r["symbol"],
                        "market_type": r["market_type"],
                        "timeframe": r["timeframe"],
                        "direction": r["direction"],
                        "entry_price": float(r["entry_price"]),
                        "sl_price": float(r["sl_price"]),
                        "tp1_price": float(r["tp1_price"]),
                        "tp2_price": float(r["tp2_price"]),
                        "calibrated_prob": round(float(r["calibrated_prob"]), 3),
                        "net_ev_pct": round(float(r["net_ev_pct"]), 3),
                        "status": st,
                        "pnl_pct": round(float(r["pnl_pct"]), 3) if r["pnl_pct"] is not None else None,
                        "created_at": float(r["created_at"]),
                        "resolved_at": float(r["resolved_at"]) if r["resolved_at"] is not None else None,
                    })

            resolved = wins + losses
            win_rate = round((wins / resolved) * 100.0, 2) if resolved > 0 else None
            avg_pnl = round(sum(pnls) / len(pnls), 3) if pnls else 0.0
            brier = round(sum(brier_terms) / len(brier_terms), 4) if brier_terms else None

            return {
                "total_signals": total,
                "open_signals": open_cnt,
                "resolved_signals": resolved,
                "wins": wins,
                "losses": losses,
                "win_rate_pct": win_rate,
                "avg_pnl_pct": avg_pnl,
                "brier_score": brier,
                "recent": recent,
            }
        except Exception:
            return {
                "total_signals": 0,
                "open_signals": 0,
                "resolved_signals": 0,
                "wins": 0,
                "losses": 0,
                "win_rate_pct": None,
                "avg_pnl_pct": 0.0,
                "brier_score": None,
                "recent": [],
            }
