"""Permintaan TAMBAHAN di luar template Battlefield V7 -> bagian terpisah di akhir laporan.

Keputusan Jason 18 Des: struktur & tampilan V7 tetap utuh; kebutuhan user yang tidak ada di template (mis.
heatmap TOV per produk; KLine CAGR & SO Mix sejak 25 Des sudah bagian P03D lewat battlefield_dims) berdiri sendiri sebagai bagian "04 · Analisis Tambahan" sebelum
penutup. Claude menyusun halaman (JSON blok design system) HANYA dari data yang diberikan (dataset battlefield +
data tambahan yang ditarik/diunggah); setiap blok diperiksa kode: angka yang tidak ada di data -> blok dibuang.
Data sumber lain (mis. sell-out) tidak digabung per baris dengan Retail × Planogram, hanya disajikan berdampingan.
Gagal / kosong -> [] (pemanggil mengirim template baku + pesan sopan).
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from .ptpl_design import THEMES

logger = logging.getLogger(__name__)
MAX_PAGES = 4
MAX_BLOCKS = 6
MAX_DATA = 90_000
CHART_KINDS = ("bar", "hbar", "line", "stack")
KICKER = "04 · ANALISIS TAMBAHAN"
V7_SERIES = THEMES["v7"]["SERIES"]                                      # palet seri tema V7

PROMPT = """Anda analis Marketing Intelligence PT Pertamina Lubricants. Laporan "Competitive Battlefield" (struktur baku
MIR V7) SUDAH lengkap dan TIDAK diubah. Tugas Anda: menyusun BAGIAN TAMBAHAN yang berdiri sendiri, khusus untuk
permintaan user di luar template berikut:

PERMINTAAN USER: {request}

ATURAN
- Pakai HANYA angka yang tertulis di DATA di bawah, PERSIS (jangan dibulatkan, jangan menghitung angka baru selain
  selisih sederhana). Angka yang tidak ada di data akan dibuang pemeriksa.
- Bila sebagian permintaan tidak bisa dipenuhi karena datanya tidak ada, JANGAN mengarang: tulis di
  "belum_tersedia" (kalimat singkat, bahasa awam, sebut data apa yang dibutuhkan).
- Data dari sumber berbeda (mis. Sell-out vs Retail × Planogram) disajikan berdampingan, jangan digabung per baris.
- Maksimal {max_pages} halaman, tiap halaman 2–{max_blocks} blok. Headline = kesimpulan. Bahasa Indonesia.
- Retail: keunggulan harga % POSITIF = PTPL lebih murah (baik). Carry outlet = exposure, bukan market share.

FORMAT JAWABAN: HANYA JSON, tanpa teks lain:
{{"halaman": [{{"judul": "kesimpulan halaman", "sub": "penjelasan singkat", "blok": [
   {{"type": "kpis", "items": [{{"label": "...", "value": "...", "desc": "..."}}]}},
   {{"type": "chart", "kind": "bar|hbar|line|stack", "judul": "...", "labels": ["..."],
     "series": [{{"name": "...", "data": [angka, ...]}}], "unit": "%|Rp|" }},
   {{"type": "table", "columns": ["..."], "rows": [["...", "..."]]}},
   {{"type": "insights", "items": [{{"label": "TEMUAN|AKSI|RISIKO", "title": "...", "body": "..."}}]}},
   {{"type": "note", "text": "..."}}
 ]}}],
 "belum_tersedia": ["..."]}}

DATA (angka dihitung kode):
{data}
"""


def build_prompt(request: str, data_text: str) -> str:
    return PROMPT.format(request=request.strip(), max_pages=MAX_PAGES, max_blocks=MAX_BLOCKS,
                         data=(data_text or "")[:MAX_DATA])


def parse(text: str | None) -> dict | None:
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip())
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j <= i:
        return None
    try:
        out = json.loads(s[i:j + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(out, dict) or not isinstance(out.get("halaman"), list):
        return None
    return out


def _txt(v: Any, n: int = 400) -> str:
    return str(v if v is not None else "").strip()[:n]


def _nums(xs: Any, n: int) -> list | None:
    if not isinstance(xs, list) or len(xs) != n:
        return None
    out = []
    for v in xs:
        if v is None:
            out.append(None)
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            out.append(v)
        else:
            return None
    return out


def _block(b: Any) -> list[dict]:
    """Blok dari model -> blok design system (bentuk tidak sah -> [])."""
    if not isinstance(b, dict):
        return []
    t = b.get("type")
    if t == "kpis":
        items = [{"label": _txt(k.get("label"), 60), "value": _txt(k.get("value"), 40), "desc": _txt(k.get("desc"), 120)}
                 for k in (b.get("items") or [])[:5] if isinstance(k, dict) and _txt(k.get("value"))]
        return [{"type": "kpis", "items": items}] if items else []
    if t == "chart" and b.get("kind") in CHART_KINDS:
        labels = [_txt(x, 40) for x in (b.get("labels") or [])[:20]]
        series = []
        for s in (b.get("series") or [])[:6]:
            data = _nums(s.get("data") if isinstance(s, dict) else None, len(labels))
            if data is not None and any(v is not None for v in data):
                series.append({"name": _txt(s.get("name"), 40), "data": data,
                               "color": V7_SERIES[len(series) % len(V7_SERIES)]})
        if not labels or not series:
            return []
        unit = "%" if b.get("unit") == "%" else ""           # "Rp" ditulis di judul, bukan di tiap label
        judul = _txt(b.get("judul"), 120) + (" (Rp)" if b.get("unit") == "Rp" and "Rp" not in _txt(b.get("judul")) else "")
        out = [{"type": "sub", "title": judul}] if judul.strip() else []
        return out + [{"type": "chart", "size": "lg",
                       "spec": {"type": b["kind"], "labels": labels, "series": series, "unit": unit}}]
    if t == "table":
        cols = [_txt(c, 40) for c in (b.get("columns") or [])[:8]]
        rows = [[_txt(c, 80) for c in r[:len(cols)]] + [""] * (len(cols) - len(r[:len(cols)]))
                for r in (b.get("rows") or [])[:24] if isinstance(r, list)]
        return [{"type": "table", "columns": cols, "rows": rows}] if cols and rows else []
    if t == "insights":
        items = [{"label": _txt(i.get("label"), 30), "title": _txt(i.get("title"), 160), "body": _txt(i.get("body"), 400)}
                 for i in (b.get("items") or [])[:4] if isinstance(i, dict) and _txt(i.get("title") or i.get("body"))]
        return [{"type": "insights", "items": items}] if items else []
    if t == "note" and _txt(b.get("text")):
        return [{"type": "note", "text": _txt(b.get("text"), 400)}]
    return []


def to_pages(plan: dict, data_text: str, common: dict) -> tuple[list[dict], int]:
    """Rencana model -> halaman design system; blok yang memuat angka di luar data dibuang. (halaman, dibuang)."""
    from .visual_report.planner import Pool, check_storyboard

    pool = Pool([data_text])
    pages, dropped = [], 0
    for h in (plan.get("halaman") or [])[:MAX_PAGES]:
        if not isinstance(h, dict):
            continue
        blocks = []
        for raw in (h.get("blok") or [])[:MAX_BLOCKS]:
            got = _block(raw)
            if not got:
                continue
            bad, _ = check_storyboard({"slides": got}, pool)
            if bad:
                logger.warning("Analisis tambahan: blok dibuang, angka di luar data: %s", bad[:5])
                dropped += 1
                continue
            blocks += got
        head_bad, _ = check_storyboard({"slides": [{"t": _txt(h.get("judul"), 160), "s": _txt(h.get("sub"), 240)}]}, pool)
        title = _txt(h.get("judul"), 160) if not head_bad else "Analisis tambahan sesuai permintaan"
        sub = _txt(h.get("sub"), 240) if not head_bad else ""
        if any(b["type"] in ("kpis", "chart", "table", "insights") for b in blocks):
            pages.append({**common, "kicker": KICKER, "title": title, "sub": sub, "blocks": blocks})
    missing = [_txt(x, 240) for x in (plan.get("belum_tersedia") or [])[:6] if _txt(x)]
    if pages and missing:
        pages[-1]["blocks"].append({"type": "note", "text": "Belum dapat disajikan karena datanya belum tersedia: "
                                                            + "; ".join(missing)})
    return pages, dropped


def divider(request: str, foot: str) -> dict:
    return {"layout": "divider", "kicker": "ANALISIS TAMBAHAN · 04", "title": "Analisis Tambahan sesuai Permintaan",
            "body": ("Bagian ini berdiri sendiri di luar struktur baku laporan, disusun dari catatan user: "
                     + _txt(request, 260)), "foot": foot}


def make_section(request: str, data_text: str, common: dict, foot: str, timeout: float) -> tuple[list[dict], str]:
    """(halaman bagian tambahan termasuk pembatas, daftar 'belum tersedia' untuk pesan) — ([], '') bila gagal."""
    from .visual_report.planner import _call_model

    plan = parse(_call_model(build_prompt(request, data_text), timeout))
    if not plan:
        logger.warning("Analisis tambahan: model tidak mengembalikan rencana yang sah")
        return [], ""
    pages, dropped = to_pages(plan, data_text, common)
    if not pages:
        return [], ""
    missing = "; ".join(_txt(x, 200) for x in (plan.get("belum_tersedia") or [])[:6] if _txt(x))
    if dropped:
        logger.info("Analisis tambahan: %d blok dibuang oleh pemeriksa angka", dropped)
    return [divider(request, foot)] + pages, missing
