# RENCANA PERBAIKAN SISTEM ANALISIS KUANTITATIF ATRED

**Tanggal Penyusunan:** 27 Desember 2026\
**Referensi Audit:** `ANALISI KEKURANGAN.md`\
**Cakupan:** Backend FastAPI (`backend/app/core/`, `backend/app/services/`, `backend/app/api/routers/`), Layer Persistensi State/Cache, dan Integrasi Frontend (`AISummaryCard.jsx`).\
**Tujuan:** Meningkatkan ketajaman sinyal kuantitatif, menghilangkan inkonsistensi antar-panel (*split-brain*), memperbaiki validitas statistik, dan memastikan sistem memiliki *out-of-sample edge* yang terukur.

---

## 1. Prinsip Eksekusi (*Dependency-First*)

Perbaikan dijalankan secara bertahap berdasarkan urutan ketergantungan data:

1. **Integritas data & penyatuan mesin sinyal (Fase 1)** wajib diselesaikan terlebih dahulu sebelum mengubah bobot skor, pola, atau narasi AI.
2. Setiap fase memiliki **kriteria penerimaan (*Acceptance Criteria*)** yang dapat diuji secara otomatis sebelum lanjut ke fase berikutnya.

### Ringkasan Peta Jalan (4 Fase)

| Fase | Prioritas | Fokus Utama | Modul Target | Output Kunci |
| :--- | :---: | :--- | :--- | :--- |
| **Fase 1** | **P0** | Integritas Data & *Single Source of Truth* | `market_data.py`, `mexc_orderflow.py`, `signal_orchestrator.py` (baru), `forecast.py`, `analysis.py`, `screener.py` | 0% *split-brain*, data MEXC Spot & Orderflow asli aktif, *anti-repaint* seragam |
| **Fase 2** | **P0–P1** | Mode `WAIT`, Filter MTF & TP/SL Struktural | `quantitative.py`, `analysis.py` | Berhenti memaksa sinyal di pasar *chop*, konfirmasi HTF, SL bebas *stop-hunt* |
| **Fase 3** | **P1** | Presisi Pola Grafik & Validitas Statistik | `pattern_engine.py`, `similarity_engine.py`, `quantitative.py` | Bebas bias `Double Top`, DTW *shift-invariant*, Hurst bebas bias sampel kecil |
| **Fase 4** | **P2** | Kalibrasi Probabilitas, Backtest Jujur, AI & Keamanan | `quantitative.py`, `ai_summarizer.py`, `AISummaryCard.jsx`, DB/Cache | EV & Kelly berbasis probabilitas empiris, *Signal Ledger*, celah keamanan tertutup |

---

## 2. Fase 1: Fondasi Data Pasar & Penyatuan Mesin Sinyal (P0)

### 2.1. Perbaikan Data Feed & Mikrostruktur Layer 2

**Target File:** `backend/app/services/market_data.py`, `backend/app/services/mexc_orderflow.py`

1. **Aktifkan `MEXC_SPOT_BASE_URL` sebagai Sumber Primer Spot:**
   * Arahkan `fetch_ohlcv`, `fetch_live_quote`, dan `fetch_orderbook_depth` untuk memanggil `https://api.mexc.com/api/v3` terlebih dahulu ketika `market_type == "spot"`.
   * Jadikan `LIVE_CRYPTO_MIRROR_URL` (Binance) murni sebagai *secondary fallback* apabila endpoint MEXC gagal dan pasangan koin tersedia di Binance.
2. **Ganti *Global Blackout* 120 Detik dengan *Per-Endpoint Backoff*:**
   * Naikkan timeout MEXC Contract API dari `1.5s` menjadi `3.5s` menggunakan `httpx.AsyncClient` persisten (*connection pooling*).
   * Hapus mekanisme `_mexc_direct_unreachable_until = now_ts + 120.0` yang mematikan seluruh data Futures (OI, Funding, Fair Price) hanya karena satu kali timeout.
   * Ganti dengan *circuit breaker* per-endpoint berbasis *consecutive failures* (baru aktif setelah 3 kegagalan beruntun dengan *exponential backoff* `10s -> 20s -> 45s`).
3. **Standarisasi Satuan Volume:**
   * Normalisasi seluruh volume kline ke satuan seragam (**Quote Volume dalam USDT**) di lapisan `market_data.py` agar perhitungan *volume spike* dan perbandingan lintas sumber tidak bias oleh perbedaan satuan koin vs USDT.
4. **Hitung CVD Riil dari *Taker Buy Volume*:**
   * Ganti aproksimasi bentuk candle `(Close - Low) - (High - Close)` dengan *True Volume Delta* dari kolom `taker_buy_volume` pada payload kline v3:

     $$
     \text{Delta}_t = 2 \cdot V_{\text{taker\_buy}, t} - V_{\text{total}, t}
     $$

     $$
     \text{CVD}_t = \sum_{i=1}^{t} \text{Delta}_i
     $$
   * Memungkinkan sistem mendeteksi **absorpsi institusional sejati** (misalnya *market buy* agresif yang ditahan *limit sell* hingga candle ditutup merah).
5. **Tahan *Spoofing* pada OBI & Perbaiki `oi_change_4h_pct`:**
   * Terapkan *distance-weighted OBI* (pembobotan berdasarkan kedekatan level order terhadap *mid-price*) serta *EMA smoothing* lintas 3–5 snapshot terakhir untuk meredam *spoofing*.
   * Untuk `oi_change_4h_pct`, tarik endpoint historis Open Interest (`5m`/`15m`/`1h`) secara langsung atau simpan sampel OI ke **SQLite WAL / Redis** dengan *timestamp* terindeks (retensi minimal 24 jam, menggantikan antrean RAM 60 elemen).

### 2.2. Eliminasi *Split-Brain* dengan *Single Source of Truth*

**Target File:** `backend/app/core/signal_orchestrator.py` *(baru)*, `backend/app/core/forecast.py`, `backend/app/api/routers/analysis.py`, `backend/app/api/routers/screener.py`

1. **Buat Fungsi Orkestrator Terpusat `evaluate_unified_market_setup(...)`:**
   * Menjadi satu-satunya jalur kalkulasi arah, skor konfluensi, *regime*, Entry, SL, TP1, dan TP2 yang dipanggil bersama oleh:
     * `GET /api/analysis/{symbol}` (Quant Terminal)
     * `POST /api/analysis/{symbol}/ai-query` (AI Analyst)
     * `screener.py` Stage 2 (Opportunity Screener)
2. **Penegakan *Anti-Repaint* Seragam:**
   * Seluruh indikator, deteksi pola, rezim pasar, dan `forecast_next_move` wajib memproses **`df_struct = df.iloc[:-1]`** (candle yang sudah *closed*).
   * Candle berjalan (`df.iloc[-1]`) hanya digunakan untuk harga *live*, jarak harga ke zona entry, dan peringatan *early invalidation*.
3. **Batasi Otoritas `forecast_next_move` (`forecast.py`):**
   * Cabut hak `apply_forward_plan` untuk membalik (`override`) arah `direction` hasil Layer 1 + Layer 2.
   * Ubah perannya menjadi **Execution & Pullback Planner**:
     * Jika searah dengan Layer 1+2 $\rightarrow$ sempurnakan zona *pullback entry* dan proyeksi *Purple Zone*.
     * Jika berlawanan dengan Layer 1+2 $\rightarrow$ **jangan balik arah posisi**; turunkan status sinyal menjadi `CONFLICT / WAIT`.
4. **Persistensi State Histeresis:**
   * Pindahkan `_signal_persistence_cache` dari RAM lokal ke **Redis / SQLite WAL** agar konsisten di seluruh worker `uvicorn` dan tidak hilang saat server *restart*.
5. **Paritas *Two-Stage Screener* (`screener.py`):**
   * *Stage 1 (Fast Filter):* Saring likuiditas, volatilitas, dan skor awal untuk memilih Top 25–30 aset.
   * *Stage 2 (Full Parity):* Tarik data *orderflow* MEXC asli (hapus pemalsuan `obi_val` dari CVD) dan jalankan `evaluate_unified_market_setup` untuk Top 25 aset tersebut dengan cache 15–30 detik.

---

## 3. Fase 2: Mode `WAIT`, Filter MTF & Manajemen Risiko Struktural (P0–P1)

### 3.1. Implementasi Mode `NEUTRAL / WAIT (NO_TRADE)`

**Target File:** `backend/app/core/quantitative.py` (`determine_comprehensive_signal`)

* Hapus cabang `else` yang memaksa sinyal `LONG`/`SHORT` ketika skor berada di rentang netral (`-11 <= score <= +11`).
* Terapkan gerbang keputusan (*decision gate*) dengan histeresis:
  * **Aktivasi Sinyal Baru (`LONG` / `SHORT`):** Wajib memenuhi `|score| >= 22`, `alignment_pct >= 55%`, dan tidak diblokir oleh `btc_gate`.
  * **Pertahanan Sinyal Aktif (Histeresis):** Tetap aktif selama `|score| >= 14` untuk mencegah kedip (*whipsaw*).
  * **Filter Rezim `MEAN_REVERTING`:** Sinyal hanya valid jika harga berada di **kuartil luar** rentang ($\le 25\%$ dari Support untuk `LONG`, atau $\ge 75\%$ mendekati Resistance untuk `SHORT`). Di area tengah rentang ($30\%\text{--}70\%$), paksa status `NEUTRAL / WAIT_FOR_EDGE`.

### 3.2. Filter Konfirmasi Multi-Timeframe (MTF) Hierarkis

**Target File:** `backend/app/api/routers/analysis.py`, `backend/app/core/quantitative.py`

* Tarik struktur *Higher Timeframe* (di-cache 60–300 detik) sesuai pemetaan berikut:

| Timeframe Aktif (LTF) | Timeframe Konteks (HTF) | Parameter yang Diekstrak |
| :--- | :--- | :--- |
| `1m`, `5m` | `15m` & `1H` | Tren EMA 50/200 HTF & zona S/R HTF |
| `15m` | `1H` & `4H` | Tren EMA 50/200 HTF, *swing high/low* HTF, ruang gerak TP |
| `1H` | `4H` & `1D` | Struktur tren mayor & zona *Supply/Demand* besar |
| `4H` | `1D` & `1W` | Konteks tren makro aset |

* **Aturan Skor & Veto MTF:**
  * Bonus konfluensi `+10` hingga `+15` jika arah LTF searah tren HTF.
  * Penalti `-25` dan ubah status menjadi `WAIT_BREAKOUT_RETEST` jika sinyal `LONG` terbit saat jarak ke *Resistance* mayor HTF $< 0.8 \times \text{ATR}_{\text{LTF}}$ (atau `SHORT` tepat di atas *Support* mayor HTF).
* **Data Terpisah untuk Tab Swing & Investing:** Saat `get_deep_analysis` menyusun rencana **Swing Trading** dan **Investing**, tarik OHLCV `4H` dan `1D` terpisah—jangan menggunakan data `15m` dari chart aktif.

### 3.3. Reformasi Kalkulasi TP/SL Berbasis Struktur & Likuiditas

**Target File:** `backend/app/core/quantitative.py` (`calculate_dynamic_tp_sl`)

1. **Hapus *Hard-Cap* SL `1.95x ATR -> 1.60x ATR`:**
   * Tempatkan *Protected SL* di balik *swing low/high* struktural valid ditambah buffer likuiditas ($0.25\times\text{--}0.35\times \text{ATR}$).
   * Jika jarak `Entry` ke *Protected SL* terlalu lebar ($> 2.2\times \text{ATR}$ atau membuat `R:R` ke TP1 $< 1.35$), **jangan tarik SL masuk ke dalam area likuiditas**. Turunkan status menjadi **`WAIT_PULLBACK`** dan hitung `limit_entry` yang lebih dekat ke SL struktural hingga `R:R` minimal terpenuhi.
2. **Penempatan TP1 & TP2 Berbasis Hambatan Nyata:**
   * **TP1:** Cari hambatan terdekat searah posisi dari gabungan *Structural S/R* (LTF & HTF) serta *Strongest Ask/Bid Wall* dari `mexc_orderflow`, lalu tempatkan TP1 sedikit di depannya (*front-run* sebesar $0.15\times \text{ATR}$).
   * **TP2:** Aktifkan parameter `pattern_height` yang sebelumnya tidak terpakai. Hitung TP2 sebagai nilai paling konservatif antara proyeksi $\text{neckline} \pm 0.85 \times \text{pattern\_height}$, zona S/R HTF berikutnya, atau *Fibonacci Extension 1.618*.

---

## 4. Fase 3: Presisi Pola Grafik & Validitas Statistik (P1)

### 4.1. Perombakan `pattern_engine.py` & `calculate_trendlines`

**Target File:** `backend/app/services/pattern_engine.py`, `backend/app/core/quantitative.py`

1. **Validasi 4 Syarat *Double Top / Double Bottom*:**
   * **Tren Pendahulu:** Wajib ada pergerakan searah minimal $2.5\times \text{ATR}$ sebelum puncak/lembah pertama.
   * **Kedalaman *Neckline*:** Titik tengah (*neckline*) wajib berjarak minimal $\ge 1.8\times \text{ATR}$ dari kedua puncak/lembah.
   * **Status Bertingkat:** Pisahkan `FORMING` (belum menembus *neckline*, *confidence* maksimal 60%) dengan `CONFIRMED` (candle *closed* menembus *neckline* + volume $> 1.2\times$ rata-rata, *confidence* 80%+). Batalkan pola otomatis jika harga menembus puncak/lembah kedua.
   * **Anti-Timpa (*No Bearish Bias*):** Simpan seluruh kandidat pola dalam daftar beserta timestamp pivot terakhir, lalu pilih pola dengan **pivot terbaru dan skor validasi tertinggi** agar `Double Top` tidak lagi menimpa `Double Bottom` secara sistematis.
2. **Normalisasi Kemiringan (*Slope*) Berbasis ATR:**
   * Ganti ambang statis `0.0005` per bar dengan kemiringan skala-invarian:

     $$
     \text{Slope}_{\text{ATR}} = \frac{m}{\text{ATR}_{14}}
     $$
3. **Regresi *Trendline* pada Jendela Struktural Aktif:**
   * Batasi regresi *Huber/IRLS* di `calculate_trendlines` pada *lookback* adaptif (40–80 bar terakhir atau dari *major pivot* terakhir), bukan merentang paksa 240 bar lalu di-*clamp*.
4. **Filter Lokasi untuk Pola Candlestick:**
   * Berikan bobot skor pada *Hammer*, *Shooting Star*, dan *Engulfing* hanya jika terbentuk dalam radius $\le 0.5\times \text{ATR}$ dari zona S/R, *trendline*, atau pita luar Bollinger/Keltner.

### 4.2. Perbaikan Statistik `similarity_engine.py` & *Hurst Exponent*

**Target File:** `backend/app/services/similarity_engine.py`, `backend/app/core/quantitative.py`

1. **Perbaiki Bug Baseline DTW (`similarity_engine.py`):**
   * Normalisasi ulang setiap baris jendela kandidat `W_raw` secara lokal terhadap bar pertamanya agar selalu dimulai dari `0.0%` sebelum menghitung `_dtw_distance`:

     $$
     W_{\text{local}}[i, j] = \left(\frac{W_{\text{raw}}[i, j]}{W_{\text{raw}}[i, 0]} - 1\right) \times 100
     $$
2. **Perluas Jendela Historis untuk Uji Wilcoxon:**
   * Tingkatkan histori untuk *Similarity Engine* menjadi **minimal 600–1000 bar** (di-cache per simbol/timeframe).
   * Tetapkan batas minimum kemiripan (`min_similarity_score >= 0.70`); jika analog yang lolos $< 10$ segmen, tandai sebagai `INSUFFICIENT_ANALOGS`.
3. **Koreksi *Finite-Sample Bias* pada *Hurst Exponent*:**
   * Terapkan koreksi **Anis-Lloyd** untuk nilai ekspektasi $E[R/S]_n$ pada deret pendek (`N = 120..240`), atau gunakan **Detrended Fluctuation Analysis (DFA-1)**.
   * Klasifikasi rezim:
     * $H_{\text{adj}} > 0.57 \rightarrow \text{TRENDING}$
     * $0.43 \le H_{\text{adj}} \le 0.57 \rightarrow \text{RANDOM\_WALK / CHOP}$
     * $H_{\text{adj}} < 0.43 \rightarrow \text{MEAN\_REVERTING}$

---

## 5. Fase 4: Kalibrasi Probabilitas, Backtest Jujur, AI & Hardening (P2)

### 5.1. Eliminasi Ilusi `Net EV / Half-Kelly` & *Signal Ledger*

**Target File:** `backend/app/core/quantitative.py`, modul DB/Ledger baru

1. **Pisahkan Skor Kekuatan Sinyal dari Probabilitas Menang ($\hat{p}$):**
   * Hapus batas bawah `confidence = max(58, ...)`. Tampilkan `signal_strength` pada skala `0–100`.
   * Hitung probabilitas menang terkalibrasi $\hat{p}$ menggunakan **Bayesian Shrinkage** terhadap *prior* netral ($0.50$) dan *win-rate* empiris ($p_{\text{emp}}$ dari analog historis tervalidasi + *walk-forward backtest*):

     $$
     \hat{p} = \frac{n_0 \cdot 0.50 + n_{\text{emp}} \cdot p_{\text{emp}}}{n_0 + n_{\text{emp}}}
     $$
   * Masukkan biaya transaksi riil dan estimasi *slippage* orderbook ke rumus *Net EV*:

     $$
     \text{Net EV} = \hat{p} \cdot R_{\text{blended}} - (1 - \hat{p}) \cdot \text{Risk} - (\text{Fee}_{\text{RT}} + \text{Slippage}_{\text{OB}})
     $$

     Jika $\text{Net EV} \le 0$, paksa ukuran posisi `0%` (`NO_EDGE`).
2. **Backtest Paritas (*Zero Survivorship Bias*):**
   * Refactor `calculate_signal_summary_and_backtest` agar menguji **mesin sinyal inti ATRED yang sama persis** secara *rolling walk-forward*.
   * **Time-Stop Jujur:** Transaksi yang belum menyentuh TP maupun SL setelah $N$ bar ditutup paksa pada harga `Close` bar ke-$N$ (*mark-to-market*) dan tetap dihitung dalam `total_trades`.
   * ***Pessimistic Intrabar Tie-Breaking*****:** Jika dalam 1 candle *High* dan *Low* sama-sama menyentuh TP dan SL, catat sebagai **SL terkena terlebih dahulu**.
3. **Bangun *Signal Ledger* (Evaluasi *Out-of-Sample*):**
   * Buat tabel `signal_ledger` (SQLite/PostgreSQL) untuk mencatat setiap sinyal aktif beserta *background worker* yang mengevaluasi hasil nyatanya (`HIT_TP1`, `HIT_TP2`, `HIT_SL`, `EXPIRED`).
   * Setelah terkumpul 200–500 sinyal, kalibrasi bobot skor menggunakan *Platt Scaling* atau *Isotonic Regression*.

### 5.2. Sinkronisasi `ai_summarizer.py` & *Security Hardening*

**Target File:** `backend/app/services/ai_summarizer.py`, `backend/app/api/routers/analysis.py`, `frontend/.../AISummaryCard.jsx`

* **Template Prompt Dinamis Berdasarkan Arah:** Sesuaikan contoh JSON `scalping` secara kondisional (`SHORT`: `tp1 < entry < sl`; `NEUTRAL`: fokus pada level *trigger* aktivasi).
* **Pisahkan Variabel Derivatif dari Teks Makro:** Buat field terpisah `funding_summary`, `oi_regime_summary`, dan `obi_summary` agar tidak lagi menyuntikkan teks orderflow ke variabel `fed_rate` dan `cpi`.
* **Sinkronisasi Snapshot AI & Grafik:** Pastikan `POST /api/analysis/{symbol}/ai-query` membaca snapshot hasil orkestrator yang sama dengan `GET /api/analysis/{symbol}`.
* **Penutupan Celah Keamanan:**
  * Kirim kunci API Gemini melalui HTTP header `x-goog-api-key` (bukan query URL `?key=...`).
  * Terapkan *domain allowlist* ketat pada `Custom Base URL` untuk mencegah SSRF dan pastikan `.env` server key tidak pernah dikirim ke URL kustom pengguna.
  * Ganti `dangerouslySetInnerHTML` di `AISummaryCard.jsx` dengan `react-markdown` + sanitasi HTML ketat.
  * Batasi `CORSMiddleware(allow_origins=[...])` hanya ke origin frontend resmi.

---

## 6. Kerangka Verifikasi & KPI Target

Setiap fase wajib lulus pengujian otomatis berikut sebelum rilis ke produksi:

| Kategori Uji | Mekanisme Pengujian | Kriteria Lulus (*Acceptance Criteria*) |
| :--- | :--- | :--- |
| **Signal Parity Test** | Bandingkan output `Screener` Stage 2, `GET /{symbol}`, dan `POST /{symbol}/ai-query` pada timestamp sama | `direction`, `entry`, `sl`, `tp1`, `tp2` **100% identik** (0% *split-brain*) |
| **Anti-Repaint Test** | Jalankan mesin sinyal pada snapshot intra-candle $t$ vs $t + 5\text{s}$ pada candle berjalan yang sama | Arah & struktur sinyal tidak berubah hingga candle resmi *close* |
| **DTW Shift-Invariance** | Uji `_dtw_distance` pada kurva sintetis $P$ vs $P \times 1.8$ (naik $+80\%$) | Jarak DTW $= 0.0$ (bebas bias bar awal) |
| **Hurst Calibration Test** | Uji 1.000 simulasi *Geometric Brownian Motion* ($N=120$) | Rata-rata $H_{\text{adj}} \in [0.48, 0.52]$ dan rasio salah label `TRENDING` $< 10\%$ |
| **No-Trade Selectivity** | Backtest 90 hari pada 10 pasangan likuid (termasuk fase *sideways*) | Status `NEUTRAL / WAIT` muncul pada **40%–65%** total bar |
| **Out-of-Sample Edge** | Evaluasi *walk-forward* 90 hari (termasuk *fee* $0.04\%\text{--}0.10\%$ + *slippage* & *time-stop*) | *Profit Factor* $\ge 1.35$, *Max Drawdown* terkendali, *Brier Score* $< 0.23$ |