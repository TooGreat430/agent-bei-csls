---
name: channel-distributor
bidang: Sales acumen
judul: Analisa channel dan distributor
pemicu: distributor, sell-in, sell-out, coverage outlet, produktivitas outlet, stok distributor, fulfillment, channel
---
# Analisa channel dan distributor (Sales acumen)

## Data & sumber di ADK
- Sell-out: volume, fulfillment, Active Customer, kontribusi region/channel/produk/distributor →
  ask_sellout_intelligence (berdiri sendiri, tidak digabung per baris dengan sumber lain).
- Planogram: carry, ND, whitespace outlet per SR → ask_planogram_intelligence (disajikan berdampingan).
- Sell-in & stok distributor: dari file user bila ada.

## Langkah
1. Per distributor/region: `sell_through` (sell-out, stok awal, sell-in), `stock_cover`, `coverage` (outlet aktif ÷
   universe), `outlet_productivity` (volume ÷ outlet aktif), `achievement` vs target, `growth`.
2. Bandingkan antar wilayah; ranking & kuadran (coverage × produktivitas).
3. Risiko stok: cover terlalu tinggi (overstock) / rendah (OOS); fulfillment rendah.
4. Untuk segmentasi outlet berbasis transaksi → analisis_rfm.

## Visual
Scorecard distributor (heat_map), matrix coverage × produktivitas, trend volume.

## Output
Scorecard channel → distributor/region prioritas → aksi (coverage, aktivasi outlet, stok).

