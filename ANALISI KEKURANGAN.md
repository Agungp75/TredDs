# ANALISIS KEKURANGAN & KELEMAHAN SISTEM ATRED (FOKUS BACKEND ANALISIS KUANTITATIF)

**Tanggal Audit:** 27 Desember 2026  
**Cakupan:** Arsitektur Backend FastAPI (`backend/app/core/`, `backend/app/services/`, `backend/app/api/routers/`) serta integrasi alur data ke Frontend.  
**Tujuan:** Mengidentifikasi akar penyebab mengapa sinyal dan hasil analisis kuantitatif ATRED masih terasa kurang kuat, terkadang kontradiktif antar-panel, atau menghasilkan *false signal* pada kondisi pasar nyata.

---

## 1. Ringkasan Eksekutif

Secara fondasi rekayasa perangkat lunak, ATRED sudah memiliki kerangka kerja yang sangat baik (pemisahan 3-Layer, *circuit breaker* data basi, regresi robust Huber/IRLS, pencocokan vektor historis, dan *Zero-Save* OpenCV). Namun, dari sisi **ketajaman matematika kuantitatif dan konsistensi mikrostruktur pasar**, terdapat **8 kelemahan struktural utama** di backend yang secara langsung menurunkan kualitas sinyal:

1. **Sistem Tidak Bisa Mengatakan "WAIT / NO TRADE"**: Mesin sinyal selalu memaksa arah `LONG` atau `SHORT` bahkan ketika skor konfluensi mendekati nol (pasar *sideways/choppy*).
2. **Fenomena *Split-Brain Signal* (4 Jalur Perhitungan Berbeda)**: Tabel *Screener*, grafik utama *Quant Terminal*, mesin *Forward Forecast (Purple Zone)*, dan endpoint *AI Query* menghitung arah serta level Entry/TP/SL dengan aturan yang berbeda-beda sehingga sering saling bertolak belakang.
3. **Buta Konteks Multi-Timeframe (Single-Timeframe Tunnel Vision)**: Analisis pada `1m`/`5m`/`15m` sama sekali tidak memeriksa struktur tren maupun dinding Support/Resistance pada `1H`/`4H`/`1D` aset tersebut.
4. **Deteksi Pola Grafik Terlalu Longgar & Tidak Skala-Invarian**: *Double Top/Bottom* terdeteksi hanya dari 2 titik tanpa cek *neckline* atau tren awal (langsung diberi *confidence* 90%), sementara kemiringan *Triangle/Channel* memakai ambang angka statis lintas semua timeframe.
5. **TP/SL Murni Jarak Aritmatika ATR & Ilusi *Net Expectancy (EV)***: Target TP1/TP2 mengabaikan lokasi Resistance/Support nyata (`pattern_height` tidak terpakai), Stop Loss dipotong paksa maksimal `1.95x ATR` (rawan terkena *sweep*), dan `confidence` dikunci minimal `58%` lalu langsung dipakai sebagai probabilitas menang (`win_rate`), sehingga *Net EV* dan *Half-Kelly* hampir selalu tampak positif secara semu.
6. **Distorsi Sumber Data & Mikrostruktur Layer 2**: Endpoint Spot MEXC asli tidak terpakai di terminal/screener (selalu memanggil mirror Spot Binance), fallback otomatis 120 detik saat API kontrak MEXC lambat `>1.5s` mematikan data Open Interest/Funding/Fair Price, perubahan OI "4 Jam" sebenarnya hanya membaca cache RAM beberapa menit terakhir, dan CVD hanya diaproksimasi dari bentuk candle (bukan *taker buy/sell volume* riil).
7. **Bias Statistik pada *Historical Similarity Engine* & *Hurst Exponent***: Bug normalisasi baseline sebelum *sliding window* membuat jarak DTW bias ke bar awal; sampel `limit=160` bar pada screener terlalu sempit untuk uji Wilcoxon; dan estimator R/S Hurst pada 120 bar memiliki bias positif yang terlalu sering melabeli pasar acak sebagai `TRENDING`.
8. **Kelemahan Konteks & Template pada AI Analyst**: Panggilan awal tidak membawa API key browser pengguna (jatuh ke teks template statis yang mencampur istilah Fed Rate/CPI dengan string OBI/Funding), dan contoh JSON prompt *scalping* memiliki bias rumus `LONG`.

---

## 2. Matriks Peta Kelemahan Backend Berdasarkan Modul

| Modul / File | Fungsi Saat Ini | Kelemahan Kritis Utama | Dampak ke Kualitas Analisis | Prioritas |
| :--- | :--- | :--- | :--- | :---: |
| `app/core/quantitative.py` | Indikator, Rezim, Sinyal Utama, TP/SL, Backtest | Memaksa sinyal saat netral; *floor confidence* 58% memalsukan EV; TP buta S/R; SL di-*cap* `1.95x ATR`; Hurst R/S bias sampel pendek; backtest tidak menguji strategi asli | **Sangat Tinggi** (Sinyal masuk di pasar *chop*, SL mudah tersapu, EV terlalu optimistis) | **P0** |
| `app/core/forecast.py` | Proyeksi Masa Depan (*Purple Zone*) & Override Plan | Memakai candle berjalan (membatalkan anti-repaint); menimpa sinyal Layer 1+2 tanpa membaca Orderflow, Pola, atau BTC Gate | **Sangat Tinggi** (Arah posisi bisa berbalik sendiri berlawanan dengan Orderflow) | **P0** |
| `app/api/routers/analysis.py` | Orkestrasi *Quant Terminal* & *AI Query* | Inkonsistensi pipeline antara `GET /{symbol}` vs `POST /{symbol}/ai-query`; histeresis hanya di RAM lokal | **Tinggi** (Angka di panel AI berbeda dari grafik & ringkasan eksekusi) | **P0** |
| `app/services/pattern_engine.py` | Deteksi Pola Geometri, Trendline, Candlestick | *Double Top/Bottom* tanpa cek *neckline*/tren; `Double Top` menimpa `Double Bottom`; ambang slope tidak berbasis ATR; candlestick tanpa konteks lokasi | **Tinggi** (Banyak klaim pola palsu dengan *confidence* 85–90%) | **P1** |
| `app/services/market_data.py` | Pengambilan Ticker & Kline OHLCV | `MEXC_SPOT_BASE_URL` tidak dipakai; timeout `1.5s` memicu blokir 120s ke fallback Spot Binance; ketidakselarasan volume koin vs USDT | **Tinggi** (Koin khusus MEXC gagal dimuat; basis kontrak & Fair Price hilang saat fallback) | **P0** |
| `app/services/mexc_orderflow.py` | Layer 2: OBI, OI, Funding, CVD, Slippage | `oi_change_4h_pct` hanya dari 60 sampel RAM (hitungan menit); CVD aproksimasi range candle (bukan *taker delta*); OBI rentan *spoofing* | **Tinggi** (Bacaan rezim OI dan divergensi CVD kurang akurat) | **P1** |
| `app/api/routers/screener.py` | *Two-Stage Opportunity Screener* | Hanya menarik 160 bar; memakai candle belum *close*; `obi_val` dipalsukan dari CVD; tidak memakai *Forward Engine* | **Tinggi** (Sinyal di Screener berubah ketika dibuka di Terminal) | **P1** |
| `app/services/similarity_engine.py` | Kemiripan Historis (`Euclidean`, `Pearson`, `DTW`) & Wilcoxon | Bug normalisasi global merusak jarak DTW; jendela 160 bar terlalu pendek untuk `K=15..30` analog independen | **Sedang–Tinggi** (Validasi edge statistik kurang representatif lintas rezim) | **P1** |
| `app/services/ai_summarizer.py` | Narasi AI Multi-Skenario & Fallback Heuristik | Template prompt *scalping* bias `LONG`; konkatenasi string `fed_rate`/`cpi` berisi teks Funding/OBI yang merusak kalimat makro | **Sedang** (Narasi AI/heuristik kadang tidak sinkron dengan arah `SHORT`) | **P2** |

---

## 3. Bedah Teknis 8 Kelemahan Utama Backend Analisis

### 3.1. Ketiadaan Mode `NEUTRAL / WAIT` (Forced Directional Trading)
* **Lokasi:** `backend/app/core/quantitative.py` (`determine_comprehensive_signal`, baris `1379–1397`).
* **Mekanisme Saat Ini:**
  * Skor gabungan berkisar dari `-100` hingga `+100`.
  * Jika `score <= -12` sistem mengeluarkan `SHORT`; jika `score >= 12` sistem mengeluarkan `LONG`.
  * Namun ketika `-11 <= score <= +11` (kondisi pasar tidak punya keunggulan arah / indikator saling silang), kode masuk ke cabang `else` dan **tetap memaksa memilih `SHORT` atau `LONG`** hanya dari `ema20 < ema50` atau `close < ema20`.
* **Mengapa Ini Melemahkan Analisis:**
  * Dalam perdagangan kuantitatif profesional, **60%–70% waktu pasar adalah *noise* tanpa *statistical edge***. Karena sistem selalu dipaksa mengeluarkan setup `LONG` atau `SHORT` lengkap dengan lencana *"PASANG POSISI SEKARANG"*, pengguna disuguhi sinyal berkualitas rendah pada pasar *sideways* sempit yang seharusnya dihindari (*Wait & See*).

---

### 3.2. *Split-Brain Signal*: Kontradiksi Antara Layer 1/2, *Forward Forecast*, *Screener*, dan *AI Query*
Terdapat **empat jalur logika berbeda** yang menghitung arah dan harga eksekusi untuk simbol yang sama:

1. **Anti-Repaint Dibatalkan oleh `forecast_next_move`:**
   * Di `backend/app/api/routers/analysis.py` (baris `290–295`), `df_struct = df.iloc[:-1]` sengaja membuang candle berjalan agar indikator dan sinyal tidak *repaint* intra-candle.
   * Namun pada baris `405`, `forecast_next_move(df=df, ...)` dipanggil menggunakan **`df` penuh termasuk candle live yang baru berjalan beberapa detik**.
   * Lebih kritis lagi, di `backend/app/core/forecast.py` (baris `572`), `override = plan is not None and (phase != "RANGE_OR_DEVELOPING" or stale)`. Artinya, selama pasar memiliki *impulse* `>= 3 ATR` atau berada di area *pullback*, `apply_forward_plan` **menimpa total** arah `direction`, `entry`, `sl`, `tp1`, dan `tp2` hasil `determine_comprehensive_signal`!
   * Padahal `forecast_next_move` **sama sekali tidak membaca data Orderflow Layer 2 (`mexc_orderflow`), `pattern_res`, maupun `btc_gate`** (hanya melihat posisi `argmax(High)` vs `argmin(Low)` 40 bar terakhir + RSI/Stoch/ADX). Akibatnya, keunggulan mikrostruktur Layer 2 sering tertimpa begitu saja.
2. **Screener vs Quant Terminal Berbeda Hasil:**
   * Di `backend/app/api/routers/screener.py` (baris `158–220`), `_process_asset` memanggil `determine_comprehensive_signal` pada `df` penuh (tanpa `iloc[:-1]`), **tanpa meneruskan `orderflow_data`**, memalsukan nilai OBI dari CVD (`obi_val = 0.15 if "BULLISH" in cvd_info["cvd_trend"] ...`), dan tidak memanggil `forecast_next_move`.
   * Dampaknya: Koin yang tampak memiliki sinyal `LONG` kuat di Screener dapat berubah menjadi `SHORT` atau memiliki level Entry/TP berbeda saat pengguna mengklik masuk ke halaman detail `/analysis/{symbol}`.
3. **Endpoint `POST /api/analysis/{symbol}/ai-query` Berjalan di Jalur Sendiri:**
   * Di `backend/app/api/routers/analysis.py` (baris `140–247`), endpoint yang dipakai saat pengguna berpindah tab AI atau bertanya di Chat AI **tidak memakai `df_struct`, tidak mengecek `_signal_persistence_cache` (histeresis), dan tidak menerapkan `forecast_next_move`**. Ini menyebabkan parameter harga yang dibahas AI bisa berbeda dari angka di grafik sebelah kirinya.

---

### 3.3. Tidak Ada Analisis Multi-Timeframe (MTF) Hierarkis
* **Lokasi:** `backend/app/api/routers/analysis.py` (baris `265`, `597–603`) & `backend/app/core/quantitative.py`.
* **Masalah Teknis:**
  * Seluruh perhitungan hanya meminta satu DataFrame `limit=240` pada timeframe aktif (misal `5m` = histori 20 jam, atau `15m` = histori 60 jam).
  * Tidak ada penarikan struktur *Higher Timeframe* (misalnya menarik tren EMA 50/200 serta zona *Support/Resistance* `1H` & `4H` ketika menganalisis eksekusi `15m`).
  * Akibatnya, sinyal *breakout* `LONG` pada `5m`/`15m` sering terbit tepat di bawah dinding *Resistance* mayor `4H`, atau sinyal `SHORT` muncul tepat di atas zona *Demand* `1D`.
  * Selain itu, saat `get_deep_analysis` menghasilkan analisis tab **Swing Trading (4H–1D)** dan **Investing** (baris `599–601`), data `technical_data` yang dikirim tetap berasal dari timeframe chart saat itu (mis. `15m`), sehingga level `swing_high`, `swing_low`, dan `ATR` untuk rencana Swing/Investing sebenarnya hanya berukuran skala 15 menit.

---

### 3.4. Kelemahan Algoritma Deteksi Pola Grafik (`pattern_engine.py`)
* **Lokasi:** `backend/app/services/pattern_engine.py` (baris `25–189`) & `backend/app/core/quantitative.py` (`calculate_trendlines`, baris `118–232`).
* **Temuan Spesifik:**
  1. **Deteksi *Double Bottom* & *Double Top* Sangat Rawan Positif Palsu (Baris `69–82`):**
     ```python
     if len(low_peaks) >= 2:
         last_two_lows = df['Low'].iloc[low_peaks[-2:]].values
         if last_two_lows[0] > 0 and abs(last_two_lows[0] - last_two_lows[1]) / last_two_lows[0] < 0.015:
             pattern = "Double Bottom (W-Pattern)"
             signal_type = "Strong Bullish"
             confidence = 90
     ```
     * Hanya memeriksa apakah dua lembah terakhir berselisih `< 1.5%`, tanpa memverifikasi:
       1. Apakah didahului oleh tren turun (*prior downtrend*).
       2. Apakah terdapat puncak tengah (*neckline*) yang cukup tinggi (minimal `>= 1.5x–2.0x ATR`) di antara kedua lembah tersebut.
       3. Apakah harga saat ini sudah menembus *neckline* atau justru sedang jebol di bawah lembah kedua!
     * Karena blok `if len(high_peaks) >= 2:` ditulis tepat di bawahnya tanpa `elif`/pembandingan jarak waktu terbaru, pada pasar *ranging* di mana 2 puncak dan 2 lembah sama-sama rata (`< 1.5%`), **`Double Top (Strong Bearish -35)` selalu menimpa `Double Bottom`**, menciptakan bias *bearish* sistematis di pasar konsolidasi!
  2. **Ambang Kemiringan (*Slope*) Tidak Berbasis Volatilitas / Timeframe (Baris `42–65`):**
     * Nilai `norm_upper_slope < -0.0005` (`0.05%` per bar) bersifat statis. Pada grafik `1m`, kemiringan `0.05%/bar` sangat curam; pada grafik `1d`, kemiringan `0.05%/bar` hampir horizontal. Akibatnya pola *Triangle* dan *Flag* jarang terdeteksi akurat lintas timeframe.
  3. **Regresi Garis Tren Dipaksa Merentang Penuh 240 Bar (`x_start = 0` s/d `x_end = n - 1`):**
     * Di `calculate_trendlines` (`quantitative.py` baris `166–209`), regresi tidak difokuskan pada struktur formasi aktif (mis. 30–60 candle terakhir), melainkan ditarik melintasi seluruh 240 bar lalu di-*clamp* paksa agar tidak berpotongan. Hal ini mendistorsi kemiringan kanal harga terkini.
  4. **Pola Candlestick Tanpa Filter Lokasi (`detect_candlestick_patterns`, baris `133–189`):**
     * *Hammer*, *Shooting Star*, dan *Engulfing* diberi bobot suara tanpa memeriksa apakah terbentuk di area *swing high/low*, Bollinger luar, atau zona S/R.

---

### 3.5. Kelemahan Kalkulasi TP/SL, Distorsi *Net EV / Half-Kelly*, dan Bias Backtest
* **Lokasi:** `backend/app/core/quantitative.py` (`calculate_dynamic_tp_sl`, baris `1506–1752`; `determine_comprehensive_signal`, baris `1408`; `calculate_signal_summary_and_backtest`, baris `1083–1153`).
* **Temuan Spesifik:**
  1. **TP1 & TP2 Mengabaikan Level S/R, *Liquidity Pool*, dan `pattern_height`:**
     * Parameter `pattern_height` diterima oleh `calculate_dynamic_tp_sl` (baris `1508`), **namun tidak pernah dipakai sama sekali di dalam fungsi**.
     * `tp1_price` dan `tp2_price` ditetapkan murni dengan rumus tetap `base_high + max(1.25 * safe_atr, 1.05 * risk)` dan `2.35 * safe_atr`, tanpa mengecek apakah tepat di sebelum TP1 terdapat *Strongest Ask Wall*, *Swing High* mayor, atau level Fibonacci. Akibatnya harga sering memantul berbalik arah tepat sebelum menyentuh TP1 mekanis tersebut.
  2. **Pemotongan Paksa (*Hard-Cap*) Stop Loss Maksimal `1.95x ATR` (Baris `1578` & `1619`):**
     * Sistem mengklaim menempatkan *Protected SL* di balik *swing high/low*. Namun terdapat aturan:
       ```python
       if (maker_limit_entry - sl) > 1.95 * safe_atr:
           sl = ... maker_limit_entry - 1.60 * safe_atr
       ```
     * Saat volatilitas baru saja membesar dan *swing low* struktural berada `2.4x ATR` di bawah entry, kode menarik naik SL ke `1.60x ATR` (**di atas swing low struktural**). Ini menempatkan SL tepat di area likuiditas yang justru paling sering disapu (*stop-hunt*) sebelum harga bergerak sesuai arah prediksi.
  3. **Ilusi Matematis pada `confidence`, `Net EV%`, dan `Half-Kelly`:**
     * Di baris `1408`: `confidence = min(95, max(58, 52 + abs(score) // 2))`. Bahkan saat `score = 0` (tidak ada keunggulan sinyal sama sekali), `confidence` diberi batas bawah **58%**.
     * Nilai `confidence` (58%–76%) ini kemudian dikirim ke `calculate_dynamic_tp_sl` sebagai `win_rate_pct` (`p = 0.58 .. 0.68`).
     * Karena konstruksi rumus TP selalu memaksa `blended_reward > 1.45 * risk`, memasukkan `p >= 0.58` membuat rumus `EV = p * Reward - (1 - p) * Risk - Fee` **hampir selalu bernilai positif (`EXECUTABLE_HIGH_EDGE`)** dan rumus *Half-Kelly* selalu menyarankan ukuran posisi besar. Padahal angka 58% tersebut adalah skor keyakinan heuristik yang dikunci batas bawahnya, **bukan probabilitas kemenangan empiris (calibrated probability)**.
  4. **Bias pada Backtest Ringkasan Eksekusi (Baris `1083–1153`):**
     * Backtest hanya menguji aturan sederhana `Close vs EMA20 + Stoch` dengan `SL = 1.5 ATR` & `TP = 2.4 ATR`, **bukan** menguji algoritma lengkap ATRED.
     * Transaksi yang belum menyentuh TP maupun SL setelah 15 bar (`outcome = None`) **diabaikan sama sekali dari perhitungan `total_trades`** (*censoring/truncation bias*), serta jika dalam 1 candle yang sama *High* dan *Low* sama-sama menyentuh SL dan TP, hanya urutan pengecekan `if` yang menentukan hasil.

---

### 3.6. Kelemahan Sumber Data Pasar & Layer 2 Orderflow (`market_data.py` & `mexc_orderflow.py`)
* **Lokasi:** `backend/app/services/market_data.py` & `backend/app/services/mexc_orderflow.py`.
* **Temuan Spesifik:**
  1. **`MEXC_SPOT_BASE_URL` Tidak Pernah Dipakai di `market_data.py` & `mexc_orderflow.py`:**
     * Walaupun `settings.MEXC_SPOT_BASE_URL` (`https://api.mexc.com/api/v3`) didefinisikan di `config.py`, fungsi `fetch_ohlcv`, `fetch_live_quote`, dan `fetch_orderbook_depth` saat `market_type == "spot"` langsung memanggil `settings.LIVE_CRYPTO_MIRROR_URL` (`https://data-api.binance.vision/api/v3`).
     * Implikasinya: Token-token *mid/low-cap* atau *meme coin* yang **eksklusif terdaftar di MEXC Spot tetapi tidak ada di Binance Spot** tidak akan mendapatkan data grafik/orderbook di Quant Terminal!
  2. **Circuit Fallback 120 Detik yang Terlalu Sensitif (`timeout=1.5s`):**
     * Di `market_data.py` (baris `345`, `608`) dan `mexc_orderflow.py` (baris `62`), satu kali saja koneksi ke `contract.mexc.com` melebihi `1.5 detik`, variabel global `_mexc_direct_unreachable_until = now_ts + 120.0` memutus akses langsung ke MEXC Futures selama **2 menit penuh untuk seluruh simbol**.
     * Selama 2 menit tersebut, sistem diam-diam memakai data Spot Mirror: `open_interest = 0`, `funding_rate = 0`, dan `fair_price = last_price` (`fair_last_spread_pct = 0%`). Akibatnya sekitar **30% bobot Layer 2 Orderflow hilang** dan proteksi manipulasi *scam wick* (*Fair Price Guard*) tidak aktif.
  3. **`oi_change_4h_pct` Sebenarnya Hanya Mengukur Selisih Beberapa Menit di RAM:**
     * Di `mexc_orderflow.py` (baris `284–296`), `_oi_history_cache` menyimpan maksimal 60 elemen `(timestamp, price, current_oi)` setiap kali fungsi dipanggil.
     * Karena halaman analisis melakukan *polling* setiap `2.5–4 detik`, 60 elemen tersebut penuh hanya dalam **2.5 hingga 4 menit**, lalu elemen terlama dihapus (`hist.pop(0)`). Jadi angka yang diberi label `oi_change_4h_pct` sebenarnya adalah perubahan OI dalam beberapa menit terakhir (atau `0.0%` saat server baru menyala), bukan perubahan struktural 4 jam!
  4. **Aproksimasi CVD Berbasis Bentuk Candle & Kerentanan OBI terhadap *Spoofing*:**
     * `compute_cvd_metrics` (baris `179–238`) memperkirakan delta beli/jual dari rumus `(Close - Low) - (High - Close)` dibagi `High - Low`. Rumus ini gagal mendeteksi **absorpsi institusional sejati** (misalnya *market buy* agresif yang ditahan oleh dinding *limit sell* sehingga candle ditutup merah/berekor atas — pada CVD riil *delta*-nya positif besar sehingga terlihat *bearish absorption*, tetapi rumus candle di atas justru menghasilkan delta negatif!). Padahal payload kline v3 memiliki kolom *taker buy volume* aktual yang bisa dipakai langsung.
     * Skor OBI 20-level hanya mengambil *snapshot* buku order sesaat yang mudah dimanipulasi oleh *spoofing* (tembok *limit order* besar yang ditarik sebelum tersentuh).

---

### 3.7. Kelemahan Statistik pada *Historical Similarity Engine* & *Hurst Exponent*
* **Lokasi:** `backend/app/services/similarity_engine.py` & `backend/app/core/quantitative.py`.
* **Temuan Spesifik:**
  1. **Bug Baseline pada Perhitungan Jarak DTW (`similarity_engine.py` baris `321`, `328`, `335`, `375`):**
     * Seluruh histori dinormalisasi sekali terhadap harga paling awal `closes[0]` (`price_norm_all = _normalize_price(closes)`), lalu dipotong menjadi matriks jendela `W_price`. Sebaliknya, `price_p` (probe saat ini) dinormalisasi ulang terhadap awal jendela probe sehingga selalu mulai dari `0.0%`.
     * Korelasi Pearson dan Z-Score Euclidean kebal terhadap pergeseran nilai rata-rata (*shift-invariant*), **tetapi `_dtw_distance(price_p, W_price[ci])` menghitung selisih kuadrat langsung `(a[i] - b[j])**2` tanpa menormalisasi ulang baseline `W_price[ci]` ke titik awal jendelanya (`0%`)!**
     * Akibatnya, jika suatu koin sudah naik +50% dibanding bar ke-0, seluruh jendela terbaru di `W_price` bernilai sekitar `+50`, sedangkan `price_p` bernilai sekitar `0`, sehingga jarak DTW meledak besar dan **algoritma DTW selalu bias memenangkan segmen-segmen kuno di dekat bar ke-0**.
  2. **Ukuran Histori di Screener (`160` Bar) Terlalu Sempit untuk Uji Signifikansi:**
     * Di `screener.py` (baris `112` & `181`), `compute_similarity` dijalankan pada `160` bar dengan `probe_lengths=[15, 30]`, `top_k=15`, `min_separation=8`.
     * Dari ~122 bar ruang pencarian, memilih 15 segmen berjarak minimal 8 bar berarti **hampir seluruh segmen dalam 122 bar tersebut terpilih semuanya** (`15 * 8 = 120 bar`), bukan memilih analog yang benar-benar mirip! Sampel 40 jam terakhir pada timeframe `15m` juga tidak mewakili variasi rezim pasar untuk uji *p-value* Wilcoxon.
  3. **Bias Sampel Kecil pada Estimator R/S *Hurst Exponent* (`quantitative.py` baris `387–433`):**
     * Pada deret pendek `N = 120` log-return, metode *Rescaled Range (R/S)* klasik secara teoritis (Anis-Lloyd bias) menghasilkan nilai rata-rata `~0.57–0.60` pada data acak murni (*Geometric Brownian Motion*). Karena batas `TRENDING` dipasang di `H > 0.55` (baris `444`), sistem terlalu mudah menganggap pasar acak sebagai tren persisten.

---

### 3.8. Kelemahan Sintesis AI & Heuristic Fallback (`ai_summarizer.py`)
* **Lokasi:** `backend/app/services/ai_summarizer.py` & `backend/app/api/routers/analysis.py` (baris `597–603`).
* **Temuan Spesifik:**
  1. **Panggilan Awal Terminal Selalu Jatuh ke Heuristik Statis bila Key Hanya Ada di Browser:**
     * `GET /api/analysis/{symbol}` tidak menerima API key pengguna dari frontend, sehingga 5 panel analisis awal (`overview`, `scalping`, `swing`, `investing`, `scenarios`) selalu dibuat oleh `_generate_heuristic_fallback` kecuali server memiliki `.env` key sendiri atau pengguna menekan *refresh* per tab.
  2. **Pencampuran Variabel String Makro yang Merusak Makna Kalimat (Baris `405–407` & `705`):**
     * Variabel bernama `fed_rate` diisi string `"Funding +0.0100% | OI: NEW_LONG_BUILDUP"` dan `cpi` diisi `"OBI 20L: +0.12 (BALANCED_BOOK)"`, lalu dimasukkan ke kalimat:  
       `"Suku bunga acuan {fed_rate} dan inflasi CPI {cpi} mengindikasikan fase siklus moneter ketat."`  
       Hasilnya menjadi kalimat yang tidak logis secara finansial.
  3. **Anchoring Bias `LONG` pada Prompt JSON `scalping` (Baris `539–542`):**
     * Contoh skema JSON di dalam prompt menulis angka eksplisit `"take_profit_1": {price + atr * 0.8}` dan `"stop_loss_tight": {price - atr * 0.6}` tanpa menyesuaikan `is_bearish`. Ketika sinyal aktual adalah `SHORT`, LLM sering meniru angka contoh tersebut sehingga menghasilkan TP di atas entry dan SL di bawah entry (terbalik).

---

## 4. Kelemahan Operasional & Keamanan Pendukung yang Mempengaruhi Keandalan

1. **State & Cache Hanya di Memori Proses Lokal (`_signal_persistence_cache`, `_oi_history_cache`):**
   * Seluruh histori OI dan memori histeresis sinyal hilang setiap kali server *restart*/reload, dan tidak sinkron jika dijalankan dengan `uvicorn --workers > 1`.
2. **Tidak Ada *Signal Ledger* / Evaluasi *Out-of-Sample* Otomatis:**
   * Sistem belum menyimpan jurnal sinyal yang pernah dikeluarkan beserta hasil nyatanya (*hit TP1 / TP2 / SL*), sehingga bobot skor (`+35`, `+28`, `-24`, dsb.) belum bisa dikalibrasi secara empiris terhadap *win-rate* riil di MEXC.
3. **Aspek Keamanan API Key & Endpoint (Ringkasan Audit Keamanan):**
   * Penyimpanan API key AI secara plaintext di `localStorage`, render `dangerouslySetInnerHTML` di `AISummaryCard.jsx`, belum adanya pembatasan domain `Custom Base URL` (risiko SSRF/kebocoran `.env` key), pengiriman key Gemini di query URL `?key=...`, dan `CORSMiddleware(allow_origins=["*"])`.

---

## 5. Roadmap Rekomendasi Perbaikan (Agar Analisis Jauh Lebih Tajam & Kuat)

### Prioritas P0 — Dampak Langsung Terbesar ke Ketajaman Sinyal
1. **Tambahkan Status `NEUTRAL / WAIT (NO_TRADE)` yang Tegas:**
   * Jika `|score| < 20` atau `alignment_pct < 50%` atau rezim `MEAN_REVERTING` di tengah range (jauh dari batas Support/Resistance), tetapkan `direction = "NEUTRAL"` dan `trade_validity = "WAIT_FOR_SETUP"` daripada memaksa trader membuka posisi di area *noise*.
2. **Satukan *Single Source of Truth* Pipeline Sinyal:**
   * Buat satu fungsi orkestrator terpusat `evaluate_unified_market_setup(...)` yang dipakai bersama oleh **Screener**, **Quant Terminal (`GET /{symbol}`)**, dan **AI Query (`POST /{symbol}/ai-query`)**.
   * Pastikan `forecast_next_move` menggunakan `df_struct` (`iloc[:-1]`) untuk klasifikasi fase dan **tidak boleh membalik arah (`direction`)** apabila bertentangan dengan konfluensi kuat Layer 1 + Layer 2 Orderflow kecuali ada konfirmasi *reversal* terverifikasi.
3. **Gunakan Struktur S/R & *Orderbook Wall* Nyata untuk TP1/TP2 & Protected SL:**
   * Tempatkan **TP1** sedikit di depan (*front-run* `0.15x ATR`) Resistance/Support struktural terdekat atau *Strongest Ask/Bid Wall* (dari `calculate_target_zones` & `mexc_orderflow`), dan **TP2** menggunakan proyeksi `pattern_height` / Fibonacci Extension.
   * Jangan memotong SL secara buta di `1.60x ATR` jika *swing low/high* berada di `2.2x ATR`; jika jarak SL struktural terlalu lebar sehingga `R:R < 1.5`, tandai setup sebagai **`WAIT_PULLBACK` (jangan dipaksa masuk dengan SL menggantung)**!
4. **Aktifkan `MEXC_SPOT_BASE_URL` Asli & Perbaiki Penanganan Fallback MEXC Futures:**
   * Panggil `https://api.mexc.com/api/v3/klines` dan `/depth` untuk mode Spot (dengan Binance hanya sebagai *secondary mirror* jika pasangan tersedia).
   * Naikkan timeout MEXC Contract API dari `1.5s` ke `3.5s` dan terapkan *per-symbol / exponential backoff* (mis. 15 detik, bukan mematikan seluruh bursa selama 120 detik akibat 1 timeout sesaat).

### Prioritas P1 — Penguatan Validitas Kuantitatif & Statistik
5. **Tambahkan Filter Konfirmasi Multi-Timeframe (MTF Alignment):**
   * Saat menganalisis `1m`/`5m`/`15m`, tarik juga struktur `1H` dan `4H` (di-cache 60 detik) untuk mengecek arah tren mayor (EMA 50/200 HTF) dan jarak ke Resistance/Support mayor HTF. Beri penalti skor besar jika sinyal *long* menabrak *resistance* `4H`.
6. **Perbaiki `pattern_engine.py`, `mexc_orderflow.py`, dan `similarity_engine.py`:**
   * **Double Top/Bottom:** Wajibkan adanya tren pendahulu, puncak/lembah tengah (*neckline*) minimal `1.8x ATR`, serta pilih pola berdasarkan pivot mana yang paling baru terbentuk. Normalisasi ambang *slope* Triangle/Channel menggunakan `ATR / Close` per bar agar invarian di semua timeframe.
   * **CVD & OI 4H:** Gunakan kolom `taker_buy_volume` asli dari kline API untuk menghitung *Volume Delta* riil, dan simpan sampel OI berbasis interval waktu nyata (atau tarik endpoint *open interest history* 5m/15m/1h) dengan penyimpanan persisten (SQLite/Redis).
   * **DTW & Hurst:** Normalisasi ulang setiap baris kandidat `W_price[ci]` ke titik awal jendelanya (`(window / window[0] - 1) * 100`) sebelum menghitung jarak DTW; tarik minimal `500–1000` candle untuk uji kemiripan historis; serta koreksi *Anis-Lloyd finite-sample bias* pada Hurst Exponent.

### Prioritas P2 — Kalibrasi Probabilitas & Pembersihan AI
7. **Kalibrasi Probabilitas Menang (`p`) Secara Empiris & Perbaiki Backtest:**
   * Pisahkan antara *skor kekuatan sinyal* (`0–100`) dengan *estimasi win-rate (`p`)* untuk rumus *Net EV* dan *Half-Kelly* (ambil `p` dari hasil *walk-forward backtest* / distribusi analog historis yang lolos batas minimum skor kemiripan).
   * Pada backtest internal, uji aturan sinyal yang sama persis dengan sinyal utama dan hitung transaksi *time-stop* (yang tidak menyentuh TP/SL setelah N bar) berdasarkan *mark-to-market close* pada bar ke-N agar bebas *survivorship bias*.
8. **Perbaiki Konteks & Prompt `ai_summarizer.py`:**
   * Sesuaikan contoh rumus JSON `scalping` dengan arah `is_bearish`, pisahkan variabel derivatif (`funding_info`, `obi_info`) dari teks suku bunga Fed/CPI, serta tarik data candle `4H`/`1D` ketika menyusun analisis tab *Swing* dan *Investing*.
