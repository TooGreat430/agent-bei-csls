---
name: price-elasticity
bidang: Pricing analysis
judul: Elastisitas harga
pemicu: elastisitas harga, dampak kenaikan harga, dampak penurunan harga, sensitivitas harga, volume vs harga
---
# Elastisitas harga (Pricing analysis)

## Data & sumber di ADK
Histori harga & volume per produk/periode: harga dari survei retail (ask_retail_intelligence) / file user, volume
dari sell-out (ask_sellout_intelligence). Catat periode promo & musiman.

## Langkah
1. Kendalikan promo & musiman (bandingkan periode sebanding; keluarkan periode promo/lebaran).
2. Hitung `elasticity` (q1, q2, p1, p2) untuk pasangan periode yang valid; bila banyak titik dan mode analis aktif,
   regresi log-log di sandbox. Sebut tingkat keyakinan (jumlah titik, faktor lain yang berubah).
3. Simulasi `price_change` (harga, volume, biaya/unit, perubahan %, elastisitas) + `variasi` beberapa skenario
   perubahan harga → volume, pendapatan, margin, perubahan volume impas.
4. Pertimbangkan posisi harga per liter vs kompetitor (`price_index`) dan respons kompetitor.

## Output
Elastisitas + keyakinan → tabel simulasi skenario harga → rekomendasi harga & risikonya.

