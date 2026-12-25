---
name: pipeline-analysis
bidang: Sales acumen
judul: Analisa sales pipeline
pemicu: sales pipeline, win rate, sales velocity, konversi tahap, deal macet, funnel penjualan B2B, opportunity
---
# Analisa sales pipeline (Sales acumen)

## Data & sumber di ADK
Daftar opportunity dari CRM/file user (tahap, nilai, tanggal masuk/keluar tahap, pemilik, status menang/kalah,
alasan kalah). Konteks B2B: ask_industry_intelligence (harga & gap per channel).

## Langkah
1. Konversi antar tahap & waktu tinggal per tahap (analisis file/pivot); `win_rate` per segmen/sales.
2. `sales_velocity` (jumlah opp, nilai rata-rata, win rate %, siklus hari); `pipeline_coverage` terhadap target;
   `weighted_pipeline` per tahap.
3. Tandai deal macet (lama di tahap > rata-rata + ambang yang disebut) dan hambatan per tahap (alasan kalah).
4. Prioritas: tahap dengan kebocoran terbesar × nilai terbesar.

## Visual
Funnel tahap, bar waktu tinggal per tahap, tabel deal macet (tanpa data pribadi customer bila sensitif).

## Output
Diagnosis pipeline (konversi, velocity, coverage) → hambatan utama → aksi per tahap.

