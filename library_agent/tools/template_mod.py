"""Laporan TEMPLATE baku + catatan MODIFIKASI user.

Bila user meminta template (Daya Saing Harga Retail / Industri / Planogram / Battlefield) DAN menulis catatan
perubahan (pisahkan halaman PCO & MCO, tampilkan TOV per produk, pakai bar chart & heatmap, audiens tertentu, dsb.),
angka tetap dihitung kode oleh dataset template, lalu deck disusun mesin laporan visual (Claude, storyboard
diperiksa kode) dengan kerangka template + modifikasi user. Hasilnya laporan visual biasa, jadi revisi berikutnya
lewat revisi_laporan_visual. Bila jalur ini gagal, alat template kembali ke versi baku (tidak ada error ke user).
"""
from __future__ import annotations

import json
import logging
import math
import re
import time
from typing import Any

logger = logging.getLogger(__name__)
MAX_TABLE_ROWS = 300
MAX_TEXT = 100_000

TEMPLATES: dict[str, dict[str, str]] = {
    "battlefield": {
        "name": "Competitive Battlefield: Review on Planogram & Price Competitiveness (Retail × Planogram)",
        "label": "Retail × Planogram (survei harga retail + survei rak VM_PLANOGRAM)",
        "outline": """\
Struktur baku (laporan MIR V7), 3 bagian per audiens:
01 MANAGEMENT C-LEVEL: produk fokus per segmen (MCO / PCO / COMMERCIAL); head-to-head per KIMAP (harga jual/L &
   keunggulan harga %, ekonomi outlet margin/L, TOV/L gap, rak) -> status; pergeseran antar periode & white space;
   indeks prioritas kategori P1–P4 (prioritas_kategori: exposure, risiko harga, ekonomi, planogram); matriks portofolio.
02 BRAND OWNER & MARKETING: battlefield nasional (Segmen × Usage × Viskositas: exposure, leader, white space);
   arsitektur harga per liter; white space + produk sorotan (leader kompetitor, foto SKU + harga/L survei); per segmen:
   head-to-head, second tier (merek di luar 5 besar), matriks; momentum kompetitor (TRUE THREAT / DISTRIBUTION THREAT /
   CONVERSION WINDOW).
03 SALES REGIONS: KIMAP double weakness & ancaman per SR, prioritas per SR, action matrix -> pemilik
   (Management/C-Level, Brand Owner/Brand Manager, Sales Region), validation trail.
DEFINISI: price_adv (keunggulan harga %) = (HJ/L kompetitor − HJ/L PTPL)/HJ/L kompetitor × 100, POSITIF = PTPL lebih
murah. eco_gap = margin/L PTPL − kompetitor (≥0 baik). tov_gap = TOV/L PTPL − kompetitor (≥0 baik). ratio = carry
PTPL/kompetitor %; planogram ✓ bila ratio ≥ ambang DAN gap AV ≥ 0. Status: Pemenang Kompetitif, Gap Eksekusi (harga ✓
planogram ✕), Gap Ekonomi (margin ✕), Gap Ekonomi + Eksekusi, Gap Harga, Double Jeopardy (harga ✕ dan planogram ✕).
Carry outlet = exposure, BUKAN market share; data survei = asosiasi, bukan sebab-akibat.""",
    },
    "planogram": {
        "name": "Kinerja Planogram PTPL vs Kompetitor",
        "label": "Planogram (survei rak VM_PLANOGRAM)",
        "outline": """\
1. Ringkasan eksekutif (KPI: ND PTPL, carry, gap AV, outlet whitespace).
2. Sebaran outlet per Sales Region: carry PTPL vs leader kompetitor, ND per SR.
3. Posisi per viskositas (segmen × viskositas): carry, ND, perubahan ND.
4. Availability & visibility: matriks KIMAP, gap AV PTPL vs kompetitor.
5. Analisa whitespace per SR dan per KIMAP.
6. Rekomendasi untuk Management C-level, Brand Owner, Sales Regional Manager.
DEFINISI: ND = numeric distribution (% outlet yang membawa PTPL); AV = skor availability & visibility; gap AV positif =
PTPL lebih baik; whitespace = outlet tanpa PTPL di kategori yang dibawa kompetitor.""",
    },
    "harga": {
        "name": "Dashboard Daya Saing Harga Retail",
        "label": "Retail (survei harga, per liter)",
        "outline": """\
1. KPI daya saing harga PTPL vs kompetitor per zona dan nasional (harga per liter, IDR/L).
2. Gap harga per Product Hero / segmen vs kompetitor; status Aman / Waspada / Kritis.
3. HET, HTO, harga jual, harga tebus, margin outlet per liter.
4. Tren per bulan / perbandingan periode bila ada.
5. Insight eksekutif dan rekomendasi.
DEFINISI: harga dibandingkan PER LITER; gap harga NEGATIF = PTPL lebih murah (baik).""",
    },
    "industri": {
        "name": "Price Competitiveness Analysis — B2B Segment (Industri)",
        "label": "Industri (survei harga B2B)",
        "outline": """\
1. Early / Next Stage; KPI per kategori produk dan segmen customer.
2. Matriks gap per zona dan per segmen customer (Agro, Construction, Fleet, Manufacturing, Marine, Mining).
3. Perbandingan bulan berjalan vs bulan sebelumnya.
4. Executive summary dan rekomendasi.
DEFINISI: Gap (%) = (harga kompetitor − HTD PTPL+3%) / HTD PTPL+3%; POSITIF = PTPL kompetitif.""",
    },
}


def _clean(v: Any) -> Any:
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    if isinstance(v, dict):
        return {str(k): _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    if hasattr(v, "item") and not isinstance(v, (str, bytes)):     # numpy scalar
        try:
            return _clean(v.item())
        except Exception:  # noqa: BLE001
            return str(v)
    return v


def _scalar(v: Any) -> bool:
    return v is None or isinstance(v, (str, int, float, bool))


def _cell(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v)
    return str(v).replace("|", "/").replace("\n", " ")


def _table(name: str, rows: list[dict]) -> str:
    cols: list[str] = []
    for r in rows:
        for k, v in r.items():
            if k not in cols and (_scalar(v) or (isinstance(v, list) and all(_scalar(x) for x in v))):
                cols.append(k)
    lines = [f"### {name} ({len(rows)} baris)", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(_cell(r.get(c)) for c in cols) + " |" for r in rows[:MAX_TABLE_ROWS]]
    return "\n".join(lines)


def dataset_text(ds: dict[str, Any]) -> str:
    """Dataset template (angka hasil kode) -> teks untuk perencana: daftar baris jadi tabel, sisanya JSON."""
    ds = _clean(ds)
    tables, rest = [], {}
    for k, v in ds.items():
        if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
            tables.append(_table(k, v))
        else:
            rest[k] = v
    text = ("## RINGKASAN & PARAMETER (JSON)\n" + json.dumps(rest, ensure_ascii=False, default=str)
            + "\n\n## TABEL DATA (semua angka dihitung kode)\n" + "\n\n".join(tables))
    return text[:MAX_TEXT]


# Catatan yang hanya meminta "ikuti template/contoh/lampiran, selengkap mungkin" BUKAN modifikasi: struktur baku
# (mis. Battlefield V7) sudah persis itu. Dikirim ke perencana visual justru menghasilkan deck generik.
_FOLLOW = re.compile(
    r"selengkap|lengkap|sesuai (dengan )?(contoh|template|lampiran|format|struktur|yang (saya|sudah))|"
    r"seperti (contoh|lampiran|template|format|yang (saya|sudah|terlampir))|ikut(i|in)|mengikuti|sama (persis|dengan)|"
    r"full format|format (lengkap|battlefield|baku|v\d)|struktur (baku|v\d)|terlampir|buat ulang|bikin ulang", re.I)
_CHANGE = re.compile(
    r"pisah|hanya|khusus|tambah|tampilkan|ganti|hapus|buang|hilangkan|chart|grafik|heatmap|diagram|tabel|"
    r"\btov\b|margin|per (produk|sku|kimap|sr|region|segmen|zona|brand)|audiens|c-?level|brand (owner|manager)|"
    r"sales regional|fokus|urut|ringkas|singkat|halaman \d|inggris|english|warna|judul|footer|logo", re.I)


def effective(modifikasi: str) -> str:
    """Catatan modifikasi yang benar-benar mengubah template; "" bila kosong / hanya meminta ikuti template baku."""
    text = (modifikasi or "").strip()
    if not text:
        return ""
    if _FOLLOW.search(text) and not _CHANGE.search(text):
        logger.info("Catatan modifikasi hanya meminta template baku; dipakai template baku: %.120s", text)
        return ""
    return text


def render(tool_context: Any, kind: str, ds: dict[str, Any], modifikasi: str, output_format: str, fmt: str,
           title: str = "", t0: float | None = None) -> dict[str, Any] | None:
    """Template + modifikasi -> laporan visual. None bila gagal (pemanggil kembali ke template baku)."""
    from ..config import live
    from . import visual_report_tools as vt
    from .rfm_tools import _num

    tpl = TEMPLATES[kind]
    try:
        formats = vt._formats(output_format) or [fmt]
        data_text = dataset_text(ds)
        spent = time.monotonic() - t0 if t0 else 0.0
        budget = max(60.0, _num(live("visual_report_budget"), 240) - spent)
        request = (f"Laporan template '{tpl['name']}' dengan modifikasi user: {modifikasi.strip()}"
                   + (f". Judul diminta: {title}" if title else ""))
        template = {"id": kind, "name": tpl["name"], "outline": tpl["outline"], "mods": modifikasi.strip()}
        res = vt._run(tool_context, request, data_text, tpl["label"], formats, budget, judul=title,
                      template=template, record_extra={"template_id": kind})
    except Exception:  # noqa: BLE001
        logger.exception("Template %s + modifikasi gagal; kembali ke template baku", kind)
        return None
    if res.get("sumber_storyboard") == "cadangan":
        # Perencana gagal -> storyboard cadangan hanya berisi tabel/JSON mentah, jauh di bawah template baku.
        logger.warning("Template %s + modifikasi: storyboard cadangan; kirim template baku", kind)
        return None
    note = (f" Ini laporan template '{tpl['name']}' yang SUDAH disesuaikan dengan catatan modifikasi user. Sebutkan "
            "singkat modifikasi yang diterapkan. Perubahan berikutnya -> revisi_laporan_visual(masukan=...).")
    res["message"] = res.get("message", "") + note
    res["template"] = tpl["name"]
    return res


FALLBACK_NOTE = (" Catatan modifikasi user belum bisa diterapkan pada percobaan ini, jadi yang dikirim versi template "
                 "baku. Sampaikan dengan sopan dan tawarkan untuk mencoba lagi menerapkan modifikasinya (user cukup "
                 "mengirim ulang permintaan). Jangan menyebut error atau istilah teknis.")
