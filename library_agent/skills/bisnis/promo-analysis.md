---
name: promo-analysis
bidang: Pricing analysis
judul: Analisa promosi dan diskon
pemicu: promo, diskon, uplift, kanibalisasi, profitabilitas promo, trade promo, program outlet
---
# Analisa promosi dan diskon (Pricing analysis)

## Data & sumber di ADK
Penjualan baseline & saat promo (sell-out per periode/area/produk → ask_sellout_intelligence atau file), margin per
unit, biaya promo, produk yang berpotensi terkanibal; TOV/trade promo retail (ask_retail_intelligence).

## Langkah
1. Estimasi baseline (rata-rata periode sebanding tanpa promo / area kontrol). Sebut metodenya.
2. `promo_uplift` (baseline, saat promo).
3. Kanibalisasi: penurunan produk lain/periode setelah promo (pull-forward) → nilai margin terkanibal.
4. `promo_profit` (unit baseline & promo, margin, kanibalisasi, biaya) dan `promo_breakeven_uplift`
   (diskon %, margin %) untuk cek kelayakan.
5. Bandingkan antar promo/area; rekomendasi lanjut/ubah/hentikan.

## Output
Tabel untung-rugi per promo → uplift vs uplift impas → rekomendasi desain promo berikutnya.

