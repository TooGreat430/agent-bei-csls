---
name: market-sizing
bidang: Marketing intelligence
judul: Market sizing (TAM, SAM, SOM)
pemicu: market size, ukuran pasar, TAM, SAM, SOM, potensi pasar, top-down, bottom-up
---
# Market sizing (TAM, SAM, SOM) (Marketing intelligence)

## Data & sumber di ADK
- Top-down: data industri publik (konsumsi pelumas nasional, populasi kendaraan Gaikindo/AISI/BPS, laporan
  asosiasi) → riset_web (sebut sumber & tahun).
- Bottom-up: populasi kendaraan/mesin × frekuensi ganti oli × liter per ganti (× harga/L dari survei retail);
  B2B: jumlah unit alat berat/armada × konsumsi.
- Posisi PTPL: volume sell-out (ask_sellout_intelligence) untuk SOM saat ini.

## Langkah
1. Definisikan pasar: produk (MCO/PCO/Commercial/B2B), wilayah, periode, satuan (liter/KL atau Rupiah).
2. Top-down: TAM dari angka publik → SAM (porsi yang bisa dilayani: segmen, channel, wilayah) → SOM (porsi
   realistis 3–5 tahun) dengan `tam_sam_som`; tiap % adalah ASUMSI dengan alasan.
3. Bottom-up: `market_size_lubricant` (kendaraan, ganti oli/tahun, liter/ganti, harga/L) atau `market_size`.
4. Rekonsiliasi: bandingkan dua pendekatan; jelaskan selisih; berikan rentang (rendah–dasar–tinggi) dengan
   `variasi` pada asumsi paling sensitif.

## Visual
Funnel TAM→SAM→SOM, tabel asumsi (nilai, sumber, keyakinan), chart rentang.

## Output
Angka TAM/SAM/SOM (liter & Rupiah bila ada harga) + rentang → tabel asumsi & sumber → implikasi strategis.

