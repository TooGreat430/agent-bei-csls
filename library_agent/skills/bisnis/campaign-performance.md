---
name: campaign-performance
bidang: Analisa marketing
judul: Analisa performa campaign
pemicu: ROAS, CAC, CTR, conversion rate, funnel, performa iklan, campaign, digital ads, kebocoran funnel
---
# Analisa performa campaign (Analisa marketing)

## Data & sumber di ADK
Data campaign BIASANYA tidak ada di BigQuery PTPL → minta user mengunggah export (Excel/CSV) dari platform iklan /
CRM: per channel/campaign/periode: spend, impresi, klik, lead, order/transaksi, revenue/margin. Sell-out
(ask_sellout_intelligence) bisa dipakai sebagai indikator dampak di periode/area campaign (asosiasi, bukan sebab).

## Langkah
1. Validasi data: periode sebanding, mata uang, duplikasi, atribusi (last click / platform) — sebut keterbatasannya.
2. Hitung per channel/campaign dengan `kalkulator_bisnis`: ctr, cvr, cpc, cpl, cac, roas, marketing_roi; funnel
   (impresi→klik→lead→order) untuk menemukan tahap terlemah. Untuk banyak baris, hitung dengan analisis file
   (pivot) lalu cek beberapa dengan kalkulator.
3. Cari kebocoran: tahap dengan konversi terendah vs rata-rata/benchmark internal; channel dengan CAC tertinggi
   atau ROAS < 1; tren memburuk.
4. Usulkan eksperimen terukur (hipotesis, metrik, durasi, ukuran uji) dan aksi prioritas (hentikan/scale/perbaiki).

## Visual
Funnel/comparison chart per channel, tabel KPI dengan traffic light (heat_map), scatter CAC vs volume.

## Output
Tabel KPI per channel → 3 temuan kebocoran → aksi prioritas & eksperimen.

