---
name: customer-analytics
bidang: Consumer behaviour
judul: Analisa pelanggan (RFM, cohort, churn, CLV)
pemicu: RFM, cohort, churn, retensi, customer lifetime value, CLV, pelanggan hilang, loyalitas
---
# Analisa pelanggan (RFM, cohort, churn, CLV) (Consumer behaviour)

## Data & sumber di ADK
- Outlet sell-out (BigQuery) → WAJIB `analisis_rfm` (dihitung kode; region="semua" untuk semua region sekaligus).
- Transaksi pelanggan lain (file user, ID anonim): analisis file / mode analis (muat_skill "analisis_data").

## Langkah
1. RFM: untuk outlet sell-out pakai analisis_rfm; untuk data lain hitung recency, frequency, monetary + kuintil.
2. Cohort: kelompok per bulan pertama transaksi → retensi per bulan (crosstab).
3. `churn` (hilang, awal) & retensi; `clv` (margin per periode, retensi %, diskonto %); `ltv_cac` bila CAC ada.
4. Rancang aksi retensi per segmen (Champions, At Risk, Hibernating, dll.) dengan target terukur.

## Output
Segmen & ukurannya → retensi/churn/CLV → aksi per segmen. Data pribadi tidak ditampilkan.

