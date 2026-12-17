# Marketing Insight Assistant — PT Pertamina Lubricants

Agent ADK di Vertex AI Agent Engine (Jakarta, `asia-southeast2`), terdaftar di Gemini Enterprise sebagai
**Marketing Insight Assistant**. Satu chat, tiga kemampuan yang berdiri sendiri:

| Kemampuan | Isi |
|---|---|
| **Data BigQuery** | Tanya-jawab lewat tiga Data Agent resmi tim data: **Retail**, **Industry**, dan **Planogram Marketing Intelligence**. Angka persis dari Data Agent, tabel + grafik, simpan sebagai insight |
| **Analisis silang Retail × Planogram** | Harga jual, margin outlet, carry, dan skor AV digabung per KIMAP → status Pemenang Kompetitif / Gap Eksekusi / Gap Ekonomi / Gap Harga / Double Jeopardy, white space, ancaman kompetitor. Hanya kombinasi ini; Industri tidak bisa digabung |
| **File unggahan (semua format)** | **CSV/Excel**: jenis dikenali (retail / industri / planogram / lainnya), **pengetahuan resmi Data Agent** diserap, angka dihitung pandas. **Dokumen** (PDF, Word, PowerPoint, teks, Markdown, HTML, gambar): isi dicerna, diringkas, jenisnya dikenali (laporan, prompt/metodologi, template), lalu agent mengusulkan langkah berikutnya |
| **Laporan** | **Visual otomatis (v3.7)**: deck PowerPoint (chart native)/PDF/HTML disusun Claude dari seluruh analisis di chat tanpa user menyebut isi, angka diperiksa kode. **Template**: Daya Saing Harga Retail, Daya Saing Harga Industri (B2B), **Kinerja Planogram PTPL vs Kompetitor**, **Competitive Battlefield (Retail × Planogram)** — PDF/PowerPoint/HTML. **Custom**: disusun Gemini 4 Argon dengan prompt laporan MIR (Retail Only / Industry Only / Planogram / Retail × Planogram), bisa mengikuti dokumen prompt/template unggahan, HTML gaya design system PTPL, DRAFT → revisi → approve FINAL |

Perpustakaan dokumen BEI/CSLS (data store, folder `ge-docs-datastore`, tanya-jawab dokumen) **sudah dihapus**
dari agent ini. Data store dan isi folder di GCP tidak disentuh, hanya tidak dipakai lagi.

## Arsitektur

```
Gemini Enterprise ──► marketing_insight_assistant (router, model cepat)
                        ├─ data_agent    (model cepat) ─► Data Agent Retail / Industry / Planogram (Conversational Analytics API)
                        │                                  + analisis silang Retail × Planogram (battlefield_data)
                        ├─ file_agent    (Gemini 4 Argon) ─► dokumen: ekstraksi teks (documents) · data: pandas + knowledge
                        └─ report_agent  (Gemini 4 Argon)
                              ├─ TEMPLATE ─► query BigQuery langsung / file ─► angka dihitung kode ─► PDF/PPTX/HTML
                              └─ CUSTOM   ─► tarik data dari Data Agent / file ─► prompt MIR + Argon ─► design system PTPL
                                             ─► pemeriksa angka ─► DRAFT ─► approve ─► FINAL
```

| Model | Dipakai untuk | Pengaturan |
|---|---|---|
| `gemini-3.5-flash` (`global`) | router, tanya-jawab data BigQuery | `LIB_MODEL_FAST`, `LIB_GEMINI_LOCATION` |
| `gemini-4-argon` (`asia-southeast1`) | analisis file, laporan custom, narasi laporan template | `LIB_MODEL_PRO`, `LIB_GEMINI_LOCATION_PRO` |

## Struktur folder

```
library_agent/
  agent.py, subagents/          root agent + data_agent, file_agent, report_agent
  prompts.py                    instruksi agent (ubah perilaku di sini)
  callbacks.py                  tangkap lampiran semua format, bersihkan request ke model, jawaban tidak kosong, cek angka
  documents.py                  kenali jenis file & ekstrak teks dokumen (PDF, DOCX, PPTX, TXT/MD, HTML)
  data_agent.py, knowledge.py   Data Agent (3 domain) & penyerapan pengetahuannya
  data_engine.py                analisis file (retail/industri/planogram/umum) + preset
  planogram_data.py             ND, AV, whitespace, KIMAP (dipakai template & preset analisis file)
  planogram_report.py           template Kinerja Planogram (6 halaman)
  battlefield_data.py           analisis silang Retail × Planogram per KIMAP (template, chat, laporan custom)
  battlefield_report.py         template Competitive Battlefield (struktur MIR V7, ±30 halaman, foto SKU sorotan)
  product_images.py             pustaka foto SKU di bucket (config/product_images/<brand>__<series>.jpg|png)
  custom_report.py              laporan custom: prompt MIR, Argon, pemeriksa angka, approve
  ptpl_design.py                renderer design system PTPL (HTML/PDF/PPTX)
  report_assets/
    ptpl_design_system.html     DESIGN SYSTEM PTPL (CSS + JS grafik) — satu sumber untuk semua laporan bergaya MIR
    custom_prompts/             retail.txt, industri.txt, planogram.txt, retail_planogram.txt — prompt laporan MIR
  price_*.py, dashboard_render.py, industry_*.py   template retail & industri (tidak berubah)
scripts/   update_agent.sh (redeploy di tempat), deploy_agent_engine.py, check_knowledge.py, enable_user_auth.py
setup/settings.json              nilai awal pengaturan tanpa deploy
tests/                           278 uji unit (tanpa GCP)
```

## Template planogram

Kuartal berjalan vs kuartal sebelumnya (default **Q3 2026 vs Q2 2026**, ubah lewat `planogram_default_period`).
Audiens: Management (C-level), Brand Owner, Sales Regional Manager.

| Hal | Isi |
|---|---|
| 01 Ringkasan | KPI carry PTPL, ND PTPL, gap AV, whitespace · ND per segmen (dumbbell) · temuan utama |
| 02 Sebaran outlet | Carry PTPL vs leader kompetitor per SR · ND per SR Q2→Q3 · tabel SR dengan momentum |
| 03 Viskositas | Perubahan ND terbesar · tabel 12 viskositas dengan carry terbesar |
| 04 Availability & visibility | KPI A/V · matriks KIMAP (rasio carry PTPL/leader × gap AV; DEFEND/EXPAND/FIX AV/FIX & EXPAND) · gap AV per SR |
| 05 Whitespace | Outlet whitespace per SR · komposisi per segmen · 10 KIMAP whitespace terbesar |
| 06 Rekomendasi | Temuan · Implikasi · Aksi · Owner · prioritas Sales Region |

Aturan hitung (sama dengan preset analisis file `planogram_nd`, `planogram_av`, `planogram_whitespace`):
- Sumber `ptpl-curated-prd.DATAMART.VM_PLANOGRAM`, periode dari `DT_PR`. Tidak memakai MIR_MASTERDATA.
- Carry = outlet unik (exposure, bukan market share). ND = carry / total carry semua brand di segmen + usage + viskositas yang sama.
- Satu outlet satu suara: baris berulang dirata-rata per kuartal × outlet × brand × series × viskositas × KIMAP.
- Head-to-head (AV, rasio carry, whitespace) hanya dalam `PAIR_KIMAP` yang sama; baris tanpa KIMAP tetap masuk sebaran & ND.
- Whitespace = outlet yang men-carry kompetitor di suatu KIMAP tetapi tidak men-carry PTPL di KIMAP itu.
- Momentum ND ±2 pp, gap AV ±0,10; carry total < 30 = sampel kecil. 2T dinormalisasi; NO VISCOSITY di PCO/Commercial dibuang.
- Narasi dari Argon dicek: kalimat dengan angka di luar data dibuang; jika gagal, dipakai narasi berbasis aturan.

## Template Competitive Battlefield (Retail × Planogram)

Disarikan dari laporan MIR "PTPL Competitive Battlefield Q3 2026 V7" (24 halaman) menjadi 6 halaman. Bagian yang
membutuhkan data di luar BigQuery (KLine CAGR, sellout mix, matriks portofolio) tidak dipakai.

| Hal | Isi |
|---|---|
| 01 Ringkasan | KPI jumlah status head-to-head · status per segmen (stack) · temuan utama |
| 02 Kategori | Exposure semua brand per Segmen × Usage × Viskositas · leader / 2nd · white space |
| 03 Head-to-head | Matriks keunggulan harga × gap AV · tabel cek Harga / Ekonomi / Rak + status + SR lemah |
| 04 Momentum | Kompetitor dengan pertambahan outlet terbesar (TRUE / DISTRIBUTION THREAT) · white space |
| 05 Sales Region | KIMAP double weakness per SR × segmen · ancaman utama per SR |
| 06 Action matrix | Diagnosis → sinyal → owner → aksi → metrik sukses · rekomendasi |

Aturan hitung (`battlefield_data.py`):
- Kunci gabung KIMAP (retail) = PAIR_KIMAP (planogram). Head-to-head = brand kompetitor dengan carry terbesar di KIMAP.
- Harga: HJ/L dari `SURVEY_PRODUCTS` (filter AVAILABILITY 1, outlier DATA USE, kemasan valid). Pembanding = brand
  head-to-head bila sampel ≥ `battlefield_min_price_n` (default 10), selain itu rata-rata kompetitor di KIMAP.
- ✓ Harga: PTPL lebih murah · ✓ Ekonomi: margin/L PTPL ≥ kompetitor · ✓ Rak: rasio carry ≥ 70% dan gap AV ≥ 0.
- Status: Pemenang Kompetitif · Gap Eksekusi · Gap Ekonomi · Gap Ekonomi + Eksekusi · Gap Harga · Double Jeopardy.
- Momentum kompetitor: TRUE THREAT (outlet ↑ & AV ↑), DISTRIBUTION THREAT (outlet ↑), CONVERSION WINDOW (outlet ↓ & AV ↓).
- Double weakness per SR: rasio carry < 70% DAN AV di bawah kompetitor utama di SR itu.

Sumber: BigQuery (default) atau dua file unggahan (`retail_file_id` + `planogram_file_id`).

## File unggahan

- **Semua format diterima.** CSV/Excel masuk analisis data. Format lain disimpan di `ge-docs-agent/doc-files/<chat>/`
  beserta teks hasil ekstraksinya (`documents.py`).
- Bentuk lampiran yang ditangani: `inline_data`, `file_data` (gs:// atau https://), dan artifact ADK
  (`[Uploaded Artifact: …]`). Jenis file dikenali juga dari isinya, jadi Excel tanpa nama/tipe tetap terbaca.
- **Request ke model dibersihkan** (`sanitize_request`): Gemini menolak Excel/Word/PowerPoint mentah, jadi setiap lampiran
  diganti teks — file data menjadi rujukan `f1`, dokumen yang baru diunggah menjadi isi teksnya (maks. 30.000 karakter,
  sisanya lewat `read_document`), dokumen lama menjadi rujukan `d1`. Gambar dan PDF scan pada giliran unggah dikirim
  apa adanya karena Gemini bisa membacanya.
- Dokumen bisa dipakai sebagai prompt/template laporan custom (`instruction_doc_id`). Angka laporan tetap hanya dari
  BigQuery atau file data.
- **File hasil PivotTable / header bertingkat** (mis. `Quarters → Qtr1/Qtr2/Qtr3 → Average of HTO`) dikenali otomatis:
  header digabung menjadi satu nama kolom (`Qtr1 · HTO (rata-rata)`), kolom pengelompokan yang kosong diisi ke bawah,
  angka dikonversi. Berlaku untuk Excel maupun CSV hasil konversi Gemini Enterprise.
- **Harga per liter otomatis**: bila nama produk memuat ukuran kemasan (`1 LITER`, `0.7 LITER`, `800 ML`), kolom
  `ISI_KEMASAN_L` dan `<kolom harga> /L` ditambahkan, dan agent diinstruksikan membandingkan harga memakai kolom /L
  (aturan Retail PTPL). Contoh Mesrania 2T Q3: per kemasan terlihat termahal, per liter justru termurah.
- **Laporan custom dari file format umum** langsung bisa dibuat: tabel kecil (≤ 300 baris) dikirim utuh ke model,
  tabel besar dikirim sebagai 100 baris contoh + ringkasan angka seluruh baris, ditambah analisis yang sudah dijalankan.
- **Template HTML dari user**: jika dokumen yang dirujuk `instruction_doc_id` adalah halaman HTML, laporan custom
  dibangun DI DALAM template itu (head, CSS, dan script template dipertahankan; model hanya menulis isi body dengan
  struktur & class template). Revisi dan approve tetap berlaku.
- Belum didukung: `.doc`/`.ppt` lama (minta simpan ulang sebagai DOCX/PPTX/PDF), skor kuantil khusus dari file unggahan (RFM sell-out
  dari BigQuery: pakai `analisis_rfm`, v3.6).

## Laporan visual otomatis (v3.7)

Keluhan klien: kemampuan baca & analisis sudah baik, tetapi **visualisasi & kreativitas laporan kurang** (deck ADK tanpa
grafik, sedangkan Claude Web menghasilkan deck lengkap). Sekarang user cukup bilang "buatkan laporan/PPT dari analisis
tadi" — **isi, alur, dan visual disusun sendiri**; user hanya ditanya format.

| Lapisan | Isi |
|---|---|
| Alat | `buat_laporan_visual` (pilihan utama semua permintaan laporan/deck dari analisis) · `revisi_laporan_visual` (masukan user) · jenis `visual` di `buat_laporan_sekaligus` |
| Bahan | `_gather_source` (sama dengan laporan custom: dokumen, file, BigQuery, Retail × Planogram) + jawaban analisis di chat + fakta chart insight + insight tersimpan |
| Perencana | `visual_report/planner.py`: Claude (cadangan Argon) menyusun storyboard JSON dari 19 komponen (ringkasan, kartu, papan skor, perbandingan, tren, waterfall, funnel, heatmap, tabel, SWOT, SMART, target KPI, aksi, roadmap, …), alur Minto/SCQA, judul = kesimpulan |
| Pemeriksa | angka di storyboard harus ada di data (selisih dua angka data boleh); angka **dibulatkan** atau **dikarang** → satu putaran revisi; angka kunci hasil analitik (`key_numbers`) wajib muncul |
| Jaring terakhir | angka kunci yang masih hilang → lampiran "angka kunci"; angka di luar data → halaman catatan pemeriksa; Claude gagal/terlambat → storyboard dibangun kode dari tabel data (tetap ber-chart); kegagalan total → pesan sopan tanpa istilah teknis |
| Mesin render | `visual_report/` (Tahap A): PPTX dengan **chart native** (bisa diedit), PDF, HTML — tata letak identik, teks tidak pernah meluap, tabel panjang berlanjut, chart dipotong → lampiran data lengkap |
| Angka asli | format angka **tidak pernah membulatkan** (desimal asli sampai 6 digit; `dec` = minimum untuk penyeragaman); % konversi funnel memakai angka sumber bila ada, bila dihitung kode 1 desimal; data laporan tidak lagi dibulatkan ke 2 desimal |
| Waktu | `visual_report_budget` (default 240 dtk, settings.json) termasuk tarik data; revisi hanya bila sisa waktu cukup; 1 laporan berat per pesan |

Laporan visual langsung FINAL (tanpa DRAFT/approve). `generate_custom_report` tetap untuk template/prompt laporan milik
user atau permintaan eksplisit "laporan custom". Uji sungguhan tanpa deploy (Cloud Shell):
`python scripts/check_visual_report.py [teks_analisis.txt]` → `visual_check/` (pptx/pdf/html + storyboard.json).
Semua agent kini juga diinstruksikan **tidak menampilkan istilah teknis** saat alat gagal (`prompts.NO_TECH_ERRORS`).

## Analisis RFM outlet sell-out (v3.6)

Alat `analisis_rfm` (data_agent & report_agent) menghitung **seluruh** metodologi "PTPL RFM Outlet Analysis — Master
Prompt v1.0" / "SR7 v5 Methodology & Report Guide" langsung dari `ptpl-curated-prd.DATAMART.SALES_OUT_DAILY`,
tanpa tanya-jawab Data Agent (yang hanya mengembalikan tabel ringkas ≤ 300 baris → bagian laporan "n/a").

- `rfm_engine.py`: SQL berparameter mengagregasi di BigQuery jadi **satu baris per Customer Code** (volume per bulan,
  region & tipe outlet dominan, himpunan seri produk per periode) + audit; cache gzip di bucket
  (`ge-docs-agent/rfm_cache/`, 12 jam) agar nasional + 7 region tidak query ulang. pandas menghitung R (band tetap),
  F/M (P20–P80 baseline **per region**; nilai = threshold → skor lebih tinggi), special case F=M=1, 12 segmen
  first-match + uji 125 kombinasi, momentum, matriks 12×12 baseline cohort (rekonsiliasi), Dataset Entrants terpisah,
  produk (top, growth comparable, penetrasi per segmen, adopsi/berhenti), Top 20 outlet, kuartal, audit.
- `rfm_report.py`: laporan HTML 8 section SR7 v5 (palet v5, SVG inline, matriks bisa digulir) — **angka & tabel dari
  kode**, Claude hanya menulis narasi (JSON terstruktur); kalimat dengan angka di luar data dibuang dan diganti
  narasi aturan. Plus Excel register (Outlet RFM Master, Snapshot, Migration Cohort, 125 Rule Validation, Scoring
  Reference, Data Audit; > 25.000 outlet: sheet snapshot digabung ke master).
- `region`: "" = nasional, "SR1".."SR7", daftar ("nasional, SR1"), **"semua" = nasional + SR1–SR7 dalam SATU panggilan**
  (data ditarik sekali, narasi Claude paralel 4 sekaligus dengan batas tunggu, unggah paralel, halaman paket
  `render_index` berisi perbandingan + semua link). Batas waktu internal `rfm_time_budget` (300 dtk): sisa cakupan
  dikembalikan sebagai `tertunda_batas_waktu` ("ketik lanjut"), tidak pernah timeout. Uji 52 rb outlet sintetis:
  8 laporan ±67 dtk di luar tarik data. Pengaturan opsional: `rfm_table`, `rfm_store_types`, `rfm_series_column`,
  `rfm_exclude_pattern`, `rfm_cutoff`, `rfm_footer_credit`, `rfm_time_budget`, `rfm_narrative_timeout`.
- Cek di Cloud Shell: `python scripts/check_rfm.py [--report SR7|nasional] [--cutoff 2026-09] [--refresh]`.

**Beberapa laporan berbeda dalam satu pesan** (`tools/batch_tools.buat_laporan_sekaligus`, data/files/report agent):
`laporan=["harga | period=2026-Q3", "planogram | period=2026-Q3", "custom | source=retail | request=…",
"rfm | region=semua"]` + `output_format`. Fungsi asli dijalankan paralel (6 thread, tanpa pembungkus per pesan) dengan
state per-thread yang digabung setelahnya (list = tambah item baru, `bq_pull_seq` = maks, ID tarikan bentrok diberi
nomor baru). Batas waktu `batch_time_budget` (300 dtk): yang belum selesai → `tertunda_batas_waktu`.

**Satu panggilan alat laporan berat per pesan** (`tools/rfm_tools.heavy_turn`): semua `generate_*`, `revise_custom_report`, dan
`analisis_rfm` maksimal satu per pesan user (penanda per invocation_id di proses + state sesi). Panggilan kedua →
status `deferred` ("ketik lanjut"). `generate_custom_report(source="sellout")` dengan kata RFM → status `redirect`
ke `analisis_rfm`. Latar: insiden DEADLINE_EXCEEDED 20 Nov 2026.

## Pemeriksa angka: pembulatan wajar (v3.5.2)

`rounding_ok`: angka bulat ke ribuan (≥ 10.000) atau ratusan (≥ 1.000) yang sesuai nilai data (dibulatkan/dipotong)
diterima — mis. "Rp 91.000" untuk 91.571. Laporan dengan gambar referensi: dilarang menyalin angka dari gambar; tulis
ulang menyebut penyebabnya; log mencatat jumlah gambar referensi, ukuran data, dan angka yang masih gagal.

## Jawaban tidak pernah kosong (v3.5.1)

Jawaban akhir = teks agent SETELAH pemanggilan tool terakhir (kalimat pembuka sebelum tool tidak dihitung). Bila model
berhenti tanpa jawaban (mis. setelah pemeriksa angka meminta revisi), `compose_fallback` menyusun jawaban dari hasil
giliran itu: jawaban Data Agent + chart insight (judul, sorotan, link) + file laporan; pesan internal
(`periksa_angka`, dll.) tidak ditampilkan. `create_chart` (satu grafik) tidak lagi diberikan ke agent — diganti
`buat_insight`; `save_data_insight` hanya bila user meminta.

## Insight minimal 3 chart (v3.5)

`buat_insight` melengkapi otomatis bila model memilih < 3 chart: `insight_charts.recommend` membaca bentuk tabel
(kolom periode, kategori, angka) dan menambah trend / heat map / peringkat / Pareto / sebaran / scatter yang relevan
(ditandai `otomatis`). Kategori berulang (mis. produk per SR) digabung (rata-rata, atau jumlah untuk ukuran aditif);
>20 kategori ditampilkan 10 teratas + 10 terbawah; pencilan (3×IQR) dipisahkan dari histogram & skala warna heat map
dan disebut di sorotan; awalan label yang sama (mis. "PERTAMINA ") dibuang; heat map gap harga Retail memakai warna
terbalik (gap negatif = PTPL lebih murah = hijau).

## Kerangka analisis Strategist Toolkit (v3.4)

Seluruh kerangka pptx *Overnight Strategist – Strategist Toolkit* tersedia sebagai skill (`skills/strategist.md`,
68 kerangka: Define, Split, Analyse kuantitatif & kualitatif, Insight, Story, Decide, Act) lewat `panduan_kerangka`,
dan kerangka visual digambar dengan `buat_diagram` (`strategy_diagrams.py`: panel, driver/hypothesis tree, 5 Whys,
yes/no flow, tabel & heat table, one pager, tri-column, chevron, gantt, 2×2/Eisenhower/ABCD, 3×3, from:to,
pyramid/Minto, decision tree, pros & cons, evaluation). Nilai harapan (decision tree) dan skor berbobot (evaluation)
**dihitung kode**. Agent memilih kerangka otomatis sesuai jenis pertanyaan: "kenapa" → driver tree + 5 Whys; "masalah
utamanya apa" → SCQ/Outcome + hypothesis; "apa yang harus dilakukan" → pros & cons / evaluation / decision tree +
Eisenhower; "bagaimana eksekusinya" → execution plan/chevron; "ringkas untuk management" → Minto + MECE / one pager.
Hipotesis & asumsi (bobot, skor, peluang yang bukan dari data) disebut asalnya. Diagram ikut menjadi bahan laporan.

## Insight otomatis + korelasi (v3.3) — Strategist Toolkit

Setiap tarikan data BigQuery / analisis file yang menghasilkan tabel otomatis dilengkapi beberapa chart insight
(`buat_insight`) dari katalog *Overnight Strategist – Strategist Toolkit* bagian ANALYSE: trend, comparison, mix,
distribution, candlestick, scatter, positioning (2×2), cumulative (Pareto 80/20), rank, waterfall, actual vs target,
heat map, profit margin, unit economics, cashflow, ROIC, marginal return, bull/bear (skenario, hanya bila diminta).
`insight_charts.py` mengolah data (urut, kumulatif, persentil, porsi, korelasi) dan **menghitung angka sorotan**; model
menulis headline (kesimpulan), takeaway "so what", dan menyusun jawaban Minto/SCQA (kesimpulan dulu). Setiap tarikan
diberi ID (`p1`, `p2`, … / analisis file `a1`, …; `daftar_data`). `korelasi_data` menghubungkan dua data lewat kolom
kunci yang setara (r Pearson & Spearman, n, scatter) — **hanya sumber yang sama atau Retail × Planogram**. Chart dibuka
lewat link (tampil langsung di chat bila `chat_inline_chart` dinyalakan dan Gemini Enterprise mendukung) dan dipakai
ulang sebagai bahan laporan custom.

## Melihat gambar unggahan (v3.2)

Gemini Enterprise tidak mengirim gambar di dalam pesan (hanya penanda teks; file disimpan sebagai artifact). Sejak
v3.2 agent memuat gambar itu (JPG/PNG/WEBP/WhatsApp Image; diperkecil ke 1568 px JPEG — `vision.py`) dan
melampirkannya ke model: otomatis pada giliran unggah, lewat `lihat_gambar` untuk gambar dari pesan sebelumnya, dan ke
penulis laporan custom lewat `gambar_referensi` (generate/revise) agar tata letak, pengelompokan, dan simbol pada
contoh gambar ditiru — angka tetap dari data. Pilihan gambar referensi disimpan per laporan untuk revisi berikutnya.

## Data Agent Sell-out (v3.1)

`Selling Out Intelligence` (`agent_e188b55c-…`, project `ptpl-land-dev`, `global`): volume sell-out, fulfillment,
Active Customer, kontribusi region/channel/distributor/produk. Tool `ask_sellout_intelligence`; laporan **custom saja**
(`source="sellout"`, prompt `custom_prompts/sellout.txt`); **berdiri sendiri** (tidak digabung dengan sumber lain).
Pengetahuan diserap otomatis dari definisi Data Agent, ditambah pengetahuan tim MIR tanpa deploy
(`python scripts/set_knowledge.py upload sellout panduan.md` → `config/knowledge/sellout.md`; berlaku juga untuk domain
lain). File unggahan dikenali sebagai sell-out bila ≥ 50% kolomnya ada di tabel BigQuery Data Agent tersebut.
Izin & langkah: `PANDUAN_SELLOUT.md`.

## Claude untuk tugas berat (v3.0) + skill file

| Bagian | Model |
|---|---|
| Router, tanya-jawab data BigQuery | Model cepat Gemini (jawaban data tetap dari Data Agent Google) |
| **Agent analisis file + skill, agent laporan, penulisan laporan & narasi** | **Claude (`claude-opus-5-5` @ `global`, Vertex AI)** |
| Cadangan bila Claude penuh / gagal | Gemini 4 Argon (lalu Argon global); user diberi catatan singkat sekali |

- Implementasi: `llm_claude.py` (`ClaudeVertex`, BaseLlm ADK: konversi teks, gambar/PDF, tool_use/tool_result,
  instruksi sistem, token untuk meteran) dan `report_engine._claude_first` untuk penulisan laporan.
- Saklar tanpa deploy: `python scripts/set_model.py claude|gemini` (`heavy_model` di settings.json).
- Uji sungguhan sebelum deploy: `python scripts/check_claude.py`.
- **Skill** (`library_agent/skills/*.md`, ditulis untuk konteks PTPL): `excel`, `powerpoint`, `word`, `edit_file`, `pdf`,
  `analisis_data`, plus panduan gaya umum. Dimuat agent dengan `muat_skill` sebelum bekerja di sandbox (Code Execution).
  Sandbox kini juga menerima file asli user (xlsx/pptx/docx/pdf) untuk diedit; file .xlsx/.pptx/.docx/.pdf hasil kerja
  diserahkan sebagai link, .txt/.md tetap diblokir. Laporan tetap lewat alat laporan (template PTPL).
- Panduan lengkap: `PANDUAN_CLAUDE_DAN_SKILL.md`.

## Model per langkah laporan (sebelum v3.0 / saat heavy_model = gemini)

| Langkah | Model | Cadangan saat kapasitas penuh |
|---|---|---|
| Agent analisis file & agent laporan (percakapan, memilih alat) | Gemini 4 Argon | Argon global → model cepat global → pesan "layanan padat" |
| **Menulis isi laporan** (custom HTML/PDF/PPTX, narasi template) | **Gemini 4 Argon** | **Argon global saja** (tidak turun ke model cepat) → pesan "coba lagi 1–2 menit" |
| Router & tanya-jawab data BigQuery | Model cepat | Model cepat global |

Laporan dari unggahan manual bisa dibuat langsung oleh agent analisis file (tanpa pindah agent), memakai base
template design system PTPL, dan memuat semua hasil analisis di chat: `analyze_data`, tabel/ekspor, dan hasil eksekusi
kode (`code_results`: ringkasan output + tabel CSV/XLSX buatan sandbox). Laporan tidak pernah diserahkan sebagai .txt.

- **Tawaran laporan setelah analisis selesai** (tidak memotong analisis): agent menutup jawaban dengan pertanyaan
  ya/tidak "Apakah Anda ingin saya buatkan laporan dari hasil analisis ini?". Laporan baru dibuat setelah user setuju;
  bila user tidak menyebut format, agent menanyakan HTML / PDF / PowerPoint (boleh beberapa); bila sudah menyebut
  (mis. "ya, PDF"), langsung dibuat. Tawaran tidak diulang bila ditolak/diabaikan.
- **Laporan dari data BigQuery yang sudah ditarik**: agent data punya alat laporan sendiri (tidak perlu dialihkan),
  menawarkan laporan (ya/tidak) setelah jawaban data selesai, dan laporan memakai data yang sudah ditarik di chat
  (`bq_pulls`) tanpa menarik ulang — kecuali butuh data tambahan.
- **Laporan dari dokumen hasil analisis** (TXT/PDF/Word yang dibawa user, mis. dari chat lain): `generate_custom_report`
  dengan `source="dokumen"`; angka diambil dan diperiksa terhadap isi dokumen itu.
- **Tidak ada TXT dari sandbox**: hanya file data/grafik (`.csv .xlsx .png .jpg .svg .json …`) yang diserahkan;
  file `.txt/.md` dari kode diblokir di level kode, dan agent diarahkan membuat laporan lewat alat laporan.

## Format laporan

Semua laporan tersedia dalam **HTML, PDF, dan PowerPoint**. Bila user belum menyebut format, agent menanyakannya
(boleh lebih dari satu, mis. "PDF dan PowerPoint") dan setelah laporan jadi menyebut bahwa format lain bisa dibuat.

| Laporan | HTML | PDF / PowerPoint |
|---|---|---|
| Template (Retail, Industri, Planogram, Battlefield) | Ya | Ya — dirender langsung dari data |
| Custom (design system PTPL) | Ya — asli | Ya — HTML dikonversi komponen per komponen (KPI, grafik, tabel, insight, catatan) ke renderer PDF/PPTX yang sama dengan template |
| Custom dengan **template HTML milik user** | Ya — desain template | Ya — isi sama, tampilan disusun ulang bergaya PTPL (tidak identik dengan template) |

Laporan custom yang sudah ada bisa dibuat dalam format lain tanpa ditulis ulang (`konversi_laporan_custom`);
approve menerbitkan FINAL dalam semua format yang dipilih.

## Laporan custom

1. Data ditarik dulu: dari Data Agent (1–3 pertanyaan yang disusun agent dari permintaan user), dari kedua Data Agent
   + analisis silang hitungan kode (sumber `retail_planogram`), atau dari file (analisis standar + hasil analisis &
   insight di chat). Dokumen unggahan dapat ditambahkan sebagai instruksi (`instruction_doc_id`).
2. Prompt `report_assets/custom_prompts/<domain>.txt` diisi permintaan user + data. Bagian **FORMAT OUTPUT** diganti
   saat dijalankan: model menulis **hanya isi halaman**, lalu kode membungkusnya dengan `ptpl_design_system.html`.
   Hasilnya: CSS/JS grafik tidak pernah rusak dan token keluaran Argon jauh lebih hemat.
3. Pemeriksa angka mencocokkan angka di teks dan grafik dengan data sumber. Jika ada yang tidak cocok, Argon menulis
   ulang sekali; jika masih ada, laporan diberi catatan pemeriksa di halaman terakhir.
4. Status **DRAFT** → user mengetik *approve* → terbit versi **FINAL** (label "FINAL · Disetujui <user> · <tanggal>").
   Masukan revisi → ditulis ulang dengan data yang sama.

Mengubah prompt custom: edit file di `report_assets/custom_prompts/`, lalu redeploy. Bagian FORMAT OUTPUT di file
boleh dibiarkan (selalu diganti otomatis).

## Analisis berbasis kode (Agent Engine Code Execution) — MATI secara default

Untuk analisis file yang bebas (metodologi dari user seperti prompt RFM, perhitungan khusus, file output sesuai
permintaan), agent analisis file bisa menulis dan menjalankan Python di **sandbox terisolasi** Agent Engine Code
Execution: tanpa internet, tanpa kredensial, hanya melihat file data chat (Excel dikonversi ke CSV per sheet).
Sandbox dibuat di bawah resource agent ini sendiri (region sama, `asia-southeast2`), satu per chat, TTL 30 menit.

| Pengaman | Pengaturan (`settings.json`) |
|---|---|
| Saklar fitur | `code_execution_enabled` (default `false`) |
| Hanya user tertentu | `code_execution_users` (daftar ID user GE; kosong = semua user bila fitur menyala) |
| Batas langkah per pesan | `code_execution_max_steps` (default 25), lalu agent melapor & bertanya |
| **Batas biaya harian** | `code_execution_daily_budget_usd` (default 5) — dari meteran; tercapai → eksekusi berhenti sampai besok |
| Umur sandbox | `code_execution_ttl_seconds` (default 1800) |
| Tarif meteran | `price_*` (USD per 1 juta token / per jam) — sesuaikan dengan harga resmi |

**Meteran biaya** (`usage.py`) mencatat setiap panggilan model (token input/cache/output/thinking) dan setiap eksekusi
sandbox, per hari & per user, di `ge-docs-agent/usage/YYYY-MM-DD.json`. Lihat dengan `python scripts/usage_report.py`.
Angkanya estimasi; tagihan resmi tetap di Cloud Billing.

Uji end-to-end sandbox: `python scripts/check_code_execution.py`. Panduan uji coba: `PANDUAN_UJI_COBA_CODE_EXECUTION.md`.

## Ekspor Excel hasil analisis file (tanpa Code Execution)

Setiap `analyze_data` di chat dicatat (`file_analyses`, dengan `analisis_id`). Tool `ekspor_excel` menjalankan ulang
rencana analisis itu dengan kode baku yang sama **tanpa batas baris tampilan** (mis. 5.918 outlet SR1, bukan Top 50),
lalu menulis satu workbook multi-sheet: sheet *Keterangan* (isi tiap sheet, sumber file, jumlah baris, baris yang
dikecualikan aturan data) + satu sheet per analisis (header berwarna, baris judul dibekukan, filter, lebar kolom
otomatis). File disimpan di folder laporan dan dibagikan sebagai link. Agent dilarang menyuruh user menjalankan
Python/script sendiri.

## Batas pemakaian harian / bulanan (notifikasi ke user)

Dari meteran biaya (`usage.py`: estimasi token model + sandbox, USD; file `usage/YYYY-MM-DD.json` dan
`usage/YYYY-MM.json`). Atur tanpa deploy: `python scripts/set_budget.py set --harian 10 --bulanan 150`.

| Kondisi | Yang dialami user |
|---|---|
| Pemakaian ≥ `budget_warn_pct` (default 80%) dari batas harian/bulanan | Info satu kali per chat per hari di akhir jawaban: persentase terpakai dan kapan batas berlaku |
| Batas tercapai, cakupan `berat` (default) | Pembuatan laporan & analisis berbasis kode ditolak dengan pesan jelas ("sampai besok 00.00 WIB" / "awal bulan depan"); tanya-jawab tetap jalan |
| Batas tercapai, cakupan `semua` | Seluruh agent membalas pesan batas tanpa memanggil model |

Batas `0` = tidak dibatasi (default). Biaya Data Agent BigQuery (Conversational Analytics) dan lisensi GE tidak
termasuk meteran ini. Kuota per menit dari Google (429) berbeda: itu ditangani coba ulang + cadangan endpoint.

## Ketahanan kapasitas model (429 RESOURCE_EXHAUSTED)

Penulisan laporan: coba ulang sekali setelah 4 detik, lalu Argon `global` (tetap Argon). `update_agent.sh` tidak lagi
menimpa `LIB_GEMINI_LOCATION_PRO`; untuk menjadikan Argon global sebagai utama:
`NEW_GEMINI_LOCATION_PRO=global bash scripts/update_agent.sh`.

Jika endpoint model utama penuh (429/503), panggilan yang sama otomatis dicoba ke daftar cadangan `model_fallbacks`
(default `pro@global`, lalu `fast@global`; "pro"/"fast" = `LIB_MODEL_PRO`/`LIB_MODEL_FAST`). Jika semuanya penuh, agent
membalas "layanan model sedang padat, kirim ulang dalam 1–2 menit" — bukan error 400 yang membuat chat macet.
Endpoint `global` dapat memproses di region mana pun; kosongkan `model_fallbacks` bila PTPL mensyaratkan region tetap.
Log: `Kapasitas model penuh …` / `Memakai model cadangan …`.

Tracing (Cloud Trace) dimatikan secara default (`LIB_ENABLE_TRACING=false`) karena service account belum punya role
Cloud Trace Agent (log `Failed to export span … 403`). Untuk menyalakan: beri role `roles/cloudtrace.agent` ke service
account di `ptpl-land-dev`, set `LIB_ENABLE_TRACING=true` di `.env`, lalu redeploy.

## Pengaturan tanpa deploy

`gs://ptpl-ge-bucket/ge-docs-agent/config/settings.json` — edit lewat Konsol (Download → edit → Upload, timpa).
Berlaku maks. 5 menit kemudian. `update_agent.sh` menambahkan kunci baru tanpa menimpa nilai yang sudah Anda ubah.

| Pengaturan | Fungsi |
|---|---|
| `agent_name`, `company_name` | Nama agent & perusahaan |
| `data_agent`, `data_agent_industry`, `data_agent_planogram` | ID Data Agent retail / industri / planogram |
| `price_table`, `industry_table`, `planogram_table` | Tabel BigQuery untuk laporan template |
| `planogram_default_period` | Kuartal default template planogram (mis. `2026-Q3`; pembanding = kuartal sebelumnya) |
| `planogram_carry_ratio_line` | Garis kuadran rasio carry PTPL/leader (default 70) |
| `planogram_min_carry` | Batas "sampel kecil" (default 30) |
| `battlefield_min_price_n` | Sampel harga minimum per sisi untuk perbandingan harga Retail × Planogram (default 10) |
| `hero_products`, `status_aman_below`, `status_kritis_above` | Dashboard retail |
| `industry_htd_column`, `industry_focus_products`, `industry_competitors`, `industry_segment_column`, `industry_segments` | Laporan industri |
| `model_fallbacks` | Cadangan saat kapasitas model penuh, format `model@lokasi` (default `pro@global`, `fast@global`) |
| `data_auth_mode`, `data_auth_id` | `service_account` (dipakai) atau `user` (OAuth, lihat `PANDUAN_OAUTH_BIGQUERY.md`) |
| `max_file_mb` | Batas ukuran file CSV/Excel |

## Panduan

| File | Isi |
|---|---|
| `PANDUAN_REDEPLOY.md` | Redeploy di tempat versi ini, langkah demi langkah, termasuk update deskripsi di GE dan uji |
| `PANDUAN_IAM.md` | Izin yang perlu diberikan admin project untuk planogram dan Gemini 4 Argon |
| `PANDUAN_OAUTH_BIGQUERY.md` | Opsional: data BigQuery atas nama user |

## Uji lokal

```bash
python -m unittest discover tests      # 278 uji, tanpa GCP
```

## Log diagnostik (unggahan file & error)

Setiap pesan mencatat bentuk lampirannya (`user_content parts`) dan setiap error di Cloud Logging:

```bash
gcloud logging read 'resource.type="aiplatform.googleapis.com/ReasoningEngine"
  AND resource.labels.reasoning_engine_id="5516874359156768768"
  AND (severity>=ERROR OR textPayload:"user_content parts" OR jsonPayload.message:"user_content parts")' \
  --project=ptpl-land-dev --freshness=2d --limit=40 \
  --format="value(timestamp,severity,textPayload,jsonPayload.message)"
```

`user_content parts` menunjukkan apakah lampiran datang sebagai `inline_data`, `file_data` (beserta URI-nya), atau
teks `[Uploaded Artifact: …]`. Ketiganya ditangani; jika muncul bentuk lain, kirim baris log tersebut ke tim teknis.
