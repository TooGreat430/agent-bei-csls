---
name: pricing-methods
bidang: Pricing analysis
judul: Metode penetapan harga
pemicu: menetapkan harga, cost-plus, value-based pricing, competitive pricing, Van Westendorp, conjoint, harga produk baru
---
# Metode penetapan harga (Pricing analysis)

## Data & sumber di ADK
Biaya per unit (user), harga kompetitor per liter (ask_retail_intelligence / ask_industry_intelligence), survei
WTP/Van Westendorp/conjoint dari file user.

## Langkah
1. Pilih metode sesuai data yang ada:
   - Cost-plus: `cost_plus` / `margin_to_price` (biaya + markup/target margin).
   - Competitive: koridor harga per liter kompetitor (`price_per_liter`, `price_index`); posisi premium/paritas/value.
   - Value-based: nilai ekonomi bagi pengguna (mis. interval ganti oli lebih panjang → biaya per km) — asumsi ditandai.
   - Van Westendorp: dari 4 pertanyaan survei (terlalu murah, murah, mahal, terlalu mahal) → kurva kumulatif,
     titik OPP/IPP/PMC/PME (hitung di analisis file / sandbox).
   - Conjoint: butuh desain & data survei; analisis di sandbox bila aktif, bila tidak jelaskan kebutuhan datanya.
2. Bandingkan hasil antar metode → rentang harga rekomendasi; cek margin outlet & HET.

## Output
Tabel hasil per metode → rentang harga rekomendasi + posisi vs kompetitor → asumsi & risiko.

