---
name: trend-research
bidang: Marketing intelligence
judul: Riset tren dan industri
pemicu: tren industri, tren pasar, berita terbaru, regulasi, kondisi industri pelumas, EV, riset web
---
# Riset tren dan industri (Marketing intelligence)

## Data & sumber di ADK
`riset_web(topik, fokus)` — Google Search, mengembalikan ringkasan + daftar sumber (URL). Bila
`riset_web` tidak tersedia/nonaktif, katakan terus terang dan minta user mengunggah dokumen/artikel.
Data internal (BigQuery) untuk menguji relevansi tren ke kinerja PTPL.

## Langkah
1. Pertajam topik, wilayah (Indonesia/ASEAN), periode (mis. 12 bulan terakhir).
2. Jalankan riset_web (boleh 2–3 sudut: pasar/regulasi, teknologi (EV, spesifikasi API/JASO), kompetitor).
3. Nilai kredibilitas & tanggal tiap sumber; pisahkan FAKTA vs OPINI/PROYEKSI; buang yang tidak bersumber.
4. Kaitkan ke PTPL: dampak ke segmen/produk, sinyal yang bisa dicek di data internal (tawarkan menariknya).

## Visual
Tabel tren (tren, bukti, sumber+tanggal, dampak ke PTPL, keyakinan), horizon/timeline (buat_diagram).

## Output
Ringkasan tren berurutan dampak → implikasi PTPL → daftar sumber (judul + link). Angka web wajib bersumber.

