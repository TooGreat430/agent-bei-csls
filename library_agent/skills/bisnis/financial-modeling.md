---
name: financial-modeling
bidang: Business strategy
judul: Pemodelan bisnis dan finansial
pemicu: unit economics, break-even, titik impas, P&L, laba rugi, sensitivitas, NPV, payback, margin kontribusi
---
# Pemodelan bisnis dan finansial (Business strategy)

## Data & sumber di ADK
Harga jual/L, harga tebus, margin outlet (ask_retail_intelligence); volume (ask_sellout_intelligence); biaya
variabel/tetap, investasi dari user (wajib ditanyakan bila tidak ada — jangan diasumsikan diam-diam).

## Langkah
1. Susun driver: volume × harga − biaya variabel = margin kontribusi − biaya tetap = laba.
2. Hitung dengan kalkulator: contribution_margin, break_even, profit, payback, npv.
3. Sensitivitas: `variasi` pada driver paling tidak pasti (harga, volume, biaya bahan baku/base oil) → tabel.
4. Skenario rendah/dasar/tinggi; untuk model multi-periode yang besar gunakan mode analis + skill excel bila aktif.

## Visual
Waterfall P&L, tabel sensitivitas (heat_table), unit_economics di buat_insight bila data tabel tersedia.

## Output
Model ringkas (driver, hasil) → BEP & sensitivitas → skenario → rekomendasi; semua input ditandai fakta/asumsi.

