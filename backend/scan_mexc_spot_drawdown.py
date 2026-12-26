"""
CLI Runner untuk Scanner MEXC Spot (50-90% dari Peak)
=====================================================
Cara Menjalankan:
  1. Uji 20 koin pertama (cepat):
     python scan_mexc_spot_drawdown.py --max-coins 20

  2. Jalankan untuk semua koin yang lolos filter likuiditas:
     python scan_mexc_spot_drawdown.py --max-coins 0

  3. Kustomisasi ambang volume, drawdown, atau timeframe (1d / 1w):
     python scan_mexc_spot_drawdown.py --min-vol 250000 --min-dd 50 --max-dd 90 --tf 1d
"""

import argparse
from app.services.spot_drawdown_scanner import (
    run_mexc_spot_drawdown_scan,
    DEFAULT_MIN_VOLUME_USDT,
    DEFAULT_MIN_DRAWDOWN_PCT,
    DEFAULT_MAX_DRAWDOWN_PCT,
    DEFAULT_TIMEFRAME,
)


def main():
    parser = argparse.ArgumentParser(
        description="MEXC Spot Scanner (50-90% Drawdown dari Peak Siklus)"
    )
    parser.add_argument(
        "--min-vol",
        type=float,
        default=DEFAULT_MIN_VOLUME_USDT,
        help="Minimum quoteVolume 24 jam dalam USDT (default: 100000)",
    )
    parser.add_argument(
        "--min-dd",
        type=float,
        default=DEFAULT_MIN_DRAWDOWN_PCT,
        help="Minimum drawdown persen dari peak close (default: 50)",
    )
    parser.add_argument(
        "--max-dd",
        type=float,
        default=DEFAULT_MAX_DRAWDOWN_PCT,
        help="Maksimum drawdown persen dari peak close (default: 90)",
    )
    parser.add_argument(
        "--tf",
        type=str,
        default=DEFAULT_TIMEFRAME,
        help="Timeframe siklus: 1d atau 1w (default: 1d)",
    )
    parser.add_argument(
        "--max-coins",
        type=int,
        default=20,
        help="Jumlah maksimum koin likuid yang dipindai (isi 0 untuk semua koin, default: 20)",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Abaikan cache candle dan ambil ulang semua dari server",
    )
    args = parser.parse_args()

    print("=" * 105)
    print(f" menjalankan MEXC Spot Drawdown Scanner ({args.min_dd:.0f}% - {args.max_dd:.0f}% dari Peak)")
    print(f" Filter Volume 24h >= ${args.min_vol:,.0f} USDT | Timeframe: {args.tf} | Max Coins: {args.max_coins or 'SEMUA'}")
    print("=" * 105)

    res = run_mexc_spot_drawdown_scan(
        min_volume_usdt=args.min_vol,
        min_drawdown_pct=args.min_dd,
        max_drawdown_pct=args.max_dd,
        timeframe=args.tf,
        max_coins_to_scan=args.max_coins,
        use_cache=not args.no_cache,
        force_refresh=args.no_cache,
    )

    stats = res.get("pipeline_stats", {})
    print(f"\n[Ringkasan Pipeline - Sumber: {res.get('data_source')} | Interval: {res.get('interval_resolved')}]")
    print(f"  Tahap 1 (Universe Valid USDT)   : {stats.get('stage1_universe_count', 0)} simbol")
    print(f"  Tahap 2 (Lolos Likuiditas 24h)  : {stats.get('stage2_liquid_count', 0)} simbol")
    print(f"  Tahap 3 (Koin Dipindai Candle)  : {stats.get('stage3_scanned_count', 0)} simbol (Cache hit: {stats.get('cache_hits', 0)})")
    print(f"  Dilewati (<60 Candle / Baru)    : {stats.get('skipped_too_new_count', 0)} simbol")
    print(f"  Lolos Drawdown {args.min_dd:.0f}-{args.max_dd:.0f}%        : {stats.get('matched_count', 0)} simbol")
    print(f"  Gagal / Error Request           : {stats.get('failed_count', 0)} simbol")
    print(f"  Waktu Eksekusi                  : {stats.get('elapsed_seconds', 0)} detik")

    if res.get("warning"):
        print(f"\n[!] PERINGATAN: {res['warning']}")

    items = res.get("items", [])
    if items:
        print("\n" + "-" * 125)
        header = (
            f"{'SIMBOL':<12} {'PEAK':>11} {'TGL PEAK':<11} {'HARGA SKRG':>11} "
            f"{'DRAWDOWN':>9} {'LOW':>11} {'TGL LOW':<11} {'REBOUND':>9} "
            f"{'UMUR':>6} {'TF':>4} {'VOL 24H':>13} {'RASIO VOL':>9} {'STATUS':<22}"
        )
        print(header)
        print("-" * 130)
        for it in items:
            print(
                f"{it['symbol']:<12} "
                f"{it['peak']:>11.5g} "
                f"{it['peak_date']:<11} "
                f"{it['current_price']:>11.5g} "
                f"-{it['drawdown_pct']:>7.2f}% "
                f"{it['low']:>11.5g} "
                f"{it['low_date']:<11} "
                f"+{it['rebound_pct']:>7.2f}% "
                f"{it['bottom_age_days']:>4}h "
                f"{it.get('timeframe', args.tf).upper():>4} "
                f"${it['volume_24h']:>12,.0f} "
                f"{it['volume_ratio']:>8.2f}x "
                f"{it['status']:<22}"
            )
        print("-" * 130)
    else:
        print("\nTidak ada koin yang masuk rentang kriteria saat ini.")

    if res.get("errors"):
        print(f"\nDetail Error ({len(res['errors'])} simbol):")
        for err in res["errors"][:10]:
            print(f"  - {err['symbol']}: {err['error']} (status={err.get('status_code')})")

    print(f"\n[CSV Tersimpan]: {res.get('csv_path')}")


if __name__ == "__main__":
    main()

