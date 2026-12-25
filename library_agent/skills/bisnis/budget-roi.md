---
name: budget-roi
bidang: Analisa marketing
judul: Alokasi budget dan ROI
pemicu: alokasi budget, ROI marketing, realokasi, kontribusi channel, diminishing return, skenario budget
---
# Alokasi budget dan ROI (Analisa marketing)

## Data & sumber di ADK
Spend dan kontribusi (revenue/margin inkremental, volume) per channel/program/periode dari file user. Volume
sell-out per region/channel (ask_sellout_intelligence) untuk konteks.

## Langkah
1. Hitung per channel: marketing_roi, roas, cac (kalkulator_bisnis); porsi spend vs porsi kontribusi (`share`).
2. Periksa diminishing return: bandingkan ROI marginal antar periode/tingkat spend (data historis). Bila tidak ada
   variasi spend, sebut keterbatasannya.
3. Susun 3 skenario realokasi (konservatif / moderat / agresif): pindahkan budget dari ROI terendah ke tertinggi
   dengan batas kapasitas; hitung dampak tiap skenario dengan kalkulator (asumsi ROI marginal dinyatakan).
4. Sensitivitas: `variasi` pada spend/ROI kunci.

## Visual
Waterfall/comparison kontribusi, matrix spend × ROI, bull/base/bear hanya bila diminta.

## Output
Tabel ROI per channel → usulan realokasi (3 skenario, dampak) → rekomendasi, asumsi ROI marginal, risiko.

