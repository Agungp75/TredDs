# DOKUMENTASI LENGKAP PROYEK ATRED (v3.1)

> **Versi Dokumen:** Diperbarui sesuai kondisi kode sumber aktual (`ATRED v3.1 — MEXC Crypto Quantitative & Derivatives Platform`)  
> **Berkas:** `abouttred.md`  
> **Tujuan:** Menjadi panduan dokumentasi yang mudah dipahami oleh developer baru, kontributor, maupun trader untuk memahami arsitektur sistem, alur data, dan fungsi **setiap file** di repositori ATRED — khususnya seluruh kode pada sisi **Backend (`backend/`)**.

---

## DAFTAR ISI

1. [Apa Itu ATRED? (Penjelasan Singkat & Non-Teknis)](#1-apa-itu-atred-penjelasan-singkat--non-teknis)
2. [Prinsip Arsitektur Utama Sistem](#2-prinsip-arsitektur-utama-sistem)
3. [Struktur Direktori Proyek Secara Menyeluruh](#3-struktur-direktori-proyek-secara-menyeluruh)
4. [Alur Kerja Sistem End-to-End (Dari Klik User hingga Hasil Analisa)](#4-alur-kerja-sistem-end-to-end-dari-klik-user-hingga-hasil-analisa)
5. [Dokumentasi Backend Terperinci — File per File](#5-dokumentasi-backend-terperinci--file-per-file)
   - [5.1. File Root Backend (`backend/`)](#51-file-root-backend-backend)
   - [5.2. Entry Point & Registrasi Router (`backend/app/` & `backend/app/api/`)](#52-entry-point--registrasi-router-backendapp--backendappapi)
   - [5.3. API Routers — Pintu Masuk Request (`backend/app/api/routers/`)](#53-api-routers--pintu-masuk-request-backendappapirouters)
   - [5.4. Core Engine — Otak Matematika & Orkestrasi (`backend/app/core/`)](#54-core-engine--otak-matematika--orkestrasi-backendappcore)
   - [5.5. Services Layer — Pengambil Data & Analisa Khusus (`backend/app/services/`)](#55-services-layer--pengambil-data--analisa-khusus-backendappservices)
   - [5.6. Direktori Penyimpanan Lokal (`backend/cache/` & `backend/exports/`)](#56-direktori-penyimpanan-lokal-backendcache--backendexports)
6. [Ringkasan Struktur Frontend (`frontend/src/`)](#6-ringkasan-struktur-frontend-frontendsrc)
7. [Daftar Lengkap Endpoint REST API & WebSocket](#7-daftar-lengkap-endpoint-rest-api--websocket)
8. [Cara Menjalankan Proyek & Pengujian](#8-cara-menjalankan-proyek--pengujian)
9. [Glosarium Istilah & Kontrak Data Penting](#9-glosarium-istilah--kontrak-data-penting)

---

## 1. APA ITU ATRED? (PENJELASAN SINGKAT & NON-TEKNIS)

**ATRED** (*Advanced Quantitative Trading & Predictive Intelligence Platform*) adalah aplikasi analisis pasar kripto (**100% Crypto — MEXC USDT-M Perpetual Futures & Spot**) yang membantu trader mengambil keputusan berbasis perhitungan matematika, data orderbook riil, dan statistik historis.

Secara sederhana, ATRED memiliki **5 kemampuan utama**:

1. **Market Screener Dua Tahap (`/screener`):**
   Memindai pasar kripto MEXC secara otomatis, menyaring koin paling aktif dan likuid, lalu memberi skor peluang (`0–100`), arah (`LONG` / `SHORT` / `NEUTRAL (WAIT)`), serta rencana *Entry, Stop Loss,* dan *Take Profit*.
2. **Terminal Analisa Mendalam 3-Layer (`/analysis/:symbol`):**
   Membedah satu koin secara lengkap melalui 3 lapisan:
   - **Layer 1 (Teknikal & Pola Chart):** Indikator (RSI, ATR, MACD, Bollinger Bands, Stochastic), garis tren tahan outlier, deteksi *Swing Failure Pattern (SFP)* / jebakan *stop-hunt*, filter rezim pasar (ADX + Hurst Exponent), filter kondisi Bitcoin (*BTC Gatekeeper*), dan proyeksi langkah berikutnya (*Forward Forecast*).
   - **Layer 2 (Orderflow & Derivatif MEXC):** Ketebalan antrean beli/jual Orderbook 20 level (*OBI*), tekanan beli/jual agresif (*True Taker CVD*), perubahan *Open Interest*, *Funding Rate*, serta batas ukuran modal maksimal agar tidak terkena *slippage*.
   - **Layer 3 (Kemiripan Historis / Fraktal):** Mencari pola grafik di masa lalu yang paling mirip dengan kondisi saat ini (menggunakan Euclidean, Pearson, dan *Dynamic Time Warping*), lalu menguji signifikansi statistiknya (*Wilcoxon / t-test*).
3. **Analis AI Multi-Provider + Guardrail:**
   Merangkum hasil hitungan matematis ke dalam bahasa yang mudah dibaca (mode *overview, scalping, swing, investing, scenarios, chat*). Mendukung Google Gemini, OpenAI, DeepSeek, Groq, maupun LLM lokal (Ollama/vLLM), dilengkapi proteksi keamanan anti-SSRF. **AI tidak pernah mengarang angka harga** — semua angka berasal dari mesin kuantitatif.
4. **Draw Pattern Search & Chart Image Search:**
   - **Draw Pattern Search (`/crypto`):** Trader bisa menggambar bentuk grafik dengan mouse di kanvas, lalu sistem mencari koin live yang sedang membentuk pola serupa.
   - **Chart Image Search (`/chart-image-search`):** Trader bisa mengunggah screenshot chart TradingView (diproses **100% di RAM dan langsung dihapus**, tidak pernah disimpan ke disk), lalu sistem mengekstrak kurva harga & anotasi garisnya untuk mencari koin dengan grafik + analisa yang mirip.
5. **MEXC Spot Drawdown Scanner (`/spot-scanner`):**
   Memindai koin pasar Spot yang sedang turun 50%–90% dari puncak siklusnya untuk mencari aset yang sedang membentuk dasar (*base formation*) atau mulai memantul, lengkap dengan fitur ekspor ke CSV.

---

## 2. PRINSIP ARSITEKTUR UTAMA SISTEM

Beberapa aturan penting yang tertanam di dalam kode ATRED v3.1:

| Prinsip | Penjelasan Sederhana | Lokasi Implementasi Utama |
| :--- | :--- | :--- |
| **Single Source of Truth (0% Split-Brain)** | Halaman Terminal Analisa, Analis AI, dan Screener Tahap 2 **wajib memakai satu jalur kalkulasi yang sama** sehingga arah sinyal, Entry, SL, dan TP tidak pernah bertentangan antar menu. | [signal_orchestrator.py](file:///d:/Atred/backend/app/core/signal_orchestrator.py) |
| **Anti-Repaint Seragam** | Semua indikator, pola, rezim, backtest, dan forecast dihitung dari **candle yang sudah tutup** (`df_struct = df.iloc[:-1]`). Candle yang sedang berjalan hanya dipakai untuk harga live dan peringatan dini. | [signal_orchestrator.py](file:///d:/Atred/backend/app/core/signal_orchestrator.py) |
| **Zero Synthetic Data Policy** | Jika koneksi ke bursa MEXC dan mirror-nya terputus, sistem **tidak pernah membuat harga palsu**. Sistem menyalakan *Circuit Breaker* `STALE_HALTED` dan memblokir sinyal trading. | [market_data.py](file:///d:/Atred/backend/app/services/market_data.py) |
| **Mode WAIT / Selektivitas** | Jika kondisi pasar sedang *choppy* / acak atau berdekatan dengan dinding Support/Resistance timeframe besar, sistem memilih status `NEUTRAL / WAIT` daripada memaksa entry. | [quantitative.py](file:///d:/Atred/backend/app/core/quantitative.py) |
| **Forecast Tidak Boleh Membalik Arah** | Mesin *Forward Forecast* tidak diizinkan membalik arah sinyal utama (`LONG` menjadi `SHORT` atau sebaliknya). Jika bertentangan, status diturunkan menjadi `CONFLICT_WAIT`. | [forecast.py](file:///d:/Atred/backend/app/core/forecast.py) |
| **Persistensi SQLite WAL** | Riwayat *Open Interest* 24 jam, state sinyal aktif (*hysteresis*), dan jurnal evaluasi sinyal (*Signal Ledger*) disimpan di SQLite mode WAL agar tahan restart server. | [state_store.py](file:///d:/Atred/backend/app/core/state_store.py) |

---

## 3. STRUKTUR DIREKTORI PROYEK SECARA MENYELURUH

```text
d:/Atred/
├── abouttred.md                        # Dokumentasi lengkap arsitektur & penjelasan file-per-file (file ini)
├── README.md                           # Ringkasan awal proyek
├── UI_UX_SPECIFICATION.md              # Panduan desain UI/UX
├── start_platform.bat                  # Skrip Windows 1-klik untuk menyalakan backend + frontend
│
├── backend/                            # Seluruh logika server, API, kuantitatif, dan pengolah data
│   ├── requirements.txt                # Daftar library Python yang dibutuhkan
│   ├── run_backend.py                  # Skrip utama untuk menyalakan server FastAPI (port 8000)
│   ├── scan_mexc_spot_drawdown.py      # Skrip CLI untuk menjalankan Spot Drawdown Scanner lewat terminal
│   ├── test_api.py                     # File pengujian (test) endpoint API (tidak dipakai saat server jalan)
│   ├── test_core.py                    # File pengujian fungsi inti kuantitatif
│   ├── test_mexc_feed.py               # File pengujian feed data MEXC & circuit breaker
│   ├── test_quant_v3.py                # File pengujian fitur Fase 2 & 3 (orderflow, regime, execution, similarity)
│   ├── test_quant_upgrades.py          # File pengujian regresi & acceptance test suite v3.1
│   ├── test_similarity.py              # File pengujian unit pipeline Historical Similarity
│   │
│   ├── cache/                          # Penyimpanan cache lokal otomatis
│   │   ├── atred_state.db              # Database SQLite WAL (OI history, signal persistence, signal ledger)
│   │   └── spot_scanner/               # Cache JSON candle harian/mingguan (*.json) untuk Spot Scanner
│   ├── exports/                        # Hasil ekspor CSV dari Spot Drawdown Scanner (scan_YYYY-MM-DD.csv)
│   │
│   └── app/
│       ├── main.py                     # Aplikasi utama FastAPI, CORS middleware, root & /health endpoint
│       ├── api/
│       │   ├── api_router.py           # Penggabung semua router API di bawah prefix /api
│       │   └── routers/                # Endpoint-endpoint REST & WebSocket berdasarkan fitur
│       │       ├── analysis.py         # Analisa mendalam 3-layer, AI query, test-key, dan ledger stats
│       │       ├── chart_image_search.py # Upload screenshot chart TradingView (100% RAM-only)
│       │       ├── crypto.py           # Daftar token utama & Draw-to-Search pattern scanner
│       │       ├── derivatives.py      # Data khusus Layer 2 (Orderflow, OI, Funding, L2 Orderbook)
│       │       ├── screener.py         # Two-Stage Screener, Correlation Matrix, & Catalyst Calendar
│       │       ├── similarity.py       # Layer 3 Historical Similarity (K=30 & Wilcoxon/t-test)
│       │       ├── spot_scanner.py     # Endpoint MEXC Spot Drawdown Scanner & unduh CSV
│       │       └── ws.py               # WebSocket real-time price tick & volatility alert
│       ├── core/                       # Otak inti aplikasi: konfigurasi, matematika, orkestrasi, state
│       │   ├── config.py               # Pengaturan env, URL bursa, ambang fee/EV/stale data
│       │   ├── forecast.py             # Forward Execution & Pullback Planner (6 fase pasar)
│       │   ├── quantitative.py         # Engine indikator, trendline, SFP, ADX/Hurst, BTC Gate, TP/SL
│       │   ├── signal_orchestrator.py  # Orkestrator tunggal (Single Source of Truth)
│       │   └── state_store.py          # Pengelola database SQLite WAL (OI, histeresis, ledger)
│       └── services/                   # Layanan pengambil data eksternal & pemroses domain spesifik
│           ├── ai_summarizer.py        # Integrasi AI multi-provider + SSRF guard + heuristic fallback
│           ├── chart_image_analyzer.py # Ekstraksi kurva & anotasi dari screenshot via OpenCV (RAM-only)
│           ├── dev_analytics.py        # Metrik aktivitas GitHub developer + fallback estimasi
│           ├── market_data.py          # Pengambil harga live & OHLCV (MEXC Contract/Spot + Mirror)
│           ├── mexc_orderflow.py       # Kalkulator OBI 20-level, True Taker CVD, OI Matrix, Slippage
│           ├── pattern_engine.py       # Detektor Double Bottom/Top, Triangle, Channel, & Candlestick
│           ├── similarity_engine.py    # Pencocokan pola historis (Euclidean, Pearson, DTW) & uji statistik
│           └── spot_drawdown_scanner.py # Pipeline 6 tahap scanner Spot drawdown 50–90% dari puncak
│
└── frontend/                           # Antarmuka web React + Vite + TailwindCSS + Lightweight Charts
    ├── package.json
    └── src/
        ├── App.jsx                     # Definisi rute halaman utama aplikasi
        ├── services/api.js             # Klien HTTP Axios & helper panggilan API ke backend
        ├── context/                    # State global (MarketContext WebSocket & AIContext)
        ├── pages/                      # Halaman utama (HomeOverview, HomeDashboard, CryptoDashboard, dll.)
        └── components/                 # Komponen UI (TradingViewChart, panel analisa, widget, modal)
```

---

## 4. ALUR KERJA SISTEM END-TO-END (DARI KLIK USER HINGGA HASIL ANALISA)

Diagram berikut menggambarkan perjalanan satu permintaan saat user membuka halaman analisa koin (misal `BTC_USDT` timeframe `15m`):

```mermaid
sequenceDiagram
    autonumber
    actor User as Trader (Browser)
    participant FE as Frontend (AssetDetail.jsx)
    participant API as Router (analysis.py)
    participant Orch as Signal Orchestrator (signal_orchestrator.py)
    participant Mkt as Market Data (market_data.py)
    participant OF as Orderflow (mexc_orderflow.py)
    participant Quant as Quant Engine (quantitative.py)
    participant Pat as Pattern Engine (pattern_engine.py)
    participant FC as Forecast Engine (forecast.py)
    participant DB as SQLite WAL (state_store.py)

    User->>FE: Buka /analysis/BTC_USDT?period=15m
    FE->>API: GET /api/analysis/BTC_USDT?period=15m
    API->>Orch: evaluate_unified_market_setup()
    Orch->>Mkt: fetch_ohlcv() & get_asset_overview()
    Mkt-->>Orch: DataFrame OHLCV + status integritas (LIVE_OK / SPOT_FALLBACK / STALE_HALTED)

    Note over Orch: Pisahkan candle closed (df_struct = df[:-1])<br/>agar hasil 100% Anti-Repaint

    Orch->>OF: analyze_mexc_derivatives(df_struct)
    OF->>DB: record_oi_sample() & get_oi_reference(4h)
    OF-->>Orch: OBI 20-level, CVD, OI Regime, Funding, Max Zero-Slippage

    Orch->>Quant: RSI, ATR, MACD, BB, Stoch, Fibonacci, MTF Context
    Orch->>Pat: detect_chart_patterns(df_struct)
    Pat-->>Orch: Pola Geometri, Trendlines, SFP, Candlestick
    Orch->>DB: Cek signal_persistence (histeresis) & update open ledger
    Orch->>Quant: determine_comprehensive_signal() (ADX+Hurst, BTC Gate, MTF)
    Orch->>Quant: calculate_dynamic_tp_sl() (Structural SL, TP1/TP2, Bayesian EV)
    Orch->>FC: forecast_next_move(df_struct)
    alt Forecast searah & override_plan aktif
        Orch->>FC: apply_forward_plan() (sempurnakan entry & target masa depan)
    else Forecast berlawanan arah Layer 1+2
        Orch->>FC: Turunkan status ke NEUTRAL (CONFLICT_WAIT)
    end

    Orch->>DB: Simpan signal_persistence & catat ke signal_ledger jika EXECUTABLE_HIGH_EDGE
    Orch-->>API: Bundel JSON terverifikasi lengkap
    API->>API: Tambahkan GitHub metrics & ringkasan AI (jika light=false)
    API-->>FE: Kirim JSON lengkap ke browser
    FE->>User: Tampilkan Chart TradingView, Garis Entry/SL/TP, & Panel Analisa
```

---

## 5. DOKUMENTASI BACKEND TERPERINCI — FILE PER FILE

Bagian ini menjelaskan seluruh file di dalam folder `backend/` satu per satu agar mudah dipelajari, dirawat, atau dimodifikasi.

---

### 5.1. File Root Backend (`backend/`)

#### 1. [`backend/requirements.txt`](file:///d:/Atred/backend/requirements.txt)
- **Fungsi:** Daftar dependensi library Python yang harus diinstal sebelum backend dijalankan (`pip install -r requirements.txt`).
- **Library utama di dalamnya:**
  - `fastapi`, `uvicorn`, `pydantic`, `python-multipart` — Web server API asinkron & parsing upload form/gambar.
  - `pandas`, `numpy`, `scipy` — Komputasi matriks, statistik (Wilcoxon/t-test), dan deteksi puncak (`find_peaks`).
  - `httpx`, `websockets` — Klien HTTP berkinerja tinggi (connection pooling) ke API MEXC & AI provider.
  - `opencv-python`, `pillow` — Pemrosesan gambar di RAM untuk fitur upload screenshot TradingView.
  - `python-dotenv`, `yfinance` — Pembacaan file `.env` dan library pendukung.

#### 2. [`backend/run_backend.py`](file:///d:/Atred/backend/run_backend.py)
- **Fungsi:** Pintu eksekusi utama untuk menjalankan server backend di lingkungan lokal.
- **Cara kerja:** Memanggil `uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)`. Dengan `reload=True`, server otomatis restart setiap kali ada perubahan file Python.

#### 3. [`backend/scan_mexc_spot_drawdown.py`](file:///d:/Atred/backend/scan_mexc_spot_drawdown.py)
- **Fungsi:** Skrip baris perintah (*CLI Runner*) untuk menjalankan pemindai koin Spot yang sedang turun 50%–90% dari puncak siklus tanpa harus membuka browser.
- **Cara kerja:** Menggunakan `argparse` untuk menerima opsi `--min-vol`, `--min-dd`, `--max-dd`, `--tf` (`1d`/`1w`), `--max-coins`, dan `--no-cache`, lalu memanggil `run_mexc_spot_drawdown_scan()` dari `app/services/spot_drawdown_scanner.py`, mencetak tabel hasil ke terminal, dan menyimpan laporan ke `backend/exports/scan_YYYY-MM-DD.csv`.

#### 4. File-File Pengujian (`backend/test_*.py`)
File berawalan `test_` adalah **skrip pengujian otomatis/manual** untuk memverifikasi keakuratan kode saat pengembangan. **File-file ini tidak ikut dijalankan oleh server `run_backend.py` saat aplikasi hidup**, namun penting untuk regresi dan pengecekan kualitas kode:
- [`backend/test_core.py`](file:///d:/Atred/backend/test_core.py): Menguji fungsi matematika dasar di `quantitative.py`, `pattern_engine.py`, `market_data.py`, dan `dev_analytics.py` (RSI, ATR, volume anomaly, deteksi pola, TP/SL Bullish & Bearish, serta Dev Score).
- [`backend/test_api.py`](file:///d:/Atred/backend/test_api.py): Menguji endpoint REST API menggunakan `FastAPI TestClient` (catatan: di dalamnya masih ada beberapa rute lama dari versi awal sebelum v3.0 seperti `/api/stocks/...` dan `/api/forex/...` selain rute aktif `/health`, `/api/screener`, `/api/crypto/tokens`, `/api/analysis/...`).
- [`backend/test_mexc_feed.py`](file:///d:/Atred/backend/test_mexc_feed.py): Menguji integrasi data MEXC Fase 1 — normalisasi simbol (`resolve_symbol`), daftar `DEFAULT_ASSETS`, `fetch_live_quote`, `fetch_ohlcv`, dan status circuit breaker (`LIVE_OK` vs `STALE_HALTED`).
- [`backend/test_quant_v3.py`](file:///d:/Atred/backend/test_quant_v3.py): Menguji modul Fase 2 & 3 — orderflow L2 (`analyze_mexc_derivatives`), regime + BTC Gate, execution plan (0% maker fee, Fair Price SL, Net EV, Half-Kelly), dan signifikansi statistik Layer 3 (`compute_statistical_significance`).
- [`backend/test_quant_upgrades.py`](file:///d:/Atred/backend/test_quant_upgrades.py): **Suite uji regresi & acceptance terlengkap (v3.1)** menggunakan SQLite sementara (`ATRED_STATE_DB_PATH`). Memverifikasi 6 KPI utama: DTW *shift-invariance*, kalibrasi Hurst pada 1.000 simulasi GBM, *signal parity* 0% split-brain antara Screener/Terminal/AI, *anti-repaint*, mode WAIT/konflik forecast, SL struktural, True Taker CVD, dan SSRF guard.
- [`backend/test_similarity.py`](file:///d:/Atred/backend/test_similarity.py): Unit test khusus pipeline `similarity_engine.py` (skor `_zscore_euclidean`, `_pearson_similarity`, `_dtw_distance`, multi-probe consensus, dan struktur *forward distribution*).

---

### 5.2. Entry Point & Registrasi Router (`backend/app/` & `backend/app/api/`)

#### 5. [`backend/app/main.py`](file:///d:/Atred/backend/app/main.py)
- **Fungsi:** Titik masuk utama aplikasi web **FastAPI**.
- **Isi utama:**
  - Menginisialisasi objek `app = FastAPI(...)` dengan judul dan deskripsi dari `settings`.
  - Memasang `CORSMiddleware` agar frontend Vite (`localhost:5173`, `3000`, `4173`, atau sesuai env `CORS_ORIGINS`) diizinkan mengakses backend.
  - Mendaftarkan `api_router` di bawah prefix `/api`.
  - Menyediakan endpoint `GET /` (informasi status API & daftar endpoint utama) dan `GET /health` (`{"status": "ok", "engine": "atred-mexc-quant-v3.0"}`).

#### 6. [`backend/app/api/api_router.py`](file:///d:/Atred/backend/app/api/api_router.py)
- **Fungsi:** Pusat penggabung (*aggregator*) seluruh sub-router fitur agar kode endpoint tetap rapi dan modular.
- **Router yang didaftarkan:** `crypto.router`, `screener.router`, `analysis.router`, `similarity.router`, `derivatives.router`, `ws.router`, `spot_scanner.router`, dan `chart_image_search.router`.

---

### 5.3. API Routers — Pintu Masuk Request (`backend/app/api/routers/`)

Setiap file di folder ini bertugas menerima permintaan HTTP/WebSocket dari frontend, memvalidasi parameter, menjalankan tugas berat di thread terpisah (`asyncio.to_thread`) agar event loop FastAPI tidak macet, lalu mengembalikan JSON.

#### 7. [`backend/app/api/routers/analysis.py`](file:///d:/Atred/backend/app/api/routers/analysis.py)
- **Fungsi:** Menangani halaman **3-Layer Deep Analysis**, pengelolaan penyedia AI, dan statistik performa sinyal.
- **Komponen & Endpoint penting:**
  - `GET /api/analysis/{symbol}`: Memanggil `evaluate_unified_market_setup()` (*Single Source of Truth*). Mendukung parameter `light=true` (untuk refresh chart cepat tanpa memanggil ulang AI & GitHub) dan `market_type` (`future` / `spot`). Mengonversi OHLCV, trendline, dan liquidity pool ke format siap-render TradingView chart, serta menjalankan 5 panggilan `generate_ai_analysis` (`overview`, `scalping`, `swing`, `investing`, `scenarios`) secara paralel saat `light=false`.
  - `_build_htf_technical_view()`: Menyediakan konteks timeframe lebih tinggi (`4h` untuk mode *Swing* dan `1d` untuk mode *Investing*) agar AI tidak salah memakai ATR 15 menit untuk rencana jangka menengah/panjang.
  - `POST /api/analysis/{symbol}/ai-query`: Mengambil bundel analisis yang sama persis dengan terminal, lalu mengirimkannya ke `generate_ai_analysis()` untuk menjawab query/mode spesifik trader beserta `execution_snapshot` untuk verifikasi parity.
  - `GET /api/analysis/ai/providers`, `POST /api/analysis/ai/test-key`, `POST /api/analysis/ai/models`: Menyediakan daftar provider AI, mengetes validitas API Key pengguna, dan mengambil daftar model dari server provider.
  - `GET /api/analysis/ledger/stats`: Mengembalikan statistik evaluasi out-of-sample dari SQLite Signal Ledger (Win Rate, Avg PnL, Brier Score).

#### 8. [`backend/app/api/routers/screener.py`](file:///d:/Atred/backend/app/api/routers/screener.py)
- **Fungsi:** Menangani **Two-Stage MEXC Screener**, Matriks Korelasi, dan Kalender Katalis Kripto.
- **Cara kerja & Endpoint:**
  - `GET /api/screener`:
    - **Stage 1 (`_select_stage1_funnel_candidates`):** Mengambil ratusan ticker MEXC, lalu menyaring menjadi ~24 kandidat teratas berdasarkan gabungan log-volume USDT, pergerakan harga 24 jam, dan anomalinya *funding rate* (selalu menyertakan 12 koin mayor utama seperti `BTC_USDT`, `ETH_USDT`, `SOL_USDT`, dll.).
    - **Stage 2 (`_process_asset`):** Memindai kandidat secara paralel memakai `ThreadPoolExecutor` dan memanggil `evaluate_unified_market_setup()` + `compute_similarity(..., summary_only=True)`, lalu menghitung **Opportunity Score (0–99)** dan filter tab strategi (`all`, `squeeze`, `sfp`, `high_ev`). Hasil di-cache 30 detik.
  - `GET /api/screener/correlation-matrix`: Menghitung matriks korelasi Pearson real-time antar 8 aset utama + status *Relative Strength* terhadap BTC (`BENCHMARK_INDEX`, `DECOUPLED_STRONG_LEADER`, `OUTPERFORMING_BTC`, `LAGGING_WEAK`, `BETA_FOLLOWER`). Di-cache 45 detik.
  - `GET /api/screener/catalyst-calendar`: Menghitung mundur waktu settlement Funding Rate MEXC 8-jaman (`00:00`, `08:00`, `16:00 UTC`) dan menampilkan jadwal katalis pasar harian/mingguan.

#### 9. [`backend/app/api/routers/crypto.py`](file:///d:/Atred/backend/app/api/routers/crypto.py)
- **Fungsi:** Menangani halaman **Crypto Explorer** dan fitur **Draw-to-Search Pattern Matching**.
- **Isi utama:**
  - `get_dynamic_top40_mexc_symbols()`: Mengambil 40 simbol kripto paling likuid di MEXC (mengutamakan `DASHBOARD_TOKENS` ditambah koin dengan volume 24 jam tertinggi).
  - `GET /api/crypto/tokens`: Mengambil ringkasan pasar 16 token utama lengkap dengan kategori (`l1`, `meme`, `ai`, `defi`), data spread/funding/OI, dan metrik GitHub developer.
  - `POST /api/crypto/pattern-search`: Menerima titik gambar tangan user (`points` minimal 3 titik), mengubahnya menjadi kurva 60 titik (`extract_probe_from_points`), mengklasifikasikan nama polanya (`classify_pattern_shape`), lalu memindai Top-40 koin MEXC pada timeframe `auto` (`15m`, `1h`, `4h`) atau timeframe manual.

#### 10. [`backend/app/api/routers/derivatives.py`](file:///d:/Atred/backend/app/api/routers/derivatives.py)
- **Fungsi:** Endpoint khusus untuk mengambil data **Layer 2 (Derivatif & Orderflow MEXC)** secara terpisah.
- **Endpoint:**
  - `GET /api/derivatives/{symbol}`: Mengembalikan Funding Rate, OI Matrix, 20-Level OBI, CVD, deviasi Fair vs Last Price, dan kapasitas transaksi *Zero-Slippage*.
  - `GET /api/derivatives/{symbol}/orderbook`: Mengembalikan snapshot antrean Bids & Asks (5–50 level) untuk visualisasi kedalaman orderbook.

#### 11. [`backend/app/api/routers/similarity.py`](file:///d:/Atred/backend/app/api/routers/similarity.py)
- **Fungsi:** Endpoint khusus **Layer 3 (Historical Similarity Engine)**.
- **Endpoint:**
  - `GET /api/analysis/{symbol}/similarity`: Menarik hingga 800 candle historis, menjalankan `compute_similarity(..., top_k=30, min_separation=12)`, lalu mengembalikan daftar segmen analog historis, kurva distribusi forward return, dan kesimpulan statistik (`p_value`, `is_statistically_significant`, `win_rate_pct`, `recommendation`). Dilengkapi cache memori 60 detik.

#### 12. [`backend/app/api/routers/spot_scanner.py`](file:///d:/Atred/backend/app/api/routers/spot_scanner.py)
- **Fungsi:** Endpoint API untuk **MEXC Spot Drawdown Scanner (50–90% dari Peak)**.
- **Endpoint:**
  - `GET /api/spot-scanner`: Menjalankan pipeline 6 tahap `run_mexc_spot_drawdown_scan()` dengan filter `min_volume_usdt`, `min_drawdown_pct`, `max_drawdown_pct`, `timeframe` (`1d`/`1w`), `max_coins`, dan `force_refresh`.
  - `GET /api/spot-scanner/download-csv`: Mengunduh hasil scan dalam bentuk file CSV dari `backend/exports/` (default file terbaru).

#### 13. [`backend/app/api/routers/chart_image_search.py`](file:///d:/Atred/backend/app/api/routers/chart_image_search.py)
- **Fungsi:** Endpoint upload screenshot chart TradingView (**100% Ephemeral RAM-Only**).
- **Cara kerja (`POST /api/chart-image-search`):**
  - Menerima upload file gambar maksimal 10 MB (`png`, `jpg`, `jpeg`, `webp`, `bmp`), catatan opsional, koordinat crop opsional, dan API Key AI opsional.
  - Memanggil `analyze_tradingview_chart_image_in_memory()` untuk mengekstrak kurva harga dan anotasi analisa di memori.
  - Jika user menyertakan kunci AI multimodal (`gemini` / `openai`), menjalankan `_optional_ai_vision_enrich()`.
  - **Langsung menghapus bytes gambar dari RAM** (`raw_bytes = b""; del raw_bytes`) sebelum memindai Top-40 koin MEXC.
  - Menilai setiap koin dengan bobot gabungan: **60% kemiripan bentuk chart + 40% kemiripan hasil analisa teknikal**.

#### 14. [`backend/app/api/routers/ws.py`](file:///d:/Atred/backend/app/api/routers/ws.py)
- **Fungsi:** Layanan **WebSocket Real-Time Streaming** (`/api/ws/ticks`).
- **Cara kerja:**
  - Saat browser terhubung, server langsung mengirim `CONNECTION_ESTABLISHED` berisi snapshot awal 10 aset utama.
  - Klien dapat mengirim pesan JSON berisi `symbol` dan `market_type` agar server memprioritaskan `force_fresh=True` untuk koin yang sedang dibuka user di chart.
  - Setiap ~0.75 detik, `get_current_real_tick()` mengirim tick harga asli (`price`, `fairPrice`, `indexPrice`, `fundingRate`, `openInterest`, `data_status`, `is_tradable`) tanpa tick buatan.
  - Jika perubahan 24 jam $\ge 4\%$ dan aset valid (`is_tradable=True`), server otomatis memancarkan event `ALERT` (`MEXC_VOLATILITY_MOVE`) dengan cooldown 120 detik per simbol.

---

### 5.4. Core Engine — Otak Matematika & Orkestrasi (`backend/app/core/`)

#### 15. [`backend/app/core/config.py`](file:///d:/Atred/backend/app/core/config.py)
- **Fungsi:** Pusat konfigurasi sistem berbasis `pydantic_settings.BaseSettings` (membaca file `.env` jika ada).
- **Konfigurasi utama yang disimpan:**
  - Identitas & CORS (`PROJECT_NAME`, `VERSION`, `API_V1_STR`, `BACKEND_CORS_ORIGINS`).
  - Endpoint Bursa: `MEXC_CONTRACT_BASE_URL`, `MEXC_SPOT_BASE_URL`, `LIVE_CRYPTO_MIRROR_URL`, `MEXC_WS_URL`.
  - Parameter Eksekusi & Keamanan: `MEXC_MAKER_FEE_PCT` (`0.00%`), `MEXC_TAKER_FEE_PCT` (`0.02%`), `STALE_DATA_THRESHOLD_SECONDS` (`60` detik), `MAX_FAIR_LAST_DEVIATION_PCT` (`0.25%`), `MIN_NET_EV_PCT` (`0.15%`), `MIN_NET_RR` (`1.50`).
  - Kunci API Opsional: `OPENAI_API_KEY`, `GEMINI_API_KEY`, `DEEPSEEK_API_KEY`, `GROQ_API_KEY`, `DEFAULT_AI_PROVIDER`, `DEFAULT_AI_MODEL`, `GITHUB_TOKEN`.

#### 16. [`backend/app/core/signal_orchestrator.py`](file:///d:/Atred/backend/app/core/signal_orchestrator.py)
- **Fungsi:** **Orkestrator Tunggal (Single Source of Truth)** yang menyatukan seluruh modul analisa agar hasil di Screener, Quant Terminal, dan AI Analyst selalu identik 100%.
- **Alur 15 langkah dalam `evaluate_unified_market_setup()`:**
  1. Menarik data OHLCV (`fetch_ohlcv`) dan ringkasan harga live (`get_asset_overview`), lalu menyinkronkan harga live hanya ke candle terakhir yang sedang berjalan.
  2. Membentuk `df_struct = df.iloc[:-1]` (**Anti-Repaint**) sehingga seluruh indikator, pola, backtest, dan forecast hanya melihat candle yang sudah sah tutup.
  3. Menghitung Layer 2 (`analyze_mexc_derivatives`) pada `df_struct`.
  4. Menghitung RSI, ATR, MACD, Bollinger Bands, Volume Anomaly, Pola Chart, Stochastic, dan Fibonacci.
  5. Menganalisis konteks *Multi-Timeframe* (`analyze_mtf_context`).
  6. Mengevaluasi *Signal Ledger* terbuka & membaca state histeresis dari SQLite (`get_persisted_signal`).
  7. Menentukan arah sinyal komprehensif (`determine_comprehensive_signal`).
  8. Menghitung zona target S/R (`calculate_target_zones`) sebelum penentuan TP1/TP2.
  9. Menjalankan pra-backtest walk-forward + menggabungkannya dengan analog Layer 3 untuk kalibrasi probabilitas empiris (*Bayesian Shrinkage*).
  10. Menyusun rencana eksekusi Entry, Protected SL, TP1/TP2, Net EV, dan Half-Kelly (`calculate_dynamic_tp_sl`).
  11. Menjalankan `forecast_next_move()` dan `apply_forward_plan()` (menghaluskan entry/target jika searah, atau menurunkan ke `CONFLICT_WAIT` jika berlawanan).
  12. Menambahkan peringatan dini (`early_invalidation_warning`) jika pergerakan live intra-candle menyentuh SL.
  13. Menegakkan *Circuit Breaker* (`HALTED_DATA_STALE` / `BLOCKED_BY_BTC_DUMP`).
  14. Menyimpan state histeresis dan mencatat sinyal `EXECUTABLE_HIGH_EDGE` ke `signal_ledger`.
  15. Mengembalikan bundel data lengkap beserta cache singkat 5 detik (`_unified_snapshot_cache`).

#### 17. [`backend/app/core/quantitative.py`](file:///d:/Atred/backend/app/core/quantitative.py)
- **Fungsi:** Jantung komputasi teknikal kuantitatif ATRED (2.556 baris kode, murni `numpy` / `pandas` / `scipy`).
- **Kelompok fungsi utama di dalamnya:**
  - **Indikator Klasik & Utilitas:** `calculate_sma`, `calculate_ema`, `calculate_rsi` (Wilder smoothing), `calculate_atr`, `calculate_macd`, `calculate_bollinger_bands`, `calculate_stochastic` & `analyze_stochastic` (14, 3, 3), `check_volume_anomaly`, dan `_dec` (penentu jumlah angka desimal dinamis).
  - **Trendline Tahan Outlier (`detect_pivots`, `_robust_line_fit`, `calculate_trendlines`):** Mendeteksi pivot dengan `scipy.signal.find_peaks`, lalu membuang outlier ekor panjang (*flash spike*) yang menyimpang $> 1.8 \times \text{ATR}$ dengan regresi iteratif agar garis tren tidak miring karena manipulasi sumbu.
  - **Stop-Hunt Detector (`detect_sfp_stop_hunt`):** Mendeteksi *Swing Failure Pattern* ketika harga menyapu likuiditas di bawah Swing Low / di atas Swing High lalu ditutup kembali di dalam rentang disertai ekor panjang dan lonjakan volume.
  - **Detektor Rezim Pasar (`calculate_adx`, `calculate_hurst_exponent`, `detect_market_regime`):** Menggabungkan ADX(14) dan Hurst Exponent (dengan koreksi ekspektasi Anis-Lloyd) untuk mengklasifikasikan pasar ke `TRENDING`, `MEAN_REVERTING`, atau `TRANSITIONAL`, serta menyesuaikan bobot tren vs osilator (mematikan sinyal *counter-trend* osilator saat tren kuat).
  - **Filter Makro & Multi-Timeframe (`check_btc_gate`, `analyze_mtf_context`):**
    - `check_btc_gate()`: Memblokir sinyal `LONG` pada altcoin saat `BTC_USDT` sedang dump tajam, kecuali altcoin tersebut terbukti *decoupled leader* ($\text{RS}_{\text{Alt/BTC}} > +2.0\%$).
    - `analyze_mtf_context()`: Memeriksa tren & dinding S/R pada timeframe lebih tinggi (misal `1h`/`4h` untuk chart `15m`) dan memberi veto `WAIT_BREAKOUT_RETEST` jika harga menabrak dinding HTF ($< 0.8 \times \text{ATR}$).
  - **Target & Backtest (`calculate_fibonacci`, `calculate_target_zones`, `calculate_signal_summary_and_backtest`, `build_confluence`):** Menghitung level retracement/extension Fibonacci, klaster S/R, ringkasan konfluensi, dan *walk-forward backtest*.
  - **Gerbang Keputusan & Eksekusi (`determine_comprehensive_signal`, `_detect_signal_circles`, `calculate_dynamic_tp_sl`):**
    - Memisahkan skor sinyal objektif (`signal_strength`) dan mengaktifkan mode `NEUTRAL / WAIT` bila syarat konfluensi tidak terpenuhi atau harga berada di area tengah rezim *mean-reverting*.
    - Menempatkan Protected SL berbasis struktur swing + buffer $0.30 \times \text{ATR}$ (tanpa hard-cap sempit; jika SL terlalu jauh akan dialihkan ke `WAIT_PULLBACK` dengan limit entry lebih dekat ke SL).
    - Mengkalibrasi peluang menang lewat *Bayesian Shrinkage*, menghitung biaya fee MEXC + estimasi slippage orderbook riil, Net EV, Net R:R, dan ukuran posisi Half-Kelly.

#### 18. [`backend/app/core/forecast.py`](file:///d:/Atred/backend/app/core/forecast.py)
- **Fungsi:** Mesin prediksi langkah berikutnya & perencana pullback maju (*Forward Execution & Pullback Planner*, 827 baris).
- **Cara kerja:**
  - **Mencegah Sinyal Basi (*Stale Signal*):** Jika sebuah koin baru saja melonjak/jatuh tajam, engine lama sering menyuruh masuk di harga yang sudah lewat atau TP yang sudah tersentuh. `forecast_next_move()` mengevaluasi leg impulse 40 bar terakhir, skor kejenuhan (*exhaustion*: jarak EMA20, RSI, Stoch, klimaks volume, *rejection wick*, divergensi), dan base-rate historis koin tersebut (`_historical_exhaustion_stats`).
  - **Mengklasifikasikan 6 Fase Pasar:** `EXHAUSTION_AFTER_PUMP`, `EXHAUSTION_AFTER_DUMP`, `MOMENTUM_CONTINUATION_UP`, `MOMENTUM_CONTINUATION_DOWN`, `CONSOLIDATION_AFTER_IMPULSE`, dan `PULLBACK_AT_ZONE`, lengkap dengan Skenario Utama vs Alternatif beserta proyeksi koordinat ke depan (untuk area ungu di frontend).
  - **Otoritas Dibatasi (`apply_forward_plan`):** Tidak boleh membalik arah sinyal Layer 1+2. Jika rencana forward searah dengan Layer 1+2, ia menyempurnakan zona limit pullback dan target ke depan; jika berlawanan arah, status diturunkan menjadi `NEUTRAL` dengan validitas `CONFLICT_WAIT`.

#### 19. [`backend/app/core/state_store.py`](file:///d:/Atred/backend/app/core/state_store.py)
- **Fungsi:** Lapisan penyimpanan persisten **SQLite mode WAL** (`backend/cache/atred_state.db` atau path `ATRED_STATE_DB_PATH`).
- **3 Tabel yang dikelola:**
  1. `oi_history`: Menyimpan sampel *Open Interest* ber-timestamp (retensi $\ge 26$ jam) agar perubahan OI 4 jam (`oi_change_4h_pct`) tetap akurat walau server di-restart.
  2. `signal_persistence`: Menyimpan arah & level SL/TP1/TP2 sinyal aktif (histeresis) agar sinyal tidak bolak-balik saat candle belum selesai.
  3. `signal_ledger`: Jurnal audit sinyal out-of-sample (`OPEN`, `HIT_TP1`, `HIT_TP2`, `HIT_SL`, `EXPIRED`) dengan aturan evaluasi pesimistik (*pessimistic tie-breaking*: jika SL dan TP sama-sama tersentuh di satu candle, SL dihitung kena lebih dulu). Menyediakan metrik Win Rate, Avg PnL, dan Brier Score.

---

### 5.5. Services Layer — Pengambil Data & Analisa Khusus (`backend/app/services/`)

#### 20. [`backend/app/services/market_data.py`](file:///d:/Atred/backend/app/services/market_data.py)
- **Fungsi:** Pintu gerbang seluruh data harga pasar riil (quote, ticker 24 jam, dan candle OHLCV) dengan kebijakan **Zero Synthetic Policy**.
- **Fitur utama:**
  - `DEFAULT_ASSETS`: Katalog 40 pasangan kripto utama MEXC.
  - `resolve_symbol()`: Menormalisasi simbol apa pun (mis. `BTC-USD`, `BTCUSDT`, `PEPE`) menjadi format standar Futures (`BTC_USDT`) atau Spot (`BTCUSDT`).
  - **Sumber Data Berjenjang:**
    - Mode Futures: Primer `MEXC Contract API v1` (`contract.mexc.com`) $\rightarrow$ fallback `Live Crypto Mirror` (`data-api.binance.vision`) yang ditandai jujur sebagai `SPOT_FALLBACK` (tidak mengarang OI/Funding).
    - Mode Spot: Primer `MEXC Spot API v3` (`api.mexc.com`) $\rightarrow$ fallback `Live Crypto Mirror`.
  - **Standardisasi Volume & Taker Delta (`_parse_v3_klines`, `fetch_ohlcv`):** Semua volume distandarisasi ke Quote Volume (USDT) dan menyertakan kolom `TakerBuyVol` bila tersedia.
  - **Per-Endpoint Circuit Breaker & Backoff:** Jika endpoint mengalami 3 kegagalan beruntun, ia masuk cooldown bertingkat (`10s -> 20s -> 45s`) agar tidak membanjiri API yang sedang gangguan.
  - **Data Stale Circuit Breaker (`build_data_status`):** Menilai usia data (`STALE_DATA_THRESHOLD_SECONDS = 60s` untuk TF rendah) dan deviasi Fair vs Last Price (`> 0.25%`). Jika tidak aman, `is_tradable = False` dan status `STALE_HALTED`.

#### 21. [`backend/app/services/mexc_orderflow.py`](file:///d:/Atred/backend/app/services/mexc_orderflow.py)
- **Fungsi:** Engine **Layer 2 — Mikrostruktur Orderbook & Derivatif MEXC**.
- **Komponen utama:**
  - `fetch_orderbook_depth()` & `compute_orderbook_metrics()`: Mengambil kedalaman Orderbook L2 20 level, menghitung **OBI 20-level tahan spoofing** (berbobot jarak harga ke mid-price + dihaluskan EMA lintas 3–5 snapshot terakhir), mengidentifikasi dinding beli/jual terkuat (`strongest_bid_wall` / `strongest_ask_wall`), menghitung `max_zero_slippage_position_usdt` ($20\%$ dari rata-rata depth 5 level teratas), dan estimasi persentase slippage riil.
  - `compute_cvd_metrics()`: Menghitung *Cumulative Volume Delta* secara primer memakai **True Taker Delta** ($2 \times \text{TakerBuyVol} - \text{TotalVol}$), atau fallback aproksimasi rentang candle jika `TakerBuyVol` tidak tersedia, sekaligus mendeteksi divergensi absorpsi limit buy/sell.
  - `compute_oi_and_funding_regime()`: Mencatat OI ke `state_store.py` dan mengelompokkan pasar ke 4 kuadran (`NEW_LONG_BUILDUP`, `SHORT_COVERING_RALLY`, `NEW_SHORT_BUILDUP`, `LONG_CAPITULATION`) serta risiko *squeeze* dari Funding Rate.
  - `analyze_mexc_derivatives()`: Menggabungkan seluruh metrik Layer 2 menjadi skor arah (`-100` s.d. `+100`) dan bias (`BULLISH` / `BEARISH` / `NEUTRAL`).

#### 22. [`backend/app/services/pattern_engine.py`](file:///d:/Atred/backend/app/services/pattern_engine.py)
- **Fungsi:** Detektor pola grafik geometris dan formasi candlestick.
- **Cara kerja:**
  - **Double Bottom (`_validate_double_bottom`) & Double Top (`_validate_double_top`):** Divalidasi dengan 4 syarat ketat (jarak & toleransi dua puncak/lembah, tren pendahulu $\ge 2.5 \times \text{ATR}$, kedalaman neckline $\ge 1.8 \times \text{ATR}$, dan auto-invalidation jika tembus). Kedua kandidat diadu objektif berdasarkan status konfirmasi, skor validasi, dan pivot terbaru (*anti-timpa*).
  - **Triangles & Channels (`detect_chart_patterns`):** Kemiringan garis tren dinormalisasi dengan ATR (`slope / ATR_14`) sehingga skalanya konsisten di timeframe `1m`, `15m`, `4h`, maupun `1d` (*Symmetrical, Ascending, Descending Triangle, Bull/Bear Flag, Horizontal Channel*).
  - **Candlestick Filter Lokasi (`detect_candlestick_patterns`):** Pola *Hammer, Shooting Star, Bullish/Bearish Engulfing,* dan *Doji* hanya diakui jika muncul dalam radius $\le 0.5 \times \text{ATR}$ dari level kunci (Swing S/R, pita Bollinger, atau Trendline).

#### 23. [`backend/app/services/similarity_engine.py`](file:///d:/Atred/backend/app/services/similarity_engine.py)
- **Fungsi:** Engine **Layer 3 — Historical Similarity & Pencarian Pola** (1.370 baris).
- **Kemampuan utama:**
  - `compute_similarity()`: Membandingkan pola harga terkini (*multi-probe*) dengan riwayat candle menggunakan 3 metode: **Z-Score Euclidean**, **Pearson Correlation**, dan **DTW (Dynamic Time Warping dengan Sakoe-Chiba band)**. Pembobotan fitur: Harga `0.65`, Volume `0.15`, Indikator `0.20`.
  - `compute_statistical_significance()`: Menjalankan uji *One-Sample t-test* dan *Wilcoxon Signed-Rank Test* dengan koreksi Bonferroni. Jika $p\text{-value} \ge 0.05$, kesimpulan otomatis dipaksa menjadi `NEUTRAL (NO STATISTICAL EDGE)`.
  - `extract_probe_from_points()`, `classify_pattern_shape()`, dan `match_current_market_pattern()`: Digunakan oleh fitur **Draw Pattern Search** dan **Chart Image Search** untuk mengubah goresan/kurva menjadi vektor 60 titik, memberi label bentuk pola, lalu mencocokkannya ke kondisi pasar kripto live saat ini.

#### 24. [`backend/app/services/spot_drawdown_scanner.py`](file:///d:/Atred/backend/app/services/spot_drawdown_scanner.py)
- **Fungsi:** Menjalankan pipeline 6 tahap **MEXC Spot Drawdown Scanner (50–90% dari Peak)** (818 baris).
- **6 Tahap Pipeline (`run_mexc_spot_drawdown_scan`):**
  1. Ambil daftar simbol Spot USDT yang aktif trading dari `/exchangeInfo`, buang stablecoin dan token leverage (`3L/3S/5L/5S/UP/DOWN/BULL/BEAR`).
  2. Filter likuiditas dari `/ticker/24hr` & `/ticker/price` (syarat default `quoteVolume >= 100.000 USDT`).
  3. Ambil candle (`1d` atau `1w`, limit `500`, lewati koin baru $< 60$ candle) dengan jeda `0.12s`, retry HTTP 429, dan cache JSON di `cache/spot_scanner/` (TTL 30 menit).
  4. Hitung `peak` (Close tertinggi), `peak_high` (pembanding anti-wick), `drawdown_pct`, `low` setelah peak, `rebound_pct`, `bottom_age_days`, dan rasio volume 7 hari vs 30 hari.
  5. Saring koin dengan drawdown 50–90% dan klasifikasikan statusnya: `Pembentukan dasar`, `Konsolidasi / Transisi`, `Sudah memantul`, atau `Jatuh bebas`.
  6. Urutkan hasil berdasarkan prioritas status lalu volume 24 jam, dan ekspor ke `exports/scan_YYYY-MM-DD.csv`.

#### 25. [`backend/app/services/chart_image_analyzer.py`](file:///d:/Atred/backend/app/services/chart_image_analyzer.py)
- **Fungsi:** Engine Computer Vision (**OpenCV + NumPy + SciPy**) untuk menganalisis screenshot chart TradingView **100% di RAM** (850 baris).
- **Cara kerja:**
  - `analyze_tradingview_chart_image_in_memory()`: Mendeteksi tema gelap/terang, memotong area panel grafik utama secara otomatis (`_auto_detect_chart_roi` — membuang toolbar, sumbu harga, dan sub-panel indikator bawah), mendeteksi kotak *Long/Short Position Tool* TradingView, membuang bar volume bawah, mengekstrak kurva harga menjadi 60 titik, serta mendeteksi garis trendline/S-R menggunakan `cv2.HoughLinesP`.
  - `_optional_ai_vision_enrich()`: Opsional memperkaya interpretasi pola jika user menyediakan API Key multimodal (Gemini/OpenAI).
  - `score_analysis_similarity()`: Menghitung skor kemiripan analisa (bias arah, tipe struktur, posisi RSI, posisi rentang harga, dan sinyal pola) antara gambar user dan koin live.

#### 26. [`backend/app/services/ai_summarizer.py`](file:///d:/Atred/backend/app/services/ai_summarizer.py)
- **Fungsi:** Penghubung ke layanan AI LLM eksternal/lokal dengan proteksi keamanan dan fallback deterministik (1.128 baris).
- **Fitur utama:**
  - Mendukung 5 tipe provider (`gemini`, `openai`, `deepseek`, `groq`, `custom`).
  - `_validate_base_url()` (**SSRF Guard**): Memastikan provider resmi hanya memakai HTTPS ke domain resmi; untuk `custom`, memblokir akses ke IP private/loopback/metadata cloud (kecuali port LLM lokal eksplisit `11434`, `1234`, `8080`).
  - `resolve_api_credentials()` (**Anti-Key-Exfiltration**): Memastikan API key server di `.env` **tidak pernah dikirim** ke `base_url` kustom milik pihak ketiga.
  - `generate_ai_analysis()` & `_generate_heuristic_fallback()`: Merakit prompt terstruktur berbasis angka asli dari Quantitative Engine (untuk mode `overview`, `scalping`, `swing`, `investing`, `scenarios`, `chat`). Jika tidak ada API Key atau provider gagal merespons, sistem otomatis menggunakan narasi heuristik lokal agar aplikasi tetap berjalan.

#### 27. [`backend/app/services/dev_analytics.py`](file:///d:/Atred/backend/app/services/dev_analytics.py)
- **Fungsi:** Mengukur skor aktivitas pengembangan repositori GitHub proyek kripto (`calculate_dev_score` skala 0–100 dari commits 30 hari, active contributors, dan merged PRs).
- **Catatan perilaku:** Jika `GITHUB_TOKEN` tersedia di `.env`, data ditarik langsung dari GitHub REST API (`is_estimated=False`); jika tidak ada atau API gagal, sistem menggunakan fallback heuristik deterministik berdasarkan nama repo dan menandainya secara jujur dengan `is_estimated=True`. Di-cache 1 jam.

---

### 5.6. Direktori Penyimpanan Lokal (`backend/cache/` & `backend/exports/`)

- **`backend/cache/atred_state.db`**: File database SQLite mode WAL yang dibuat dan dikelola otomatis oleh [state_store.py](file:///d:/Atred/backend/app/core/state_store.py).
- **`backend/cache/spot_scanner/*.json`**: Cache data candle 500 bar per simbol Spot (mis. `BTCUSDT_1d_500.json`) agar pemindaian ulang Spot Drawdown Scanner berlangsung cepat tanpa membebani API MEXC.
- **`backend/exports/scan_YYYY-MM-DD.csv`**: File laporan CSV harian hasil ekspor dari Spot Drawdown Scanner.

---

## 6. RINGKASAN STRUKTUR FRONTEND (`frontend/src/`)

Frontend dibangun dengan **React + Vite + TailwindCSS** dan terhubung ke backend melalui [api.js](file:///d:/Atred/frontend/src/services/api.js) serta WebSocket di `MarketContext.jsx`.

| Rute / Halaman | File Komponen | Fungsi Utama |
| :--- | :--- | :--- |
| `/` | `pages/HomeOverview.jsx` | Halaman beranda ringkasan platform & navigasi cepat ke seluruh fitur |
| `/screener` | `pages/HomeDashboard.jsx` | Market Screener 2-tahap (`ScreenerTable.jsx`), filter strategi (`All`, `Squeeze`, `SFP`, `High EV`), serta widget korelasi & kalender katalis |
| `/crypto` | `pages/CryptoDashboard.jsx` | Explorer 16 koin utama + kanvas **Draw-to-Search** (`DrawPatternCanvas.jsx` & `PatternSearchResults.jsx`) |
| `/spot-scanner` | `pages/SpotDrawdownScanner.jsx` | Antarmuka MEXC Spot Drawdown Scanner (50–90% dari Peak) + tombol unduh CSV |
| `/chart-image-search` | `pages/ChartImageSearch.jsx` | Upload/paste screenshot chart TradingView untuk mencari grafik & analisa mirip |
| `/analysis/:symbol` | `pages/AssetDetail.jsx` | Terminal Analisa 3-Layer lengkap: `TradingViewChart.jsx` (Entry/SL/TP1/TP2, Stochastic bawah, badge anti-tabrakan), `SignalSummaryPanel.jsx`, `IndicatorsPanel.jsx`, `DerivativesPanel.jsx`, `SimilarityPanel.jsx`, `DevActivityChart.jsx`, dan `AISummaryCard.jsx` |

> **Catatan:** Rute lama `/stocks` dan `/forex` di [App.jsx](file:///d:/Atred/frontend/src/App.jsx) saat ini diarahkan ulang (`Navigate`) ke `/screener` karena platform telah difokuskan 100% ke pasar kripto MEXC.

---

## 7. DAFTAR LENGKAP ENDPOINT REST API & WEBSOCKET

Semua endpoint di bawah ini berada di bawah prefix `/api` (kecuali `/` dan `/health`), dan dokumentasi interaktif Swagger tersedia di `http://localhost:8000/docs`.

| Method | Endpoint | Router Sumber | Deskripsi Singkat |
| :--- | :--- | :--- | :--- |
| `GET` | `/` & `/health` | `main.py` | Status online & health check engine |
| `GET` | `/api/screener` | `screener.py` | Screener 2-tahap (`timeframe`, `min_score`, `strategy`, `market_type`) |
| `GET` | `/api/screener/correlation-matrix` | `screener.py` | Matriks korelasi Pearson & Relative Strength vs BTC |
| `GET` | `/api/screener/catalyst-calendar` | `screener.py` | Hitung mundur Funding Settlement MEXC & jadwal katalis |
| `GET` | `/api/crypto/tokens` | `crypto.py` | Daftar 16 token kripto utama + metrik dasar & dev |
| `POST` | `/api/crypto/pattern-search` | `crypto.py` | Pencarian koin live berdasarkan gambar kurva tangan (`points`) |
| `GET` | `/api/analysis/{symbol}` | `analysis.py` | Analisa lengkap 3-Layer + Execution Plan + Forecast + AI (`light` opsional) |
| `POST` | `/api/analysis/{symbol}/ai-query` | `analysis.py` | Query analisa AI spesifik (`overview`, `scalping`, `swing`, `investing`, `scenarios`, `chat`) |
| `GET` | `/api/analysis/ai/providers` | `analysis.py` | Daftar provider & model AI yang didukung |
| `POST` | `/api/analysis/ai/test-key` | `analysis.py` | Verifikasi koneksi & API key AI |
| `POST` | `/api/analysis/ai/models` | `analysis.py` | Ambil daftar model tersedia dari provider AI |
| `GET` | `/api/analysis/ledger/stats` | `analysis.py` | Statistik out-of-sample Signal Ledger (Win Rate, Avg PnL, Brier Score) |
| `GET` | `/api/analysis/{symbol}/similarity` | `similarity.py` | Analisa kemiripan historis Layer 3 (`K=30`, `p_value`, distribusi forward) |
| `GET` | `/api/derivatives/{symbol}` | `derivatives.py` | Data Layer 2 (OBI, CVD, OI Matrix, Funding, Max Zero-Slippage) |
| `GET` | `/api/derivatives/{symbol}/orderbook` | `derivatives.py` | Snapshot kedalaman Orderbook L2 (Bids & Asks) |
| `GET` | `/api/spot-scanner` | `spot_scanner.py` | Jalankan Spot Drawdown Scanner 50–90% dari Peak |
| `GET` | `/api/spot-scanner/download-csv` | `spot_scanner.py` | Unduh laporan CSV hasil scan Spot |
| `POST` | `/api/chart-image-search` | `chart_image_search.py` | Upload screenshot chart TradingView (RAM-only) & cari koin mirip |
| `WS` | `/api/ws/ticks` | `ws.py` | Streaming harga real-time & alert volatilitas ($\ge 4\%$ 24h) |

---

## 8. CARA MENJALANKAN PROYEK & PENGUJIAN

### A. Menjalankan Aplikasi (Mode Pengembangan)
1. **Cara 1-Klik (Windows):** Jalankan [start_platform.bat](file:///d:/Atred/start_platform.bat).
2. **Cara Manual:**
   - **Backend:**
     ```bash
     cd backend
     pip install -r requirements.txt
     python run_backend.py
     ```
     Server berjalan di `http://127.0.0.1:8000` (Swagger UI di `http://127.0.0.1:8000/docs`).
   - **Frontend:**
     ```bash
     cd frontend
     npm install
     npm run dev
     ```
     Antarmuka berjalan di `http://localhost:5173`.

### B. Menjalankan Skrip Pengujian & CLI Scanner (Opsional)
- **Uji regresi utama v3.1:**
  ```bash
  cd backend
  python test_quant_upgrades.py
  ```
- **Uji feed MEXC / unit kuantitatif / orderflow / similarity:**
  ```bash
  cd backend
  python test_mexc_feed.py
  python test_quant_v3.py
  python test_similarity.py
  ```
- **Menjalankan Spot Drawdown Scanner via terminal:**
  ```bash
  cd backend
  python scan_mexc_spot_drawdown.py --max-coins 20 --tf 1d
  ```

---

## 9. GLOSARIUM ISTILAH & KONTRAK DATA PENTING

| Istilah / Field JSON | Sumber | Makna Sederhana |
| :--- | :--- | :--- |
| `data_integrity.status` | `market_data.py` | Status kesehatan feed data: `LIVE_OK`, `SPOT_FALLBACK`, atau `STALE_HALTED` (trading ditahan). |
| `regime_context.market_regime` | `quantitative.py` | Kondisi pasar saat ini: `TRENDING`, `MEAN_REVERTING`, atau `TRANSITIONAL`. |
| `regime_context.btc_gate_status` | `quantitative.py` | Filter pengaman Bitcoin (`PASS`, `BLOCKED_BY_BTC_DUMP`, atau `PASS_DECOUPLED_LEADER`). |
| `execution_plan.trade_validity` | `quantitative.py` / `forecast.py` | Status kelayakan eksekusi: `EXECUTABLE_HIGH_EDGE`, `WAIT_PULLBACK`, `SKIP_LOW_EV`, `NO_EDGE`, `CONFLICT_WAIT`, `BLOCKED_BY_BTC_DUMP`, atau `HALTED_DATA_STALE`. |
| `execution_plan.maker_limit_entry` | `quantitative.py` | Harga saran pemasangan Limit Order (menargetkan 0% Maker Fee di MEXC). |
| `execution_plan.sl` | `quantitative.py` | Batas Stop Loss struktural di balik swing + buffer ATR (evaluasi trigger berbasis `FAIR_PRICE`). |
| `execution_plan.tp1` / `tp2` | `quantitative.py` | Target profit bertahap: TP1 (tutup 50% posisi + geser SL ke BEP) & TP2 (target lanjutan/runner). |
| `execution_plan.net_expected_value_pct` | `quantitative.py` | Perkiraan nilai harapan bersih (*Net EV%*) setelah memperhitungkan probabilitas Bayesian, fee, dan slippage orderbook. |
| `forecast.phase` | `forecast.py` | Klasifikasi fase impulse/kejenuhan pasar untuk proyeksi 12 candle ke depan. |
| `layer2_mexc_derivatives.obi_20_level` | `mexc_orderflow.py` | Ketidakseimbangan volume Orderbook 20 level (`-1.0` dominan jual hingga `+1.0` dominan beli). |
| `layer2_mexc_derivatives.cvd_trend` | `mexc_orderflow.py` | Tren tekanan beli/jual agresif (*Cumulative Volume Delta*) dan deteksi absorpsi limit order. |
| `layer2_mexc_derivatives.max_zero_slippage_position_usdt` | `mexc_orderflow.py` | Batas aman nilai posisi (USDT) agar eksekusi tidak menimbulkan *slippage* besar di orderbook. |

---

*Dokumen ini disusun berdasarkan pembacaan langsung seluruh kode sumber di direktori `backend/` dan `frontend/src/` agar selalu selaras dengan implementasi nyata ATRED v3.1.*
