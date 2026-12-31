# Marketing Insight Assistant — ADK agent untuk PT Pertamina Lubricants (PTPL)

Vendor: tim mii.co.id (Jason Kusuma). Klien: tim MIR PTPL (user NON-IT). Bahasa ke user & dokumen: **Indonesia**.
Agent ADK di Agent Engine, dipakai lewat **Gemini Enterprise (GE)**. Versi terakhir: **v3.8** (25 skill analisis bisnis; v3.7.2 battlefield V7 + foto SKU).
Detail lengkap: `README.md` (fitur per versi), `PANDUAN_DEPLOY_V3.8.md` (deploy terbaru + uji `scripts/check_v38.py`; v3.6/v3.5 untuk riwayat), `PANDUAN_SELLOUT.md`,
`PANDUAN_CLAUDE_DAN_SKILL.md`. Pengetahuan non-kode di `docs/knowledge/`: `keputusan.md` (keputusan + alasan per
versi), `insiden.md` (riwayat error & log), `biaya_sizing.md` (sizing & tarif), `klien.md` (konteks & ekspektasi
klien). Baca hanya bila tugasnya butuh; perbarui file terkait saat ada keputusan/insiden baru.
**Kelanjutan sesi chat sebelumnya**: riwayat percakapan lengkap ada di `riwayat-chat/` (lokal, TIDAK di-commit).
Mulai dari `riwayat-chat/03_sesi_2026-11-11_v3.0-v3.5.2.md` (kronologi terakhir + pekerjaan terbuka). Transkrip
lengkap 01/02 (±4 MB) jangan dibaca seluruhnya — cari dengan grep kata kunci bila butuh detail lama.

## Infrastruktur (tetap)
- Project `ptpl-land-dev` (no. 37078813825). Agent Engine: `projects/37078813825/locations/asia-southeast2/reasoningEngines/5516874359156768768`
- SA agent: `service-37078813825@gcp-sa-aiplatform-re.iam.gserviceaccount.com` (mode data `service_account`)
- Bucket `gs://ptpl-ge-bucket`, folder `ge-docs-agent/` (settings `config/settings.json`, meteran `usage/`,
  pengetahuan tambahan `config/knowledge/<domain>.md`, laporan `reports/`)
- Repo GitHub `TooGreat430/agent-bei-csls`; edit di VS Code laptop (Claude Code) → commit & push → di Cloud Shell
  `~/agent-bei-csls` (`.venv`): `git pull` lalu deploy. Perintah yang butuh GCP (log, check_*, deploy) di Cloud Shell.
- Data Agent (global): Retail `agent_4df3074b-…`, Industri `agent_04f517f4-…`, Planogram `agent_5f69a707-…`,
  Sell-out `agent_e188b55c-e61b-4c3f-9f91-3c97a54a6d4a` (tabel `ptpl-curated-prd.DATAMART.SALES_OUT_DAILY`,
  `pertamina-lubricants-project.STAGING.{AC_PARAMETER,TARGET_AO_SO_INDUSTRY,TARGET_AO_SO_RETAIL}`)
- Model: router & tanya-jawab data = Gemini Flash (`gemini-3.5-flash` @ global); **tugas berat** (analisis file,
  skill, laporan) = **Claude `claude-opus-5-5` @ `global`** (Vertex AI) dengan cadangan **Gemini 4 Argon**.
  Claude hanya tersedia di lokasi global/us/eu. Saklar tanpa deploy: `python scripts/set_model.py claude|gemini`.
- Code Execution (sandbox) aktif hanya untuk `jason.kusuma@mii.co.id`, `mirptpl@gmail.com`.

## Peta kode (`library_agent/`)
- `agent.py` root router → `subagents/data.py` (Flash, Data Agent BQ + insight + laporan),
  `subagents/files.py` (Claude, file unggahan, sandbox, skill), `subagents/report.py` (Claude, laporan)
- `prompts.py` semua instruksi agent (+ `model_note()` komposisi model aktif) · `callbacks.py` lampiran GE,
  `sanitize_request`, lampiran gambar ke model, `verify_numbers` (pemeriksa angka), `fallback_reply`/`compose_fallback`
- `llm.py` (PinnedGemini, cadangan 429) · `llm_claude.py` (ClaudeVertex: konversi ADK↔Anthropic, cadangan Argon,
  `create_sync/async` tahan beda versi SDK) · `report_engine.py` (`_claude_first`, `_with_fallback`)
- `data_agent.py` (DOMAINS retail/industri/planogram/sellout) · `knowledge.py` (serap definisi Data Agent,
  `table_refs`, `extra_knowledge`) · `data_engine.py` (CSV/Excel, pivot, per liter, `run_plan`)
- `insight_charts.py` (18 chart katalog Strategist Toolkit + fakta dihitung kode + `recommend`) ·
  `strategy_diagrams.py` (diagram kerangka; nilai harapan & skor berbobot dihitung kode) · `vision.py` (gambar)
- `tools/`: `data_tools`, `file_tools`, `report_tools`, `export_tools`, `code_tools` (sandbox + `muat_skill`),
  `doc_tools` (`lihat_gambar`), `chart_insight_tools` (`daftar_data`, `buat_insight`, `korelasi_data`),
  `strategy_tools` (`panduan_kerangka`, `buat_diagram`)
- `skills/*.md` (excel, powerpoint, word, edit_file, pdf, analisis_data, strategist = 68 kerangka pptx)
- `rfm_engine.py` (RFM sell-out: SQL agregasi per outlet + cache bucket + hitung metodologi SR7 v5) · `rfm_report.py`
  (HTML 8 section + narasi Claude terperiksa) · `tools/rfm_tools.py` (`analisis_rfm`, `heavy_turn` = 1 panggilan berat/pesan)
  · `tools/batch_tools.py` (`buat_laporan_sekaligus`: beberapa laporan paralel + batas waktu)
- `visual_report/` (v3.7) mesin laporan visual: `theme`/`prims`/`charts`/`components` (19 komponen) → `build` (Deck, slide
  lanjutan, lampiran, deck darurat) → `render_pptx` (chart native)/`render_pdf`/`render_html`; `quality` (review, coverage);
  `planner` (storyboard Claude, `key_numbers`, `Pool` pemeriksa angka, 1 revisi, `fallback_storyboard`, `make_report`)
  · `tools/visual_report_tools.py` (`buat_laporan_visual`, `revisi_laporan_visual`; bahan dari `report_tools._gather_source`)
  · `tools/template_mod.py` (template baku + `modifikasi` user → dataset template → perencana visual; gagal → template baku)
- `battlefield_data.py` + `battlefield_report.py`: template Battlefield = struktur MIR V7 (cover, 01 C-Level, 02 Brand Owner
  per segmen, 03 Sales Region; indeks prioritas P1–P4) · `product_images.py` + `scripts/set_product_image.py`: foto SKU
  produk sorotan: unggahan chat (`foto_produk`) → pustaka `config/product_images/` → crop tervalidasi Visual Merchandiser
  (project `visual-merchandiser-432308`, butuh IAM baca) → kotak kosong; harga = survei. Cek: `set_product_image.py cek`
  · `battlefield_dims.py` (P03D 5 dimensi: KLine CAGR statis + SO Mix sell-out BQ/Data Agent, cache, cek
  `scripts/check_so_mix.py`) · `battlefield_template.py` (v3.8.3 cetakan: contoh HTML user + master prompt + modifikasi →
  halaman ditulis ulang paralel oleh Claude dengan data kode, `svg_scatter`, pemeriksa angka per halaman) · tema V7 (`ptpl_design.THEMES["v7"]`, footer "GE MIR-PTPL Analysis") · `battlefield_extra.py` (kebutuhan di luar template →
  bagian "04 · Analisis Tambahan" terpisah) · `marketplace.py` (harga/L marketplace dari file/tabel user, ditanyakan dulu)
- **Skill bisnis (v3.8)**: `skills/bisnis/*.md` (25 skill + `_aturan.md`) · `tools/business_tools.py` (`muat_skill_bisnis`,
  `daftar_skill_bisnis`, `kalkulator_bisnis` → `business_calc.py` 43 rumus, `riset_web` → `web_research.py` Google Search,
  saklar `web_research_enabled`) · `subagents/business.py` (Claude, analisis bisnis tanpa lampiran)
- `custom_report.py` + `report_assets/custom_prompts/*.txt` (prompt MIR per domain) · `ptpl_design.py`, `html_convert.py`
- `usage.py` meteran & batas biaya · `config.py` (`live()` = settings.json, cache 5 menit)

## Aturan bisnis & keputusan (JANGAN dilanggar)
- **Angka bisnis dihitung kode / berasal dari hasil tool, bukan model.** Pemeriksa angka aktif di chat & laporan.
  Pembulatan wajar ke ratusan/ribuan diterima. Jangan menyebut "80% akurat" ke klien.
- Laporan: HTML/PDF/PPTX (atau DOCX lewat skill), template PTPL; **tidak pernah TXT/MD**. Tawarkan laporan (ya/tidak)
  setelah analisis; tanyakan format bila belum disebut. **Default = `buat_laporan_visual`** (isi disusun sendiri, user
  tidak ditanya isi; langsung final). Laporan custom (template/prompt milik user): DRAFT → approve → konversi.
  **Template baku + catatan modifikasi user** (pisah halaman PCO/MCO, metrik per produk, jenis chart, audiens) →
  tool template dengan `modifikasi=...`; DILARANG menolak ("template tetap") atau mengalihkan ke laporan custom.
- **Angka tidak pernah dibulatkan** di laporan (desimal asli; `theme.fmt` dec = minimum). Angka kunci hasil analitik
  wajib masuk laporan (pemeriksa + lampiran angka kunci).
- **Tidak ada error teknis ke user**: setiap fitur punya jalur cadangan; pesan gagal tanpa istilah teknis
  (`prompts.NO_TECH_ERRORS`, `callbacks.ERROR_TEXT`).
- Gabungan/korelasi data: **hanya sumber yang sama atau Retail × Planogram**. Sell-out & Industri berdiri sendiri.
- Insight otomatis tiap tarikan/analisis: **minimal 3 chart** (dijamin kode), headline = kesimpulan, sorotan dari
  `fakta`, takeaway, link. Jawaban gaya Minto/SCQA. Kerangka Strategist dipilih sesuai jenis pertanyaan
  ("kenapa" → driver tree + 5 Whys; "apa yang dilakukan" → evaluation/decision tree + Eisenhower; dst.).
  Hipotesis/asumsi wajib ditandai. Bull/bear hanya bila diminta.
- Retail: gap harga negatif = PTPL lebih murah (baik); bandingkan harga **per liter**. Industri: gap % positif = kompetitif.
- Gambar referensi: tiru bentuk, **jangan salin angka dari gambar**.
- RFM outlet sell-out → `analisis_rfm` (dihitung kode dari BigQuery), BUKAN laporan custom / Data Agent. Satu pesan =
  maksimal satu panggilan alat laporan berat; banyak region = SATU panggilan `analisis_rfm(region="semua")`.
  Beberapa laporan berbeda = SATU panggilan `buat_laporan_sekaligus` (paralel). User (tim MIR) ingin hasil instan
  seperti Claude — jangan memaksa user meminta satu per satu.
- User non-IT → hasil berupa file siap pakai, bukan kode. `save_data_insight` hanya bila user meminta.

## Batasan platform yang sudah diketahui
- GE **tidak menampilkan gambar** dari agent ADK (muncul `asc_slot://`) → chart dikirim sebagai link
  (`chat_inline_chart` = false). GE mengirim lampiran sebagai penanda teks + artifact, bukan inline.
- Argon sering 429 (kuota TPM) → cadangan global; Data Agent umumnya mengembalikan tabel agregat (≤300 baris disimpan).
- Flash lemah untuk insight/kerangka di jalur BigQuery (opsi tertunda: alihkan pertanyaan analisis dalam ke Claude).

## Alur kerja pengembangan
- Uji (tanpa GCP, stub di `tests/_stubs.py`): `python -m unittest discover tests` — **semua harus lulus**;
  tambahkan uji untuk setiap perubahan perilaku.
- Uji sungguhan Claude: `python scripts/check_claude.py`; pengetahuan Data Agent: `python scripts/check_knowledge.py`.
- Deploy: `find . -name __pycache__ -prune -exec rm -rf {} + && bash scripts/update_agent.sh` (sekali, jangan Ctrl+C).
  Opsi: `NEW_GEMINI_LOCATION_PRO=global`, `NEW_MODEL_CLAUDE=…`, `NEW_CLAUDE_REGION=…`.
- Operasi tanpa deploy: `scripts/usage_report.py`, `set_budget.py`, `code_execution_switch.py`, `set_model.py`,
  `set_knowledge.py upload <domain> file.md`.
- Log: `gcloud logging read 'resource.type="aiplatform.googleapis.com/ReasoningEngine" AND
  resource.labels.reasoning_engine_id="5516874359156768768"' --project=ptpl-land-dev --freshness=1d --limit=50`.
- Rollback: tag git `cadangan-v*` + `settings.cadangan-*.json` di bucket (lihat panduan deploy).
- Jangan ubah `settings.json` di bucket atau IAM tanpa konfirmasi user. Jangan commit kredensial.

## Preferensi user
- Panduan langkah demi langkah: **tanyakan semua info yang dibutuhkan di awal**, lalu beri langkah lengkap berurutan.
- Jawaban ringkas, Bahasa Indonesia, jujur soal keterbatasan; sertakan cara verifikasi (perintah/log).

## Status & pekerjaan terbuka
- **TEMPLATE BATTLEFIELD STANDAR DIKUNCI** di versi yang disukai klien (v3.8.1 spacing + KLine + SO, commit 7bbbf80).
  Jangan ubah `battlefield_report.py`/`battlefield_data.py`/`battlefield_dims.py`/tema V7 tanpa persetujuan Jason;
  kebutuhan baru lewat mode cetakan (`battlefield_template.py`) atau "Analisis Tambahan".
- **31 Des — perbaikan cetakan**: HTML di chat TIDAK lagi dipakai otomatis (ditanyakan; "template battlefield" = standar); `LAYOUT_GUARD` (teks tak menabrak footer, font tabel seragam) + larangan nama field teknis. Foto SKU di cetakan: slot `<img>` contoh (kartu produk P06B) diisi foto produk sorotan dari jalur standar (unggahan → pustaka → Visual Merchandiser), tanpa foto → slot dihapus + pesan jujur. Belum commit/deploy.
- **1 Jan — HET & Harga Tebus battlefield**: dataset battlefield kini menarik HET/L & Harga Tebus/L (disetujui Jason khusus menambah kolom; tanpa segmen/bagian baru; tampilan standar tetap) + judul subbagian cetakan diseragamkan. Belum commit/deploy.
- **30 Des — v3.8.3 Battlefield cetakan HTML (flex)**: `battlefield_template.py` + `generate_battlefield_report(contoh_html,
  master_prompt, modifikasi)` — laporan mengikuti contoh HTML user (V7 30 halaman terbaca), angka dari kode, grafik kode,
  cadangan per halaman → template standar. Belum commit/deploy. Setelah deploy uji di GE: unggah V7 HTML + master prompt +
  "update report Q4 vs Q1" (+ satu permintaan tambah elemen di halaman tertentu); pantau log "battlefield cetakan".
- **30 Des — v3.8.2 audit master prompt Battlefield MIR**: aturan lampiran V7 / "Q4 vs Q1" / "lanjutkan" di prompt +
  tabel sumber data di P14 (belum commit/deploy). Sisa celah (desain identik V7, market size KLine, kemasan H2H, 3 periode,
  fakta→hipotesis second tier) menunggu keputusan — lihat keputusan.md v3.8.2.
- **25 Des — v3.8.1 Battlefield P03D KLine + SO Mix + halaman padat**: di-commit (04cd943), deploy belum. Ikuti
  `PANDUAN_DEPLOY_V3.8.md` (tag rollback `cadangan-v372` = d1032f8). Setelah deploy jalankan
  `python scripts/check_so_mix.py` di Cloud Shell (cek kolom segment/usage/viscosity/volume tabel sell-out dikenali;
  bila salah isi `so_mix_columns` di settings.json — dengan konfirmasi). File Excel KLine di root tidak di-commit.
  SO Mix lulus di Cloud Shell (segmen/usage/viskositas dari nama produk; `SALES_OUT_DAILY` tanpa kolom itu). Terbuka
  (tanya MIR nanti): periode SO Mix template, Meditran S 10W, Enduro Matic tanpa grade, Mesrania2T TC-W — lihat keputusan.md.
- **25 Des — v3.8 25 skill analisis bisnis + business_agent + riset web**: di-commit (04cd943), deploy belum. Setelah deploy uji di GE
  (SWOT, market sizing, elastisitas, riset tren web). Riset web = biaya grounding Google Search per panggilan.
- **18 Des — battlefield tema V7 + Analisis Tambahan + harga marketplace**: sudah di-commit (d1032f8); deploy belum dikonfirmasi.
- **17 Des — v3.7.2 battlefield V7 + foto SKU**: belum commit/deploy. Setelah deploy: unggah foto SKU yang di-highlight
  (`set_product_image.py list/upload`), uji `preview_battlefield_report`. IAM baca SA agent ke
  dataset `ptpl_result` + bucket `visual-merchandisers-bucket-prod` BELUM diberikan (menunggu persetujuan). Head-to-head tetap kosong sampai PAIR_KIMAP
  diisi Data Engineer.
- **24 Nov — sandbox (UAT TC-11)**: `siapkan_sandbox` gagal karena SDK agentplatform memakai `client.sandboxes.*`
  (bukan `client.agent_engines.sandboxes.*`). Diperbaiki di `code_exec.py` (`sandboxes(client)`, `_client()` mencoba
  agentplatform lalu vertexai). Perlu deploy + `python scripts/check_code_execution.py` (cetak SDK yang dipakai).
- **CR ME-44** (Gemini Enterprise Agent Marketing) sudah disusun. Janji yang dicek di kode:
  (a) kunci versi library `==` di `requirements.txt` — BELUM: menunggu `pip freeze` dari .venv Cloud Shell
  (deploy sudah mengunci otomatis lewat `scripts/pin_requirements.py`, tetapi file requirements masih `>=`);
  (b) storyboard laporan — TERPENUHI oleh `visual_report/planner.py` (Claude menyusun storyboard JSON komponen sebelum
  render, diperiksa kode + 1 revisi + cadangan kode). Teks CR tidak ada di repo; cocokkan ulang bila redaksinya lebih spesifik.
- **UAT Report v0.1** (22 TC, tanpa bagian Model/Biaya) sedang berjalan; TC-11 (sandbox) menunggu deploy perbaikan 24 Nov.
- v3.7 (23 Nov, commit 9214d8b): laporan visual otomatis Tahap A+B. Berikutnya: `scripts/check_visual_report.py`
  di Cloud Shell (Claude sungguhan), deploy, uji di GE dengan PDF Brand Health + "buatkan laporan PPT"; Tahap C =
  penyempurnaan dari masukan klien (opsional QA gambar render). Contoh Tahap A ada di scratchpad sesi (bukan repo).
- v3.6: `analisis_rfm` + batas 1 laporan berat per pesan (insiden DEADLINE_EXCEEDED 20 Nov). `check_rfm.py` 20 Nov
  LULUS (DT_PR harian, REGION I–VII → SR1–7, PRODUCT_SEGMENT = seri, 50.980 outlet, 13,6 dtk; Champions 87,3% volume
  nasional, Can't Lose Them = 0 struktural). Masih menunggu: wording footer, file HTML SR7 v5 asli.
- Konfirmasi: angka laporan custom 97.389/37.742/85.513 (log 11 Nov 15:08) diduga disalin dari gambar referensi.
- Opsi ditawarkan: jalur campuran (pertanyaan "kenapa/apa yang dilakukan" di jalur BQ → Claude).
- Checklist uji: `Checklist_Uji_Chart_Kerangka_v3.4.xlsx` (37 uji). Kuota Argon/Claude perlu dipantau.
