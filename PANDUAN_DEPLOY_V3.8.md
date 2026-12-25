# Panduan Deploy v3.8 — 25 Skill Analisis Bisnis + Battlefield P03D (KLine & SO Mix) + Halaman Lebih Padat

Dibangun di atas v3.7.2 (commit `d1032f8`). Kode v3.8 sudah ada di GitHub (commit `04cd943`). Perkiraan waktu: 30–45 menit.

| Isi | Ringkas |
|---|---|
| 25 skill analisis bisnis | Analisa marketing, marketing intelligence, sales acumen, business strategy, pricing, consumer behaviour, competitor intelligence, lintas bidang. Skill ada di `library_agent/skills/bisnis/*.md` dan dimuat oleh `muat_skill_bisnis` |
| Kalkulator bisnis | `kalkulator_bisnis` berisi 43 rumus (ROAS, break even, elastisitas, simulasi harga, CLV, NPV, dst.). Angka dihitung kode, tidak dibulatkan, dan bisa dibuat tabel sensitivitas |
| Riset web | `riset_web` memakai Gemini Flash + Google Search dan selalu menyertakan daftar sumber. **Setiap panggilan dikenai biaya grounding.** Saklarnya `web_research_enabled` (default aktif). Tidak dipakai untuk harga atau foto produk |
| Sub-agent baru `business_agent` | Memakai Claude, untuk pertanyaan analisis bisnis tanpa lampiran (SWOT, market sizing, STP, GTM, dst.) |
| Battlefield P03D | Kini 5 dimensi seperti template V7: **KLine CAGR** (tabel tetap dari MIR), **SO Mix** (sell-out BigQuery bulan terakhir; cadangan lewat Data Agent sell-out), serta risiko harga, ekonomi, dan planogram. Kolom "Kelengkapan bukti" berbentuk x/5 beserta catatan gapnya |
| Battlefield P03E | Sumbu Y = 50% skor CAGR + 50% skor SO Mix, sumbu X = 100 − rata-rata risiko, ukuran gelembung = SO Mix |
| Halaman lebih padat | Halaman diisi penuh dulu. Halaman "LANJUTAN" hanya dibuat bila halaman sebelumnya benar-benar penuh (berlaku untuk P03D, P04, P05, dll.). Lebar kolom PPTX kini sama dengan HTML |

**Izin: tidak ada izin baru.** SO Mix membaca `SALES_OUT_DAILY`, yang sudah punya izin sejak v3.6 (RFM). Data Agent sell-out sudah diizinkan sejak v3.1, dan riset web memakai Gemini global yang sudah ada.
**`settings.json` tidak wajib diubah.** Semua kunci baru punya nilai default di kode (lihat "Pengaturan opsional").

## Data yang dipakai (sudah terisi)

| Item | Nilai |
|---|---|
| Repo laptop / Cloud Shell | `agent-bei-csls` / `~/agent-bei-csls` |
| Commit sebelum v3.8 (titik rollback) | `d1032f8` → tag `cadangan-v372` |
| Tabel SO Mix | `ptpl-curated-prd.DATAMART.SALES_OUT_DAILY` (sama dengan `rfm_table`) |
| Data Agent sell-out (cadangan SO Mix) | `agent_e188b55c-e61b-4c3f-9f91-3c97a54a6d4a` |
| Data KLine | `KLine2026_CAGRbySegment-Visco.xlsx` sudah disalin ke kode (`battlefield_dims.KLINE_CAGR`). File Excel tidak perlu di-commit (sudah diabaikan `.gitignore`) |

---

## Langkah 1 — Tag cadangan & push file panduan (laptop, terminal VS Code)

```bat
cd agent-bei-csls
git pull
git tag cadangan-v372 d1032f8
git push origin cadangan-v372
python -m unittest discover tests
git add PANDUAN_DEPLOY_V3.8.md scripts/check_v38.py .gitignore CLAUDE.md
git commit -m "v3.8: panduan deploy + script uji check_v38"
git push
```
Hasil uji yang diharapkan: 398 uji. Di laptop, `test_extract_formats (test_uploads)` boleh gagal karena library PDF di laptop berbeda dan kegagalan ini sudah ada sejak sebelum v3.8. Uji lain harus lulus.
Pastikan `git status` tidak menampilkan `riwayat-chat/`, file `.xlsx`, atau `uji_v38/`.

## Langkah 2 — Ambil kode & uji dengan layanan sungguhan (Cloud Shell)

```bash
cd ~/agent-bei-csls && git pull && git log --oneline -1
source .venv/bin/activate && pip install -q -r requirements.txt
python -m unittest discover tests 2>&1 | tail -3
python scripts/check_v38.py 2>&1 | tee cek_v38.txt
```
`check_v38.py` butuh ±1–3 menit dan tidak memakai Claude (gratis, kecuali query BigQuery). Bagian akhir output berisi ringkasan
**LULUS/GAGAL**. Kirim `cek_v38.txt` bila ada yang GAGAL.

| Bagian | Lulus jika |
|---|---|
| 1. Skill bisnis | `25 skill terbaca`; aturan PTPL dan alias (swot, market sizing, dst.) dikenali |
| 2. Kalkulator | 4 contoh rumus tercetak dengan angka hasil (43 rumus) |
| 4. SO Mix | `Kolom dikenali` berisi segment, usage, viscosity (atau product), volume, date; bulan dipakai = bulan terakhir ≤ akhir periode; porsi per kategori tercetak; ≥ 10 dari 17 kategori KLine punya SO Mix |
| 5. Battlefield | Tabel P03D tercetak (KLine, SO Mix, 5 indeks, bukti x/5); file `uji_v38/battlefield_2026-Q3.html` dan `.pptx` tersimpan |

Uji tambahan (opsional):
```bash
python scripts/check_v38.py --web                         # + 1 riset web sungguhan (berbiaya grounding)
python scripts/check_v38.py --only battlefield --period 2026-Q4
python scripts/check_so_mix.py --end 2026-09-30 --data-agent   # bandingkan jalur SQL vs Data Agent sell-out
```

**Cek angka SO Mix:** bandingkan porsi di bagian 4 dengan template V7 (mis. 57,4% / 55,5% / 44,3%). Template memakai
"Kiloliter Approved". Kode memilih kolom volume dengan urutan `TOTAL_VOL_KL_APPROVED` → `VOL_KL_APPROVED` → … →
`TOTAL_VOL_KL_DELIVERED`. Kolom yang terpilih tercetak di baris `Kolom dikenali`. Bila salah, lihat Troubleshooting.

**Cek tata letak:** unduh `uji_v38/battlefield_2026-Q3.html` dan `.pptx` (Cloud Shell Editor → klik kanan → Download),
lalu buka P03D, P04, dan P05. Halaman harus terisi penuh dan "LANJUTAN" hanya muncul bila halaman sebelumnya penuh.

## Langkah 3 — Deploy (Cloud Shell)

```bash
find . -name __pycache__ -prune -exec rm -rf {} + && bash scripts/update_agent.sh
```
Harus berakhir `Uji: OK` dan `Selesai.` Jalankan **sekali** dan jangan `Ctrl+C`.
(Bila `test_extract_formats` gagal juga di Cloud Shell, update akan dibatalkan otomatis. Kirim output-nya; kode lama tetap jalan.)

## Langkah 4 — Uji di Gemini Enterprise (chat baru, tunggu 5 menit setelah deploy)

| No | Kirim | Lulus jika |
|---|---|---|
| 1 | `Buatkan analisis SWOT Pertamina Lubricants untuk segmen oli motor` | Jawaban terstruktur (SWOT + implikasi + langkah), asumsi ditandai, tanpa error |
| 2 | `Hitung market size oli motor Indonesia: 120 juta motor, ganti oli 4x setahun, 0,8 liter, harga Rp 60.000/liter` | Volume 384.000.000 liter (384.000 KL), nilai pasar Rp 23.040.000.000.000; rumus & input disebut |
| 3 | `Kalau harga Enduro naik 5% dengan elastisitas -1,2, apa dampaknya ke margin? Harga 60.000, volume 1.000, biaya 40.000` | Harga 63.000, volume 940, margin 20.000.000 → 21.620.000 (+1.620.000); tabel sensitivitas bila diminta |
| 4 | `Riset tren pasar pelumas motor Indonesia 2026 dan dampak motor listrik` | Ringkasan + daftar sumber (judul + link). Bila saklar dimatikan → pesan sopan |
| 5 | `Buatkan laporan battlefield Q3 2026 format HTML` | P03D berisi kolom KLine CAGR, SO Mix, Indeks dinamika, Indeks kepentingan SO, bukti x/5; P03E memakai SO Mix; tidak ada halaman lanjutan yang setengah kosong |
| 6 | Sama dengan no. 5, format PPTX | Tabel tidak keluar dari slide; P03D sama dengan HTML |
| 7 | `Tolong analisis 4P untuk Fastron di segmen PCO` | Memakai skill marketing-mix; angka dari data/tool, bukan karangan |

Cek log setelah uji no. 5 (SO Mix terbaca dari BigQuery atau Data Agent):
```bash
gcloud logging read 'resource.type="aiplatform.googleapis.com/ReasoningEngine" AND resource.labels.reasoning_engine_id="5516874359156768768" AND textPayload:"SO mix"' --project=ptpl-land-dev --freshness=1h --limit=10 --format="value(timestamp,textPayload)"
```
Yang diharapkan: `SO mix via sql: N baris, bulan 2026-09-01`. Bila muncul `via data_agent`, jalur SQL gagal tetapi cadangannya jalan.
Bila tidak ada baris sama sekali, data diambil dari cache (24 jam).

## Pengaturan opsional (tanpa deploy, berlaku ≤ 5 menit)

Tambahkan kunci ke `settings.json` di bucket **hanya bila perlu** (konfirmasi dulu):

| Kunci | Default | Kapan diubah |
|---|---|---|
| `web_research_enabled` | `true` | `false` untuk mematikan riset web (menghemat biaya grounding) |
| `so_mix_table` | (kosong = `rfm_table`) | Tabel sell-out lain untuk SO Mix |
| `so_mix_columns` | (kosong = dikenali otomatis) | Bila kolom salah dikenali, mis. `"segment=SEGMENT,usage=USED_FOR,viscosity=VISCOSITY,volume=TOTAL_VOL_KL_APPROVED,date=DT_PR"` |

Setelah mengubah `so_mix_*`, cache SO Mix (24 jam) masih memakai hasil lama. Untuk langsung memakai nilai baru, hapus cache-nya:
`gcloud storage rm "gs://ptpl-ge-bucket/ge-docs-agent/so_mix_cache/**"`

## Rollback

```bat
cd agent-bei-csls
git pull
git rm -r -q .
git checkout cadangan-v372 -- .
git commit -m "rollback ke v3.7.2"
git push
```
Cloud Shell: `cd ~/agent-bei-csls && git pull && find . -name __pycache__ -prune -exec rm -rf {} + && bash scripts/update_agent.sh`

## Troubleshooting

| Gejala | Solusi |
|---|---|
| P03D kolom SO Mix semua "—" | Jalankan `python scripts/check_v38.py --only somix`. Bila `Kolom dikenali` ada yang `None` atau salah, isi `so_mix_columns` (lihat di atas). Laporan tetap jadi; hanya bukti turun ke x/5 |
| SO Mix berbeda dari template | Periksa kolom volume (APPROVED vs DELIVERED) dan bulan yang dipakai di output bagian 4 |
| Kategori KLine "Kategori tidak ada di tabel KLine" | Kombinasi Segmen × Usage × Viskositas itu memang tidak ada di Excel KLine (mis. MCO Manual 20W-40). Bila MIR punya angkanya, kirim Excel baru untuk diperbarui di `battlefield_dims.KLINE_CAGR` |
| Riset web: "sedang tidak diaktifkan" | `web_research_enabled` bernilai `false` di settings.json |
| Riset web gagal terus | Cek log `riset_web gagal`; biasanya kuota Gemini global (429). Coba lagi beberapa menit kemudian |
| Halaman PPTX ada tabel yang melewati footer | Kirim nama halaman + file PPTX. Batas tinggi (`BODY_PT` di `battlefield_report.py`) bisa diturunkan |
| Halaman masih menyisakan ruang kosong besar | Kirim screenshot. Batas tinggi bisa dinaikkan sedikit |
