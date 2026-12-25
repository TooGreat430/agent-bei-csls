---
name: voice-of-customer
bidang: Consumer behaviour
judul: Analisa suara konsumen
pemicu: ulasan, review, komplain, keluhan, sentimen, survei terbuka, feedback pelanggan, NPS, tema
---
# Analisa suara konsumen (Consumer behaviour)

## Data & sumber di ADK
Teks umpan balik dari file/dokumen user (ulasan, komplain, jawaban terbuka survei); skor NPS bila ada.

## Langkah
1. Anonimkan (hapus nama, telepon, alamat, plat nomor) sebelum dikutip.
2. Kelompokkan tema (kualitas oli, harga, ketersediaan, kemasan/keaslian, layanan bengkel, distribusi) — bila
   mode analis aktif, hitung frekuensi tema di sandbox; bila tidak, jelaskan cakupan sampel yang dibaca.
3. Sentimen per tema (positif/netral/negatif) dan frekuensi (dihitung, bukan perkiraan); `nps` bila ada skor.
4. Prioritas = frekuensi × keparahan × dampak bisnis; contoh kutipan anonim per tema.

## Output
Tabel tema prioritas (frekuensi, sentimen, contoh kutipan) → akar masalah dugaan (HIPOTESIS) → aksi.

