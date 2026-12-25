---
name: data-analysis
bidang: Marketing intelligence
judul: Analisa data (Excel/CSV)
pemicu: analisa data, olah Excel, CSV, pivot, korelasi, visualisasi, outlier, profil data
---
# Analisa data (Excel/CSV) (Marketing intelligence)

## Data & sumber di ADK
File unggahan: profile_data_file → set_data_type (bila perlu) → analyze_data (pivot/cross-tab/filter/per liter),
find_join_keys untuk menggabung file; korelasi_data; buat_insight (≥3 chart). Data BigQuery: alat ask_* lalu
daftar_data/buat_insight. Mode analis (sandbox) bila aktif untuk user: muat_skill "analisis_data" + jalankan_python.

## Langkah
1. Kualitas data: kolom & tipe, periode, nilai kosong, duplikasi kunci, baris total/subtotal, satuan (L/KL/kemasan).
   Laporkan dan minta keputusan bila ada pilihan.
2. Agregasi sesuai pertanyaan bisnis (pivot per dimensi), rasio per liter, YoY periode sebanding (`growth`).
3. Pola & outlier: ranking, distribusi, korelasi (sebut: korelasi ≠ sebab), segmentasi sederhana.
4. Visualisasikan dengan buat_insight; headline = kesimpulan.

## Output
Insight berangka (3–5) → tabel pendukung → rekomendasi; tawarkan file Excel (export) / laporan.

