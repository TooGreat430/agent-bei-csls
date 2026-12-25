---
name: sales-forecasting
bidang: Sales acumen
judul: Sales forecasting
pemicu: forecast penjualan, proyeksi, prediksi volume, musiman, tren, target tahun depan
---
# Sales forecasting (Sales acumen)

## Data & sumber di ADK
Histori sell-out bulanan (ask_sellout_intelligence: volume per bulan per region/produk/channel) atau file user;
minimal 12 periode (ideal 24–36 untuk musiman); pipeline B2B bila ada.

## Langkah
1. Bersihkan: periode lengkap, outlier (lebaran, stok-in distributor), satuan KL.
2. Identifikasi tren (growth/CAGR via kalkulator) dan musiman (indeks per bulan = rata-rata bulan ÷ rata-rata).
3. Model sederhana & transparan: naive musiman, moving average, tren × indeks musiman. Bila mode analis aktif,
   jalankan di sandbox (muat_skill "analisis_data") termasuk uji holdout (3–6 periode terakhir);
   hitung `forecast_error` (APE) → MAPE.
4. Proyeksi dengan rentang (rendah/dasar/tinggi) dan asumsi (harga, distribusi, pipeline).

## Output
Forecast per periode + rentang + akurasi holdout → asumsi → risiko (stok, kompetitor, makro). Angka proyeksi
ditandai PROYEKSI, bukan fakta.

