"""Template "Competitive Battlefield: Review on Planogram & Price Competitiveness" — struktur laporan MIR V7.

Mengikuti "PTPL_Competitive_Battlefield_Q3_2026_FINAL_REVIEW_V7" (arahan klien 16 Des 2026): cover, kerangka 5 dimensi,
lalu tiga bagian audiens dengan halaman pemisah:
    Management C-Level   P03A overall review per segmen · P03B produk fokus · P03C perubahan periode + white space ·
                         P03D prioritas management · P03E peta portofolio
    Brand Owner/Marketing P04 battlefield nasional · P05 arsitektur harga kompetitor · P06A/B white space + foto SKU
                         produk sorotan · P07–P09 per segmen (head-to-head, second tier, matriks) · P10 momentum
    Sales Regional       P11 regional battlefield · P12 prioritas produk per SR · P13 action matrix · P14 validasi
Semua angka dari battlefield_data (dihitung kode). P03D/P03E memakai 5 dimensi V7: KLine CAGR (tabel statis
battlefield_dims) + SO Mix (sell-out BigQuery) + risiko harga, ekonomi, planogram (survei). Dimensi tanpa bukti
ditampilkan "—" (tanpa proksi) dan mengurangi kelengkapan bukti x/5; sumbu Y P03E = 50% skor CAGR + 50% skor SO Mix.
Foto SKU mengikuti produk yang di-highlight (unggahan user -> pustaka -> Visual Merchandiser, lihat product_images);\nharga kartu = harga/L survei.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from .battlefield_data import STATUS_CLS
from .battlefield_dims import KLINE_SOURCE
from .planogram_report import OWNERS, _CARD, _cards, av, clean_narrative, delta_cell, gap, num, pct

logger = logging.getLogger(__name__)
TAG = "RETAIL × PLANOGRAM"
CARD_KEYS = ("ringkasan", "kategori", "head_to_head", "momentum", "regional", "segmen")
# Palet gaya V7 (laporan MIR "FINAL REVIEW V7"): status & segmen berwarna lembut, sama dengan contoh klien.
STATUS_COLOR = {"Pemenang Kompetitif": "#5B9276", "Gap Eksekusi": "#C49343", "Gap Ekonomi": "#D2A75C",
                "Gap Ekonomi + Eksekusi": "#C9864F", "Gap Harga": "#5C83A3", "Double Jeopardy": "#C95E55",
                "Data harga belum tersedia": "#9AA8B1"}
SEG_COLOR = {"MCO": "#D9B36C", "PCO": "#B99BBF", "COMMERCIAL": "#93B5A1"}
BAND_COLOR = {"P1": "#C96B63", "P2": "#D2A75C", "P3": "#668EAD", "P4": "#72A28B"}
THEME = "v7"
FOOTER_LABEL = "GE MIR-PTPL Analysis"   # arahan klien 17 Des: ganti label analitik di footer
ACTIONS = [
    ("Double Jeopardy", "Harga lebih mahal + planogram lemah", "Brand + Sales + Management",
     "Intervensi gabungan: tinjau proposisi harga dan distribusi sekaligus", "Gap AV & rasio carry membaik"),
    ("Gap Harga", "Planogram kuat, harga jual lebih mahal", "Brand / Commercial",
     "Tinjau harga jual & program outlet; jangan ubah distribusi", "Keunggulan harga kembali positif"),
    ("Gap Eksekusi", "Harga kompetitif, planogram lemah", "Sales / Brand Comm.",
     "Coverage, availability, dan visibility di outlet", "Rasio carry & AV naik"),
    ("Gap Ekonomi + Eksekusi", "Margin outlet kalah + planogram lemah", "Brand + Sales",
     "Perbaiki program margin outlet lalu dorong penempatan rak", "Gap margin ≥ 0 dan AV naik"),
    ("Gap Ekonomi", "Harga & planogram kuat, margin outlet kalah", "Brand / Commercial",
     "Tinjau margin/program economics outlet", "Gap margin outlet ≥ 0"),
    ("Pemenang Kompetitif", "Harga, ekonomi, dan planogram kuat", "Brand",
     "Pertahankan dan replikasi ke SR yang masih lemah", "Exposure stabil/naik"),
]


def seg(s: str) -> str:
    return {"COMMERCIAL": "Commercial"}.get(str(s).upper(), str(s).upper())


def rp(v: Any) -> str:
    return "n/a" if v is None else "Rp " + num(round(v))


def check(ok: bool | None) -> dict[str, str]:
    if ok is None:
        return {"t": "n/a", "cls": "fl"}
    return {"t": "✓", "cls": "pos"} if ok else {"t": "✕", "cls": "neg"}


# ==========================================================================
# Narasi
# ==========================================================================
NARRATIVE_SCHEMA = {"type": "object", "properties": {
    "judul_utama": {"type": "string"},
    "ringkasan": {"type": "array", "items": _CARD},
    "kategori": {"type": "array", "items": _CARD},
    "head_to_head": {"type": "array", "items": _CARD},
    "momentum": {"type": "array", "items": _CARD},
    "regional": {"type": "array", "items": _CARD},
    "segmen": {"type": "array", "items": _CARD},
    "rekomendasi": {"type": "array", "items": {"type": "object", "properties": {
        "temuan": {"type": "string"}, "implikasi": {"type": "string"}, "aksi": {"type": "string"},
        "owner": {"type": "string", "enum": list(OWNERS)}}, "required": ["temuan", "implikasi", "aksi", "owner"]}},
}, "required": ["judul_utama", "ringkasan", "kategori", "head_to_head", "momentum", "regional", "rekomendasi"]}


def narrative_prompt(ds: dict[str, Any], company: str, request: str = "") -> str:
    from .battlefield_data import compact

    a, b = ds["period"]["a"], ds["period"]["b"] or "-"
    return f"""Anda analis Marketing Intelligence {company}. Tulis narasi laporan "Competitive Battlefield: Planogram ×
Price Competitiveness" {a} dibandingkan {b} untuk Management (C-level), Brand Owner, dan Sales Regional Manager,
berdasarkan DATA berikut (sudah dihitung dari survei harga retail dan survei rak planogram, digabung per KIMAP).

ATURAN
- Bahasa Indonesia formal, ringkas, berorientasi aksi. Setiap "isi" maksimal 2 kalimat dan memuat angka dari DATA,
  ditulis persis dengan format Indonesia (Rp 77.120; 62,4%; +4,3 pp; AV 1,82; 1.329 outlet).
- Jangan menghitung angka baru, jangan menjumlah, jangan membuat perkiraan/kisaran/target/proyeksi.
- Outlet carry = exposure, BUKAN market share. Data survei = asosiasi, bukan sebab-akibat.
- Keunggulan harga (price_adv) = (HJ kompetitor − HJ PTPL) / HJ kompetitor × 100; positif = PTPL lebih murah.
  Gap AV = AV PTPL − AV kompetitor head-to-head; positif = PTPL lebih baik. Gap margin (eco_gap) positif = margin PTPL
  lebih besar. Rasio carry = outlet PTPL / outlet kompetitor × 100 (ambang {ds['ratio_line']:g}%).
- Status: Pemenang Kompetitif, Gap Eksekusi (harga ✓ planogram ✕), Gap Ekonomi (margin ✕), Gap Ekonomi + Eksekusi,
  Gap Harga (harga ✕ planogram ✓), Double Jeopardy (harga ✕ dan planogram ✕).
- Prinsip: jangan merekomendasikan aksi harga untuk masalah yang sebenarnya distribusi/eksekusi, dan sebaliknya.
- White space = kategori tanpa produk PTPL di rak; jangan disebut kesimpulan peluncuran, tetapi kandidat validasi.
- judul_utama: temuan utama satu kalimat (maks 90 karakter).
- ringkasan 3 kartu; kategori 2; head_to_head 2; momentum 2; regional 2 (label pendek huruf kapital).
- segmen: satu kartu per segmen yang ada di DATA, label persis "MCO" / "PCO" / "COMMERCIAL"; isi = executive read
  (di mana bertahan, apa yang diperbaiki, apa yang diinvestigasi) untuk C-Level.
- rekomendasi 4–6 baris; owner salah satu: Management, Brand Owner, Sales Region; aksi konkret (KIMAP/SR/segmen).
{('- Fokus tambahan dari user: ' + request) if request else ''}

DATA
{json.dumps(compact(ds), ensure_ascii=False)}
"""


def fallback_narrative(ds: dict[str, Any]) -> dict[str, Any]:
    c = ds.get("status_counts", {})
    pairs = ds.get("pairs", [])
    n = ds.get("national", {})
    win, dj = c.get("Pemenang Kompetitif", 0), c.get("Double Jeopardy", 0)
    out: dict[str, Any] = {"judul_utama": f"{win} dari {n.get('pairs', 0)} produk fokus unggul di harga, ekonomi, dan rak"}
    ring = [{"label": "HEAD-TO-HEAD", "judul": f"{win} Pemenang Kompetitif, {dj} Double Jeopardy",
             "isi": f"Dari {n.get('pairs', 0)} KIMAP head-to-head, {c.get('Gap Eksekusi', 0)} Gap Eksekusi dan "
                    f"{c.get('Gap Harga', 0)} Gap Harga.", "nada": "info"}]
    cats = ds.get("categories", [])
    if cats:
        top = cats[0]
        ring.append({"label": "BATTLEFIELD TERBESAR", "judul": f"{top['label']}: {num(top['exposure'])} outlet",
                     "isi": f"Leader {top['leader']} di {num(top['leader_carry'])} outlet; PTPL di "
                            f"{num(top['ptpl_carry'])} outlet.", "nada": "info"})
    ws = ds.get("white_space", [])
    if ws:
        ring.append({"label": "WHITE SPACE", "judul": f"{ws[0]['label']}: {num(ws[0]['exposure'])} outlet kompetitor",
                     "isi": f"Belum ada produk PTPL di kategori ini; leader {ws[0]['leader']}.", "nada": "perhatian"})
    out["ringkasan"] = ring
    out["kategori"] = [{"label": "KATEGORI", "judul": f"{x['label']} {pct(x['delta_pct']) if x['delta_pct'] is not None else ''}",
                        "isi": f"Exposure {num(x['exposure'])} outlet, AV {av(x['av'])}.", "nada": "info"} for x in cats[:2]]
    worst = [p for p in pairs if p["status"] in ("Double Jeopardy", "Gap Harga", "Gap Eksekusi")]
    best = [p for p in pairs if p["status"] == "Pemenang Kompetitif"]
    h2h = []
    if best:
        p = best[0]
        h2h.append({"label": "PEMENANG", "judul": f"{p['ptpl']} vs {p['h2h']}",
                    "isi": f"Keunggulan harga {pct(p['price_adv'])}, gap AV {gap(p['av_gap'])}.", "nada": "positif"})
    if worst:
        p = worst[0]
        h2h.append({"label": p["status"].upper(), "judul": f"{p['ptpl']} vs {p['h2h']}",
                    "isi": f"Keunggulan harga {pct(p['price_adv'])}, gap AV {gap(p['av_gap'])}, rasio carry {pct(p['ratio'])}.",
                    "nada": "kritis"})
    out["head_to_head"] = h2h
    th = ds.get("threats", [])
    out["momentum"] = [{"label": t["type"], "judul": f"{t['brand']} {t['series']}: +{num(t['delta'])} outlet",
                        "isi": f"Outlet {num(t['out_b'])} → {num(t['out_a'])}; ΔAV {gap(t['delta_av'])}.",
                        "nada": "kritis" if t["type"] == "TRUE THREAT" else "perhatian"} for t in th[:2]]
    regs = sorted(ds.get("regions", []), key=lambda r: -r["dw_total"])
    out["regional"] = [{"label": "SALES REGION", "judul": f"{r['sr']}: {r['dw_total']} KIMAP double weakness",
                        "isi": "KIMAP dengan rasio carry dan AV di bawah kompetitor utama di SR ini.",
                        "nada": "perhatian" if r["dw_total"] else "positif"} for r in regs[:2]]
    recs = []
    for p in worst[:3]:
        act = next(a for a in ACTIONS if a[0] == p["status"])
        recs.append({"temuan": f"{p['ptpl']} vs {p['h2h']}: {p['status']}", "implikasi": act[1], "aksi": act[3],
                     "owner": "Sales Region" if p["status"] == "Gap Eksekusi" else "Brand Owner"})
    if ws:
        recs.append({"temuan": f"White space {ws[0]['label']} ({num(ws[0]['exposure'])} outlet)",
                     "implikasi": "Kompetitor aktif di kategori tanpa produk PTPL",
                     "aksi": "Validasi kebutuhan pasar dan kecocokan teknis sebelum keputusan masuk", "owner": "Management"})
    if regs and regs[0]["dw_total"]:
        recs.append({"temuan": f"{regs[0]['sr']} paling banyak double weakness ({regs[0]['dw_total']} KIMAP)",
                     "implikasi": "Distribusi dan kualitas rak sama-sama tertinggal", "aksi": f"Prioritaskan kunjungan & display di {regs[0]['sr']}",
                     "owner": "Sales Region"})
    segs = []
    for sg, cnt in ds.get("status_by_segment", {}).items():
        top_c = next((x for x in cats if x["segmen"] == sg and not x["small"]), None)
        isi = (f"Battlefield terbesar {top_c['label']} ({num(top_c['exposure'])} outlet). " if top_c else "")
        isi += (f"{cnt.get('Pemenang Kompetitif', 0)} produk fokus Pemenang Kompetitif, "
                f"{cnt.get('Double Jeopardy', 0)} Double Jeopardy.")
        segs.append({"label": sg, "judul": f"Executive read {seg(sg)}", "isi": isi,
                     "nada": "kritis" if cnt.get("Double Jeopardy") else "info"})
    out["segmen"] = segs
    out["rekomendasi"] = recs or [{"temuan": "Belum ada pasangan dengan gap", "implikasi": "-", "aksi": "Pantau kuartal berikutnya",
                                   "owner": "Management"}]
    return out


def generate_narrative(ds: dict[str, Any], company: str, request: str = "") -> dict[str, Any]:
    from . import battlefield_data as bd
    from .report_engine import _generate_json

    base = fallback_narrative(ds)
    try:
        raw = _generate_json(narrative_prompt(ds, company, request), NARRATIVE_SCHEMA)
    except Exception:  # noqa: BLE001
        logger.exception("Narasi battlefield gagal dibuat; memakai narasi berbasis aturan")
        return base
    narr, dropped = clean_narrative(raw, bd.dataset_numbers(ds), CARD_KEYS)
    if dropped:
        logger.warning("Membuang %d kalimat narasi battlefield dengan angka di luar data", dropped)
    for k, v in base.items():
        if not narr.get(k):
            narr[k] = v
    return narr




# ==========================================================================
# Halaman (struktur V7)
# ==========================================================================
SEG_FULL = {"MCO": "MCO · Motor Cycle Oil", "PCO": "PCO · Passenger Car Oil", "COMMERCIAL": "Commercial · Diesel"}
AUDIENCES = [
    {"title": "Management C-Level", "body": "Prioritas portofolio, risiko bisnis, dan alokasi sumber daya."},
    {"title": "Brand Owners & Marketing", "body": "Produk head-to-head, arsitektur harga, gap planogram, dan peluang."},
    {"title": "Sales Regions", "body": "Prioritas produk per SR, exposure outlet, AV, dan aksi SR1–SR7."},
]
BAND_TONE = {"P1": "ir", "P2": "iw", "P3": "ib", "P4": "ig"}
BAND_CLS = {"P1": "h5c", "P2": "h4c", "P3": "h3c", "P4": "h1c"}
GUARD = "Carry outlet = exposure/distribusi, BUKAN market share. Cross-tab = asosiasi diagnostik, bukan bukti sebab-akibat."
TONE_STATUS = {"Pemenang Kompetitif": "ig", "Double Jeopardy": "ir", "Gap Harga": "ir", "Gap Eksekusi": "iw",
               "Gap Ekonomi": "iw", "Gap Ekonomi + Eksekusi": "iw"}
ACTION_OF = {a[0]: a[3].lower() for a in ACTIONS}
MOMENTUM_ACTIONS = [
    ("True Threat", "TRUE THREAT", "Outlet kompetitor ↑ + AV ↑ (vs pembanding)", "Sales + Brand",
     "Pertahankan KIMAP head-to-head: availability, visibility, rekomendasi mekanik", "Pertumbuhan kompetitor tertahan"),
    ("Conversion Window", "CONVERSION WINDOW", "Outlet kompetitor ↓ + AV ↓ (vs pembanding)", "Sales",
     "Konversi selektif outlet kompetitor yang melemah", "Exposure PTPL ↑"),
]


def rpl(v: Any) -> str:
    return "—" if v is None else "Rp " + num(round(v))


def idx(v: Any) -> str:
    return "—" if v is None else num(v)


def so_pct(v: Any) -> str:
    """SO Mix apa adanya (2 desimal dari kode), tanpa pembulatan tampilan."""
    from .visual_report.theme import fmt

    return "—" if v is None else fmt(v, unit="%")


def kline_cell(r: dict) -> str:
    cg = r.get("kline_cagr")
    if cg is None:
        return "—"
    return (f"{cg:+.1f}%".replace(".", ",").replace("-", "−") + f" · {r.get('kline_horizon') or 'KLine'}")


def evidence_cell(r: dict) -> str:
    cov = f"{r.get('coverage')}/{r.get('coverage_max', 5)}"
    return f"{cov} · gap — {r['evidence_gap']}" if r.get("evidence_gap") else cov


def bubble(r: dict) -> float:
    """Ukuran gelembung matriks = SO Mix; bila SO Mix tidak tersedia, outlet PTPL."""
    return r["so_mix"] if r.get("so_mix") is not None else float(r.get("ptpl_carry") or 0)


def attr_note(prios: list[dict]) -> str:
    base = ("Sumbu Y (daya tarik) = 50% skor CAGR bertanda (KLine, min–maks tabel KLine) + 50% skor SO Mix. "
            "Sumbu X (posisi kompetitif) = 100 − rata-rata risiko harga, ekonomi, dan planogram. Ukuran = SO Mix. "
            "Bila salah satu dimensi tidak tersedia, sumbu Y memakai dimensi yang ada.")
    if any(r.get("attr_proxy") for r in prios):
        base += (" Kategori tanpa KLine maupun SO Mix memakai proksi planogram (50% ukuran exposure + 50% pertumbuhan "
                 "exposure) dan diberi tanda pada tabel P03D.")
    return base + " Relatif terhadap portofolio yang dianalisis."


def _cards_raw(items: list[dict]) -> dict[str, Any]:
    return {"type": "insights", "items": items}


def _status_dot(st: str) -> str:
    return {"Pemenang Kompetitif": "d-g", "Double Jeopardy": "d-r", "Gap Harga": "d-r",
            "Data harga belum tersedia": "d-n"}.get(st, "d-w")


def _cat_dot(c: dict) -> str:
    if c.get("white_space"):
        return "d-r"
    d, a = c.get("delta_pct"), c.get("delta_av")
    if d is None or a is None:
        return "d-n"
    return "d-g" if d >= 0 and a >= 0 else "d-r" if d < 0 and a < 0 else "d-w"


def _cat_insight(c: dict) -> str:
    if c.get("white_space"):
        return f"White space: leader {c['leader']}; validasi kebutuhan pasar & kecocokan teknis sebelum masuk."
    d, a = c.get("delta_pct"), c.get("delta_av")
    if d is None or a is None:
        return "Belum ada pembanding periode; baca dari exposure dan AV periode berjalan."
    if d < 0 and a < 0:
        return "Exposure dan AV sama-sama turun → diagnosis distribusi / displacement kompetitor."
    if d < 0:
        return "Footprint turun meski AV membaik → periksa outlet yang hilang dan KIMAP tertinggal."
    if a < 0:
        return "Exposure naik tetapi AV melemah → perbaiki kualitas rak (availability & visibility)."
    return "Exposure dan AV naik → pertahankan momentum dan replikasi ke SR yang lemah."


def _check_txt(ok: bool | None, txt: str = "") -> dict:
    c = check(ok)
    return {**c, "t": f"{c['t']} {txt}".strip()} if ok is not None else c


def _sec_rows(rows: list[dict]) -> list[dict]:
    return rows or [{"cells": [{"t": "Tidak ada data pada periode ini", "cls": "fl"}]}]


# Ukuran halaman A4 lanskap (pt) — sama untuk HTML (297×210 mm), PDF, dan PPTX (841,89 × 595,28 pt).
PAGE_W_PT = 841.89 - 2 * 25.5          # lebar isi
BODY_PT = 462.0                        # tinggi isi HTML (210 mm − padding − header − footer), terkecil dari 3 format
GAP_PT = 3.75                          # jarak antar-blok (flex gap 5 px)
CHAR_PT = 2.75                         # lebar rata-rata 1 karakter teks tabel (Arial ±5,3 pt)
_GRID = {"g2": [1, 1], "g3": [1, 1, 1], "g4": [1, 1, 1, 1], "g5": [1] * 5, "g-6040": [0.6, 0.4], "g-4060": [0.4, 0.6]}
_CHART = {"lg": 157.5, "sm": 82.5, "xl": 210.0, "": 112.5}


def _lines(text: Any, width: float, char_pt: float = CHAR_PT) -> int:
    n = len(str(text or ""))
    return max(1, -(-int(n * char_pt) // max(int(width), 1)))


def _row_h(cells: list, widths: list[float], header: bool = False) -> float:
    """Tinggi baris (pt) dari jumlah baris teks terpanjang; `widths` = lebar kolom dalam pt."""
    most = 1
    for c, cw in zip(cells, widths):
        t = c.get("t") if isinstance(c, dict) else c
        most = max(most, _lines(t, cw - 6, 2.6 if header else CHAR_PT))
    return max(10.5, 4 + most * 7.2)   # HTML: 1 baris ±15 px, 2 baris ±25 px


def _table_parts(cols: list, rows: list, w: float) -> tuple[float, list[float]]:
    """(tinggi header + pinggiran, tinggi tiap baris) untuk tabel lebar-otomatis (HTML & PPTX `auto`)."""
    from .ptpl_design import auto_widths

    ws = auto_widths(cols, rows, w)
    head = _row_h([str(c).upper() for c in cols], ws, header=True) + 6
    hs = [10.5 if isinstance(r, dict) and r.get("cls") == "seg" else
          _row_h((r.get("cells") if isinstance(r, dict) else r) or [], ws) for r in rows]
    return head, hs


def _table_h(b: dict, w: float) -> float:
    head, hs = _table_parts(b.get("columns") or [], b.get("rows") or [], w)
    return head + sum(hs)


def _est(b: dict, w: float = PAGE_W_PT) -> float:
    """Perkiraan tinggi blok (pt), mengikuti ukuran renderer (ptpl_design) agar halaman terisi penuh tanpa luber."""
    t = b.get("type")
    if t == "sec":
        return 15
    if t == "sub":
        return 11
    if t == "kpis":
        return 63 if b.get("items") else 0
    if t == "chart":
        return _CHART.get(b.get("size", ""), _CHART[""]) + 4
    if t == "table":
        return _table_h(b, w)
    if t in ("insights", "cards"):
        return sum(22 + (int(len(str(i.get("body", ""))) * 3.0 / max(w - 10, 40)) + 1) * 7.2 + 3
                   for i in b.get("items") or [])
    if t == "note":
        return 4 + _lines(b.get("text"), w, 2.5) * 8
    if t == "text":
        return 4 + _lines(b.get("text"), w, 3.0) * 8
    if t == "products":
        return 195
    if t == "grid":
        ratios = _GRID.get(b.get("cols", "g2"), [1, 1])
        kids = b.get("children") or []
        total = w - 5 * (len(kids) - 1)
        rs = sum(ratios[:len(kids)]) or 1
        return max([sum(_est(x, total * ratios[i % len(ratios)] / rs) for x in col)
                    for i, col in enumerate(kids)] or [0]) + 2
    return 12


def _paged(base: dict, head: list[dict], sections: list[tuple], tail: list[dict], max_rows: int = 0,
           head_rows: int = 0) -> list[dict]:
    """Isi halaman sampai penuh berdasarkan perkiraan tinggi (pt); halaman lanjutan hanya bila halaman benar-benar
    penuh. `max_rows`/`head_rows` dipertahankan demi kompatibilitas (tidak dipakai lagi)."""
    w = PAGE_W_PT
    pages, cur = [], list(head)
    used = sum(_est(x, w) + GAP_PT for x in head)
    for title, acc, cols, widths, rows in sections:
        rows, i = _sec_rows(rows), 0
        head_h, hs = _table_parts(cols, rows, w)   # perkiraan dgn lebar otomatis seluruh baris
        fixed = 15 + 2 * GAP_PT + head_h
        while i < len(rows):
            room, n, h = BODY_PT - used - fixed, 0, 0.0
            while i + n < len(rows) and h + hs[i + n] <= room:
                h += hs[i + n]
                n += 1
            if n < min(3, len(rows) - i) and cur:      # sisa ruang terlalu kecil -> halaman baru
                pages.append(cur)
                cur, used = [], 0.0
                continue
            n = max(n, 1)
            h = sum(hs[i:i + n])
            cur += [{"type": "sec", "title": title + (" (lanjutan)" if i else ""), "acc": acc},
                    {"type": "table", "columns": cols, "widths": widths, "rows": rows[i:i + n], "auto": True}]
            used += fixed + h
            i += n
    for j, blk in enumerate(tail):
        hb = _est(blk, w) + GAP_PT
        keep = hb + (_est(tail[j + 1], w) + GAP_PT if blk.get("type") == "sec" and j + 1 < len(tail) else 0)
        if cur and used + keep > BODY_PT:                # judul bagian tidak ditinggal sendirian di bawah
            pages.append(cur)
            cur, used = [], 0.0
        cur.append(blk)
        used += hb
    if cur or not pages:
        pages.append(cur)
    out = []
    for j, blocks in enumerate(pages):
        p = {**base, "blocks": blocks}
        if j:
            p["kicker"] = f"{base['kicker']} · LANJUTAN"
        out.append(p)
    return out


def highlight_products(ds: dict[str, Any], limit: int = 3) -> list[dict]:
    """Produk sorotan (kartu bergambar): leader SKU kompetitor di white space terbesar per segmen.
    Bila segmen tanpa white space, dipakai leader kategori dengan exposure kompetitor terbesar di segmen itu."""
    leaders = ds.get("cat_leaders", [])
    out, seen = [], set()
    for sg in ("MCO", "PCO", "COMMERCIAL"):
        cand = [c for c in leaders if c["segmen"] == sg and c["white_space"]] or \
               [c for c in leaders if c["segmen"] == sg]
        if not cand:
            continue
        c = max(cand, key=lambda x: x["comp_exposure"])
        k = (c["brand"], c["series"])
        if k in seen:
            continue
        seen.add(k)
        out.append({**c, "kind": "white space" if c["white_space"] else "leader kategori"})
    return out[:limit]


def load_images(ds: dict[str, Any], uploads: dict[str, bytes] | None = None,
                auto: bool = True) -> tuple[dict, list[dict]]:
    """Foto SKU untuk produk yang di-highlight: unggahan user -> (auto) pustaka -> visual merchandiser -> tanpa foto.
    Kembalikan ({key: (bytes|None, sumber)}, ringkasan per produk). Tidak pernah gagal: error -> tanpa foto."""
    images, info = {}, []
    try:
        from . import product_images as pi

        uploads = uploads or {}
        for h in highlight_products(ds):
            k = pi.key(h["brand"], h["series"])
            if uploads.get(k):
                data, src = uploads[k], pi.SRC_CHAT
            elif auto:
                data, src = pi.lookup(h["brand"], h["series"], h.get("viscosity", ""))
            else:
                data, src = None, ""
            images[k] = (data, src)
            info.append({"produk": f"{h['brand']} {h['series']} ({h['label']})", "foto": src or "belum tersedia"})
    except Exception:  # noqa: BLE001
        logger.warning("Foto produk sorotan gagal dimuat; kartu tanpa foto", exc_info=True)
    return images, info


PHOTO_NOTE = {"unggahan user": "Foto: unggahan user.", "pustaka foto": "Foto: pustaka foto SKU.",
              "visual merchandiser": "Foto: crop rak Visual Merchandiser (tervalidasi / confidence tinggi)."}


def _product_cards(ds: dict[str, Any], images: dict[str, bytes | None], pa: str,
                   market: dict[str, dict] | None = None) -> list[dict]:
    from .product_images import key

    cards, market = [], market or {}
    for h in highlight_products(ds):
        mk = market.get(key(h["brand"], h["series"]))
        got = images.get(key(h["brand"], h["series"]))
        photo, src = got if isinstance(got, tuple) else (got, "")
        pr = h.get("price") or {}
        body = (f"{'Kandidat white space' if h['white_space'] else 'Leader kategori'} {h['label']}: exposure kompetitor "
                f"{num(h['comp_exposure'])} outlet. ")
        body += ("Jalur masuk: validasi demand & kecocokan teknis, uji program rak/availability di SR dengan exposure "
                 "terbesar, lalu bandingkan koridor harga sebelum keputusan." if h["white_space"] else
                 "Gunakan sebagai benchmark harga & eksekusi rak untuk produk PTPL di kategori yang sama.")
        kpis = [[num(h["carry"]), "Outlet carry"], [av(h["av"]), "AV score"],
                [rpl(pr.get("hj")) if pr else "—", "Harga jual/L survei"]]
        if mk:
            kpis.append([rpl(mk["harga_l"]), "Harga/L marketplace"])
        cards.append({"seg": f"{SEG_FULL.get(h['segmen'], h['segmen'])} · {h['kind']}",
                      "title": f"{h['brand']} · {h['series']} ({h['label']})",
                      "image": photo,
                      "kpis": kpis,
                      "body": body,
                      "source": (f"Harga: rata-rata Survei Harga Retail {pa} ({num(pr['n'])} sampel), per liter."
                                 if pr else "Harga survei untuk produk ini belum tersedia; tidak diisi asumsi.")
                      + (f" Harga marketplace: median {num(mk['n'])} listing per liter"
                         f"{' (' + mk['platform'] + ')' if mk.get('platform') else ''}, {mk.get('sumber') or 'data user'}."
                         if mk else "")
                      + (" " + PHOTO_NOTE[src] if photo and src in PHOTO_NOTE else "")})
    return cards


def build_pages(ds: dict[str, Any], narr: dict[str, Any], scope: str = "Nasional (SR1–SR7)",
                images: dict[str, bytes | None] | None = None, market: dict[str, dict] | None = None,
                extra: list[dict] | None = None) -> list[dict[str, Any]]:
    """Halaman V7. market = harga marketplace per produk sorotan (opsional); extra = bagian "Analisis Tambahan"
    (permintaan di luar template, berdiri sendiri) yang disisipkan sebelum halaman penutup."""
    images = images or {}
    pa, pb, has_b = ds["period"]["a"], ds["period"]["b"], ds["has_b"]
    ctx = {"pa": pa, "pb": pb, "has_b": has_b, "cmp": f"{pb} → {pa}" if has_b else pa, "src": ds.get("source_label"),
           "scope": scope, "images": images, "market": market or {},
           "common": page_common(ds, scope),
           "segs": [s for s in ("MCO", "PCO", "COMMERCIAL") if any(x["segmen"] == s for x in ds.get("categories", []))]}
    pages: list[dict] = []
    for part in (_p_intro, _p_clevel, _p_brand, _p_sales):
        pages += part(ds, narr, ctx)
    pages += extra or []
    pages.append({"layout": "closing", "kicker": "MARKETING INTELLIGENCE & RESEARCH · PTPL", "title": "Terima Kasih",
                  "sub": "Akhir presentasi",
                  "foot": f"Competitive Battlefield: Review on Planogram & Price Competitiveness, {pa}"})
    footer = footer_text(pa)
    for p in pages:   # gaya V7 di semua halaman: tema, footer MIR, tanpa tag gaya PTPL
        p.update({"theme": THEME, "footer": footer})
        p.pop("tag", None)
    return pages


def page_common(ds: dict[str, Any], scope: str = "Nasional (SR1–SR7)") -> dict[str, Any]:
    """Kepala halaman bersama (kanan atas, sumber) — juga dipakai bagian Analisis Tambahan."""
    pa, pb = ds["period"]["a"], ds["period"]["b"]
    return {"tag": TAG, "right": f"{pb} vs {pa} · {scope}" if ds["has_b"] else f"{pa} · {scope}",
            "source": ds.get("source_label"), "draft": False}


def footer_text(period_label: str) -> str:
    import re

    yr = re.search(r"(20\d\d)", str(period_label or ""))
    return f"Marketing Intelligence & Research — PTPL{' ' + yr.group(1) if yr else ''}   |   {FOOTER_LABEL}"


# --------------------------------------------------------------------------
def _p_intro(ds, narr, x) -> list[dict]:
    pa = x["pa"]
    dims = [("01 · PRODUCT", "Segmen → Usage → Viskositas → KIMAP → SKU PTPL"),
            ("02 · COMPETITOR", "Head-to-head brand → series pada KIMAP yang sama"),
            ("03 · PRICE", "Customer: harga jual/L · Outlet: margin/L · TOV/L"),
            ("04 · PLANOGRAM", "Exposure outlet → availability → visibility → AV"),
            ("05 · MOMENTUM", f"{x['cmp']} · SR1–SR7")]
    povs = [("Customer POV", "Harga jual survei per liter — harga yang dihadapi customer."),
            ("Outlet POV", "Margin per liter (harga jual − harga tebus) — economics langsung outlet."),
            ("Total Outlet Value", "Margin + trade promo + loyalty per liter, bila tersedia di kedua sisi."),
            ("KIMAP", "Kode unik produk PTPL; kompetitor dengan KIMAP sama = head-to-head.")]
    return [{"layout": "cover", "kicker": "MARKETING INTELLIGENCE & RESEARCH · PTPL",
             "title": f"Competitive Battlefield: Review on Planogram & Price Competitiveness, {pa}",
             "sub": "Dukungan keputusan eksekutif · Eksekusi Brand & Marketing · Prioritas Sales Regional",
             "meta": AUDIENCES, "foot": f"{x['cmp']} · {x['scope']} · Sumber: {x['src']}"},
            {**x["common"], "kicker": "P02 · KERANGKA ANALISIS", "title": "Battlefield dibaca dari 5 dimensi",
             "sub": "Produk · kompetitor · harga · planogram · momentum",
             "blocks": [{"type": "grid", "cols": "g5", "children": [[{"type": "cards", "items": [{"title": t, "body": b}]}]
                                                                    for t, b in dims]},
                        {"type": "grid", "cols": "g4", "children": [[{"type": "cards", "items": [{"title": t, "body": b}]}]
                                                                    for t, b in povs]},
                        _cards_raw([{"tone": "ib", "label": "GUARDRAIL", "title": "Cara membaca", "body": GUARD}])]}]


# --------------------------------------------------------------------------
def _p_clevel(ds, narr, x) -> list[dict]:  # noqa: C901
    pa, cmp_txt, common, segs, has_b = x["pa"], x["cmp"], x["common"], x["segs"], x["has_b"]
    c = ds.get("status_counts", {})
    pairs, cats = ds.get("pairs", []), ds.get("categories", [])
    seg_cards = {str(k.get("label", "")).upper(): k for k in narr.get("segmen", [])}
    prios = ds.get("priorities", [])
    pages = [{"layout": "divider", "kicker": "STAKEHOLDER REVIEW · 01", "title": "Management C-Level Wrapup",
              "body": "Ringkasan kondisi battlefield, perubahan posisi, prioritas, risiko utama, dan keputusan lintas segmen "
                      "untuk mengarahkan sumber daya perusahaan.", "foot": f"Competitive Battlefield · {pa}"}]

    # P03A overall review
    kpis = []
    for sg in segs:
        top = next((k for k in cats if k["segmen"] == sg and not k["small"]), None)
        if top:
            kpis.append({"label": f"{seg(sg)} · exposure kategori", "value": num(top["exposure"]),
                         "mono": f"{top['usage'].title()} {top['viscosity']}", "desc": "Exposure semua brand.", "tone": "kb"})
    ws = ds.get("white_space", [])
    if ws:
        kpis.append({"label": "White space terbesar", "value": num(ws[0]["exposure"]), "mono": ws[0]["label"],
                     "desc": f"Leader {ws[0]['leader']}; tanpa produk PTPL.", "tone": "kw"})
    blocks = [{"type": "kpis", "items": kpis[:4]}] if kpis else []
    for sg in segs:
        rows = [{"cells": [{"t": f"{k['usage'].title()} · {k['viscosity']}", "cls": "nm"}, num(k["exposure"]),
                           delta_cell(k["delta_pct"], pct), av(k["av"]), delta_cell(k["delta_av"], gap),
                           f"{k['leader']} · {num(k['leader_carry'])}",
                           f"{k['second']} · {num(k['second_carry'])}" if k["second"] else "—",
                           {"t": "WHITE SPACE", "cls": "h4c"} if k["white_space"] else num(k["ptpl_carry"])],
                 "cls": "hl" if k["white_space"] else ""}
                for k in [k for k in cats if k["segmen"] == sg and not k["small"]][:6]]
        card = seg_cards.get(sg)
        blocks += [{"type": "sec", "title": SEG_FULL[sg], "acc": f"{pa} · exposure kategori lintas brand"},
                   {"type": "grid", "cols": "g-6040", "children": [
                       [{"type": "table", "columns": ["Kategori", f"Outlet {pa}", "Δ outlet", "AV", "Δ AV", "Leader",
                                                      "2nd", "Outlet PTPL"],
                         "widths": [1.4, 0.8, 0.8, 0.6, 0.6, 1.4, 1.4, 0.9], "rows": _sec_rows(rows)}],
                       [_cards([card])] if card else [{"type": "note", "text": "Executive read belum tersedia."}]]}]
    blocks.append({"type": "note", "text": "Leader / 2nd = brand dengan outlet carry terbesar di kategori. " + GUARD})
    pages.append({**common, "kicker": "P03A · EXECUTIVE REVIEW · LANGKAH 1",
                  "title": narr.get("judul_utama") or "Overall review: kondisi battlefield per segmen & kategori",
                  "sub": f"Category exposure → execution → momentum · {cmp_txt}", "blocks": blocks})

    # P03B produk fokus
    def n_ok(key):
        return sum(1 for p in pairs if p[key] is True), sum(1 for p in pairs if p[key] is False)

    po, pn = n_ok("price_ok")
    eo, en = n_ok("eco_ok")
    lo, ln = n_ok("plan_ok")
    win = c.get("Pemenang Kompetitif", 0)
    kp3b = [{"label": "Customer price", "value": f"{po} OK / {pn} ✕", "mono": "PTPL lebih murah per liter",
             "desc": f"{len(pairs)} KIMAP head-to-head.", "tone": "kg" if po >= pn else "kr"},
            {"label": "Outlet economics", "value": f"{eo} OK / {en} ✕", "mono": "margin/L tidak lebih buruk",
             "desc": "Pembanding = kompetitor head-to-head.", "tone": "kg" if eo >= en else "kw"},
            {"label": "Planogram", "value": f"{lo} OK / {ln} ✕", "mono": f"rasio carry ≥ {ds['ratio_line']:g}% & gap AV ≥ 0",
             "desc": "Distribusi + kualitas rak.", "tone": "kg" if lo >= ln else "kw"},
            {"label": "Status nasional", "value": f"{win} / {len(pairs) - win}", "mono": "pemenang / perlu perbaikan",
             "desc": "Status tidak berubah karena sinyal regional.", "tone": "kb"}]
    cols3b = ["Usage · visco", "KIMAP", "Produk PTPL", "Head-to-head", "Outlet P/K", "AV P/K", "Harga", "Ekonomi/L",
              "TOV/L gap", "Rak", "Status", "Sinyal regional"]
    w3b = [1, 1, 1.4, 1.6, 0.9, 0.8, 0.9, 0.9, 0.8, 0.4, 1.3, 1]
    secs = []
    for sg in segs:
        ps = [p for p in pairs if p["segmen"] == sg]
        rows = [{"cells": [{"t": f"{p['usage'].title()} · {p['viscosity']}", "cls": "nm"}, p["kimap"], p["ptpl"],
                           f"{p['h2h']} · {p['h2h_series']}", f"{num(p['out_ptpl'])} / {num(p['out_comp'])}",
                           f"{av(p['av_ptpl'])} / {av(p['av_comp'])}",
                           _check_txt(p["price_ok"], pct(p["price_adv"]) if p["price_adv"] is not None else ""),
                           _check_txt(p["eco_ok"], rpl(p["eco_gap"]) if p["eco_gap"] is not None else ""),
                           delta_cell(p.get("tov_gap"), rpl) if p.get("tov_gap") is not None else {"t": "—", "cls": "fl"},
                           check(p["plan_ok"]), {"t": p["status"], "cls": STATUS_CLS.get(p["status"], "")},
                           ", ".join(p["weak_sr"][:3]) or "Pertahankan"]} for p in ps]
        secs.append((f"{SEG_FULL[sg]} · {len(ps)} produk fokus", f"{pa} · head-to-head nasional", cols3b, w3b, rows))
    pages += _paged({**common, "kicker": "P03B · EXECUTIVE REVIEW · LANGKAH 2",
                     "title": "Produk fokus — competitiveness analysis per KIMAP",
                     "sub": "Segmen → Usage → Viskositas → KIMAP · harga customer × ekonomi outlet × planogram"},
                    [{"type": "kpis", "items": kp3b}], secs,
                    [{"type": "note", "text": "Harga ✓ = PTPL lebih murah per liter; keunggulan harga = (HJ kompetitor − "
                                              "HJ PTPL)/HJ kompetitor. Ekonomi ✓ = margin/L PTPL ≥ kompetitor. TOV/L gap = "
                                              "(margin + trade promo + loyalty)/L PTPL − kompetitor. Sinyal regional = SR "
                                              "dengan rasio carry & AV sama-sama di bawah kompetitor; tidak mengubah status."}],
                    head_rows=6)

    # P03C perubahan periode + white space
    leaders = ds.get("cat_leaders", [])
    wsl = sorted([k for k in leaders if k["white_space"]], key=lambda k: -k["comp_exposure"])
    if has_b:
        mv = [p for p in pairs if p["price_adv_delta"] is not None and p["av_gap_delta"] is not None]
        top10 = sorted(pairs, key=lambda p: -p["out_ptpl"])[:10]
        press = [p for p in top10 if (p["price_adv_delta"] or 0) < 0 or (p["av_gap_delta"] or 0) < 0]
        better = [p for p in top10 if (p["price_adv_delta"] or 0) > 0 and (p["av_gap_delta"] or 0) > 0]
        shift = {"type": "matrix", "xTitle": f"Δ keunggulan harga {cmp_txt} (pp)", "yTitle": f"Δ gap AV {cmp_txt}",
                 "xUnit": "", "yUnit": "", "xLine": 0, "yLine": 0,
                 "quadrants": ["HARGA + AV MEMBAIK", "AV MEMBAIK", "HARGA + AV MELEMAH", "HARGA MEMBAIK"],
                 "points": [{"label": p["ptpl"][:22], "x": p["price_adv_delta"], "y": p["av_gap_delta"],
                             "size": p["out_ptpl"], "color": STATUS_COLOR[p["status"]]}
                            for p in sorted(mv, key=lambda p: -p["out_ptpl"])[:12]]}
        kp3c = [{"label": f"Pergeseran {cmp_txt}", "value": num(len(mv)), "mono": "pasangan dengan data 2 periode",
                 "desc": "Harga & AV terukur di kedua periode.", "tone": "kb"},
                {"label": "Tekanan pada exposure tinggi", "value": num(len(press)), "mono": "dari 10 KIMAP outlet terbesar",
                 "desc": "Keunggulan harga atau gap AV melemah.", "tone": "kr"},
                {"label": "White space kandidat", "value": num(len(wsl)), "mono": "kategori tanpa PTPL",
                 "desc": "Screening entry / konversi.", "tone": "kw"},
                {"label": "Benchmark membaik", "value": num(len(better)), "mono": "harga & AV sama-sama membaik",
                 "desc": "Dari 10 KIMAP outlet terbesar.", "tone": "kg"}]
        left = [{"type": "sec", "title": "1 · Battlefield existing — pergeseran", "acc": "ukuran = outlet PTPL"},
                {"type": "chart", "size": "xl", "spec": shift} if mv else
                {"type": "note", "text": "Belum ada pasangan dengan data harga dua periode."}]
    else:
        kp3c = [{"label": "White space kandidat", "value": num(len(wsl)), "mono": "kategori tanpa PTPL", "tone": "kw"}]
        left = [{"type": "note", "text": "Periode pembanding tidak tersedia; pergeseran posisi tidak dihitung."}]
    xs = sorted(k["comp_exposure"] for k in wsl)
    wsm = {"type": "matrix", "xTitle": f"Exposure kompetitor {pa}", "yTitle": f"AV kompetitor {pa}", "xUnit": "",
           "yUnit": "", "xLine": xs[len(xs) // 2] if xs else 0, "yLine": 1.5,
           "quadrants": ["BESAR + EKSEKUSI KUAT", "KECIL + EKSEKUSI KUAT", "KECIL + EKSEKUSI LEMAH", "BESAR + EKSEKUSI LEMAH"],
           "points": [{"label": k["label"][:22], "x": k["comp_exposure"], "y": k["av"], "size": k["comp_exposure"],
                       "color": SEG_COLOR.get(k.get("segmen"), "#5483A0")} for k in wsl[:10] if k["av"] is not None]}

    def pill(i, k):
        if i < 2:
            return "P1 STUDI ENTRY" if (k["av"] or 0) >= 1.5 else "P1 KONVERSI"
        return "P2 VALIDASI" if i < 4 else "P3 EMERGING"

    wrows = [{"cells": [{"t": k["label"], "cls": "nm"}, num(k["comp_exposure"]), av(k["av"]),
                        delta_cell(k["delta_pct"], pct), f"{k['brand']} · {k['series']}",
                        {"t": pill(i, k), "cls": "h5c" if i < 2 else "h3c" if i < 4 else "h1c"}]}
             for i, k in enumerate(wsl[:6])]
    pages.append({**common, "kicker": "P03C · MANAGEMENT VIEW · LANGKAH 3",
                  "title": f"Apa yang berubah {cmp_txt}?" if has_b else "Posisi battlefield & white space",
                  "sub": "Kiri: pergeseran posisi battlefield existing PTPL · kanan: ukuran × eksekusi white space kompetitor",
                  "blocks": [{"type": "kpis", "items": kp3c},
                             {"type": "grid", "cols": "g2", "children": [
                                 left,
                                 [{"type": "sec", "title": "2 · White space — ukuran × eksekusi", "acc": "garis AV 1,50"},
                                  {"type": "chart", "size": "lg", "spec": wsm} if wsm["points"] else
                                  {"type": "note", "text": "Tidak ada white space material."},
                                  {"type": "table", "columns": ["White space", "Exposure", "AV", "Δ leader", "Leader",
                                                                "Sudut pandang"],
                                   "widths": [1.6, 0.8, 0.5, 0.7, 1.5, 1.1], "rows": _sec_rows(wrows)}]]},
                             {"type": "note", "text": "Pergeseran = selisih keunggulan harga (pp) dan gap AV antar periode pada "
                                                      "KIMAP yang sama; perbandingan waktu tidak membuktikan sebab-akibat. "
                                                      "White space bukan otomatis rekomendasi peluncuran."}]})

    # P03D prioritas management (5 dimensi V7: KLine, SO Mix, risiko harga/ekonomi/planogram)
    som = ds.get("so_mix") or {}
    so_src = (f"SO Mix {som.get('source')} bulan {som.get('month')} (Kiloliter Approved; segmen, usage & viskositas "
              "dibaca dari nama produk, hanya oli mesin)" if som.get("available")
              else "SO Mix belum tersedia pada penarikan ini (ditampilkan —, bukti berkurang)")
    prow = [{"cells": [{"t": seg(r["segmen"]), "cls": "nm"}, r["usage"].title(), r["viscosity"], kline_cell(r),
                       so_pct(r.get("so_mix")), idx(r.get("idx_dyn")), idx(r.get("idx_so")), idx(r["idx_price"]),
                       idx(r["idx_eco"]), idx(r["idx_plan"]),
                       {"t": f"{r['band']} · {idx(r['priority'])}", "cls": BAND_CLS.get(r["band"], "")},
                       r.get("action") or r["reading"], evidence_cell(r)]}
            for r in prios]
    acts = [{"tone": BAND_TONE.get(r["band"], "ib"), "label": f"{r['band']} · {idx(r['priority'])}", "title": r["label"],
             "body": f"{r['reading']}. Risiko harga {idx(r['idx_price'])}, ekonomi {idx(r['idx_eco'])}, planogram "
                     f"{idx(r['idx_plan'])}; bukti {r.get('coverage')}/{r.get('coverage_max', 5)}."} for r in prios[:4]]
    pages += _paged({**common, "kicker": "P03D · MANAGEMENT PRIORITY · LANGKAH 4",
                     "title": (f"Prioritas pertama: {prios[0]['label']} ({prios[0]['band']})" if prios
                               else "Prioritas management"),
                     "sub": "Indeks prioritas relatif per Segmen × Usage × Kategori dari 5 dimensi — semakin tinggi, "
                            "semakin mendesak"},
                    [_cards_raw([
                        {"tone": "ib", "label": "FORMULA TRANSPARAN", "title":
                         "Indeks prioritas = rata-rata 5 indeks dimensi yang tersedia, dinormalisasi ke nilai tertinggi "
                         "kategori dengan bukti ≥ 4/5 (= 100)",
                         "body": "01 Dinamika pasar = |KLine CAGR| ÷ |CAGR| terbesar (arah dibaca terpisah; MCO = CAGR ML "
                                 "2024–2029, PCO/Commercial = KLine 2025–2030). 02 Kepentingan SO = SO Mix ÷ SO Mix "
                                 "tertinggi; SO Mix = porsi kiloliter sell-out dalam Segmen × Usage (bobot bisnis, bukan "
                                 "volume absolut). 03 Risiko harga customer, 04 risiko ekonomi outlet (margin/L), 05 risiko "
                                 f"planogram (rasio carry terhadap {ds['ratio_line']:g}% + gap AV) — rata-rata tertimbang "
                                 "outlet PTPL. Dimensi tanpa bukti tidak diberi proksi. Skala: P1 75–100 · P2 55–74 · "
                                 "P3 35–54 · P4 < 35."},
                        {"tone": "iw" if not som.get("available") else "ig", "label": "SUMBER DIMENSI",
                         "title": "KLine statis (MIR) · SO Mix dari sell-out BigQuery",
                         "body": f"KLine: {KLINE_SOURCE}. {so_src}. Risiko: survei Retail × Planogram {pa}."}])],
                    [("Indeks per kategori", pa, ["Segmen", "Usage", "Kategori", "KLine CAGR (nilai / horizon)",
                                                  "SO Mix (dalam segmen)", "Indeks dinamika", "Indeks kepentingan SO",
                                                  "Risiko harga", "Risiko ekonomi", "Risiko planogram",
                                                  "Indeks prioritas", "Bacaan strategis", "Kelengkapan bukti"],
                      [0.55, 0.6, 0.55, 0.95, 0.6, 0.55, 0.6, 0.5, 0.5, 0.55, 0.6, 3.3, 1.0], prow)],
                    ([{"type": "sec", "title": "Actionable insights", "acc": "prioritas tertinggi"},
                      {"type": "grid", "cols": "g4", "children": [[_cards_raw([a])] for a in acts]}] if acts else []) +
                    [{"type": "note", "text": "Alat prioritisasi relatif, bukan model kausal. Kategori white space tidak diberi "
                                              "indeks (tidak ada produk PTPL) dan disaring terpisah di P03C/P06."}],
                    max_rows=20, head_rows=4)

    # P03E peta portofolio
    pts = [r for r in prios if r["position"] is not None and r["attractiveness"] is not None]
    if pts:
        mat = {"type": "matrix", "xTitle": "Posisi kompetitif (100 − rata-rata risiko)", "yTitle": "Daya tarik battlefield",
               "xUnit": "", "yUnit": "", "xLine": 50, "yLine": 50,
               "quadrants": ["INVESTASI / PERLUAS", "PERBAIKI LALU INVESTASI", "EFISIENSI / PANTAU", "PERTAHANKAN / SELEKTIF"],
               "points": [{"label": r["label"][:22], "x": r["position"], "y": r["attractiveness"], "size": bubble(r),
                           "color": BAND_COLOR.get(r["band"], BAND_COLOR["P4"])}
                          for r in pts]}
        quad = {"INVESTASI / PERLUAS": [], "PERBAIKI LALU INVESTASI": [], "PERTAHANKAN / SELEKTIF": [],
                "EFISIENSI / PANTAU": []}
        for r in pts:
            hi_a, hi_p = r["attractiveness"] >= 50, r["position"] >= 50
            quad["INVESTASI / PERLUAS" if hi_a and hi_p else "PERBAIKI LALU INVESTASI" if hi_a else
                 "PERTAHANKAN / SELEKTIF" if hi_p else "EFISIENSI / PANTAU"].append(r["label"])
        desc = {"INVESTASI / PERLUAS": "Daya tarik tinggi + posisi kuat",
                "PERBAIKI LALU INVESTASI": "Daya tarik tinggi + posisi tertantang",
                "PERTAHANKAN / SELEKTIF": "Posisi kuat, daya tarik relatif lebih rendah",
                "EFISIENSI / PANTAU": "Daya tarik & posisi relatif rendah"}
        tones = dict(zip(quad, ("ig", "iw", "ib", "ir")))
        pages.append({**common, "kicker": "P03E · SINTESIS PORTOFOLIO C-LEVEL · LANGKAH 5",
                      "title": "Peta strategi portofolio — dari prioritas ke posisi strategis",
                      "sub": "P03D menjawab “seberapa mendesak?” → P03E menjawab “posisi strategis apa yang paling logis?”",
                      "blocks": [{"type": "grid", "cols": "g-6040", "children": [
                          [{"type": "sec", "title": "Matriks portofolio (GE/McKinsey-style, disesuaikan data survei)",
                            "acc": ("ukuran = SO Mix" if som.get("available") else "ukuran = outlet PTPL")
                                   + " · warna = skala prioritas"},
                           {"type": "chart", "size": "xl", "spec": mat}],
                          [{"type": "sec", "title": "Arketipe strategis"},
                           _cards_raw([{"tone": tones[q], "label": q, "title": ", ".join(v[:4]) or "—", "body": desc[q]}
                                       for q, v in quad.items()])]]},
                                 {"type": "note", "text": attr_note(prios)}]})
    return pages


# --------------------------------------------------------------------------
def _p_brand(ds, narr, x) -> list[dict]:  # noqa: C901
    pa, pb, cmp_txt, common, segs = x["pa"], x["pb"], x["cmp"], x["common"], x["segs"]
    pairs, cats = ds.get("pairs", []), ds.get("categories", [])
    leaders = ds.get("cat_leaders", [])
    prios = ds.get("priorities", [])
    wsl = sorted([k for k in leaders if k["white_space"]], key=lambda k: -k["comp_exposure"])
    pages = [{"layout": "divider", "kicker": "STAKEHOLDER REVIEW · 02", "title": "Brand Owners & Marketing Team Review",
              "body": "Diagnosis kompetisi per Usage × Viskositas × KIMAP: head-to-head, harga, eksekusi planogram, white "
                      "space, serta rekomendasi aktivasi brand dan marketing.", "foot": f"Competitive Battlefield · {pa}"}]

    # P04 battlefield nasional
    cols4 = ["Status", "Usage", "Viskositas", f"Exposure {pa}", "Δ outlet", "AV", "Δ AV", "Leader", "Outlet PTPL",
             "Insight brand owner"]
    w4 = [0.5, 0.9, 0.8, 0.8, 0.7, 0.5, 0.6, 1.3, 0.7, 3.2]
    secs4 = [(f"{SEG_FULL[sg]} · {sum(1 for k in cats if k['segmen'] == sg and not k['small'])} kategori", pa, cols4, w4,
              [{"cells": [{"t": "", "dot": _cat_dot(k)}, k["usage"].title(), k["viscosity"], num(k["exposure"]),
                          delta_cell(k["delta_pct"], pct), av(k["av"]), delta_cell(k["delta_av"], gap),
                          f"{k['leader']} · {num(k['leader_carry'])}", num(k["ptpl_carry"]), _cat_insight(k)],
                "cls": "hl" if k["white_space"] else ""} for k in cats if k["segmen"] == sg and not k["small"]])
             for sg in segs]
    pages += _paged({**common, "kicker": "P04 · BRAND MANAGER · EXISTING COMPETITION",
                     "title": "National battlefield — Segmen × Usage × Viskositas",
                     "sub": f"Δ outlet & Δ AV = momentum survei {cmp_txt}; baris kuning = white space"}, [], secs4,
                    [{"type": "note", "text": "● hijau = exposure & AV naik · ● kuning = campuran · ● merah = keduanya turun "
                                              "atau white space. " + GUARD}])

    # P05 arsitektur harga kompetitor
    cols5 = ["Kategori", "Exposure kompetitor", "Top competitor · series", "2nd competitor", "Harga jual/L", "HTO/L",
             "Margin/L", "TOV/L", "Survei harga"]
    w5 = [1.3, 0.8, 1.7, 1.5, 0.8, 0.8, 0.7, 0.7, 0.8]
    secs5 = []
    for sg in segs:
        rows = []
        for k in [k for k in leaders if k["segmen"] == sg]:
            pr = k.get("price") or {}
            rows.append({"cells": [{"t": f"{k['usage'].title()} · {k['viscosity']}", "cls": "nm"}, num(k["comp_exposure"]),
                                   f"{k['brand']} · {k['series']}",
                                   f"{k['second']['brand']} · {k['second']['series']}" if k["second"] else "—",
                                   rpl(pr.get("hj")), rpl(pr.get("hto")), rpl(pr.get("marg")), rpl(pr.get("tov")),
                                   {"t": "ADA", "cls": "h2c"} if pr else {"t": "TIDAK TERSEDIA", "cls": "fl"}]})
        secs5.append((SEG_FULL[sg], f"{pa} · harga = rata-rata survei leader per liter", cols5, w5, rows))
    pages += _paged({**common, "kicker": "P05 · BRAND MANAGER · COMPETITIVE LANDSCAPE",
                     "title": "Competitive landscape — brand, series & arsitektur harga",
                     "sub": "Kompetitor diurutkan berdasarkan carry exposure planogram; harga hanya bila brand cocok di survei"},
                    [], secs5, [{"type": "note", "text": f"Harga = rata-rata Survei Harga Retail {pa} untuk brand leader di "
                                                         f"kategori yang sama (≥ {ds['min_price_n']} sampel), per liter; tanpa "
                                                         "kecocokan ditandai TIDAK TERSEDIA — tidak diimputasi."}])

    # P06A white space
    if wsl:
        mx_e = wsl[0]["comp_exposure"] or 1

        def sig(e):
            return "HIGH" if e >= 0.5 * mx_e else "MEDIUM" if e >= 0.15 * mx_e else "NICHE"

        dmap = {k["label"]: k["delta_pct"] for k in cats}
        hb = {"type": "hbar", "labels": [k["label"] for k in wsl[:10]], "unit": "",
              "series": [{"name": f"Exposure kompetitor {pa}", "data": [k["comp_exposure"] for k in wsl[:10]],
                          "color": "#6D93AE"}]}
        t1 = [{"cells": [{"t": k["label"], "cls": "nm"}, num(k["comp_exposure"]), av(k["av"]),
                         delta_cell(dmap.get(k["label"]), pct),
                         {"t": sig(k["comp_exposure"]),
                          "cls": {"HIGH": "h5c", "MEDIUM": "h3c"}.get(sig(k["comp_exposure"]), "h1c")}]} for k in wsl[:9]]
        t2 = [{"cells": [{"t": k["label"], "cls": "nm"}, f"{k['brand']} · {k['series']}", num(k["carry"]), av(k["av"]),
                         rpl((k.get("price") or {}).get("hj")), rpl((k.get("price") or {}).get("hto")),
                         "Survei harga" if k.get("price") else "Tidak tersedia"]} for k in wsl[:9]]
        pages.append({**common, "kicker": "P06A · BRAND MANAGER · WHITE SPACE",
                      "title": f"White space terbesar: {wsl[0]['label']} ({num(wsl[0]['comp_exposure'])} outlet kompetitor)",
                      "sub": "Materialitas × competitor leader & harga — kategori tanpa produk PTPL",
                      "blocks": [{"type": "chart", "size": "", "spec": hb},
                                 {"type": "grid", "cols": "g-4060", "children": [
                                     [{"type": "sec", "title": "1 · POV viskositas — ukuran & momentum"},
                                      {"type": "table", "columns": ["Kategori", "Exposure", "AV", "Δ outlet", "Sinyal"],
                                       "widths": [1.8, 0.8, 0.5, 0.7, 0.7], "rows": t1}],
                                     [{"type": "sec", "title": "2 · POV product leader — benchmark per kategori"},
                                      {"type": "table", "columns": ["Kategori", "Brand · series", "Carry", "AV",
                                                                    "Harga jual/L", "HTO/L", "Sumber harga"],
                                       "widths": [1.5, 1.8, 0.6, 0.5, 0.8, 0.8, 0.9], "rows": t2}]]},
                                 {"type": "note", "text": "Tabel 1 = exposure total kategori; tabel 2 = carry & AV SKU leader "
                                                          "(tidak boleh disamakan). Sinyal: HIGH ≥ 50% exposure white space "
                                                          "terbesar, MEDIUM ≥ 15%, selain itu NICHE. White space bukan otomatis "
                                                          "rekomendasi peluncuran."}]})

    # P06B bukti + foto SKU produk sorotan
    prods = _product_cards(ds, x["images"], pa, x.get("market"))
    if prods:
        opp = [{"label": k["label"], "value": num(k["comp_exposure"]), "mono": f"exposure · AV {av(k['av'])}",
                "desc": f"Leader {k['brand']} · {k['series']}", "tone": "kr" if i == 0 else "kw"} for i, k in enumerate(wsl[:4])]
        pages.append({**common, "kicker": "P06B · BRAND MANAGER · WHITE SPACE EVIDENCE",
                      "title": "Kompetitor kuat & jalur masuk pasar — bukti planogram + harga survei",
                      "sub": "Foto SKU dan harga mengikuti produk yang di-highlight (leader kompetitor per segmen)",
                      "blocks": ([{"type": "kpis", "items": opp}] if opp else []) + [
                          {"type": "sec", "title": "Produk sorotan", "acc": "benchmark kompetitor terkuat per segmen"},
                          {"type": "products", "items": prods},
                          _cards_raw([{"tone": "iw", "label": "DECISION GATE", "title":
                                       "White space menjadi kandidat pengembangan produk hanya setelah tervalidasi",
                                       "body": "Market size, vehicle parc, kecocokan teknis, harga yang berlaku, economics "
                                               "outlet, konsentrasi kompetitor, dan strategic fit."}]),
                          {"type": "note", "text": "Kartu menampilkan produk yang di-highlight, bukan pasangan SKU satu-per-satu "
                                                   "untuk semua white space. Harga = survei outlet per liter"
                                                   + ("; harga marketplace = median listing dari data user."
                                                      if x.get("market") else " (bukan marketplace).")}]})

    # P07–P09 per segmen
    for no, sg in zip(("P07", "P08", "P09"), segs):
        pages += _segment_pages(ds, x, no, sg, pairs, prios)

    # P10 momentum kompetitor
    th = ds.get("threats", [])[:10]
    conv = ds.get("conversion", [])
    tb = {"type": "hbar", "labels": [f"{t['brand']} {t['series']}"[:30] for t in th], "unit": "%",
          "series": [{"name": f"Pertumbuhan outlet {cmp_txt}", "data": [t["growth_pct"] for t in th],
                      "color": "#6F9C83"}]}

    def mrow(t):
        return {"cells": [{"t": f"{t['brand']} · {t['series']}", "cls": "nm"}, seg(t["segmen"]), t["kimap"],
                          t["ptpl_h2h"] or "Tanpa PTPL", num(t["out_b"]), num(t["out_a"]), delta_cell(t["delta"], num),
                          pct(t["growth_pct"]), delta_cell(t["delta_av"], gap),
                          {"t": t["type"], "cls": "h5c" if t["type"] == "TRUE THREAT" else
                           "h4c" if "THREAT" in t["type"] else "h2c"}]}

    mcols = ["Brand · series", "Segmen", "KIMAP", "PTPL head-to-head", f"Outlet {pb or '-'}", f"Outlet {pa}", "Δ",
             "Growth", "Δ AV", "Tipe"]
    mw = [1.6, 0.7, 0.9, 1.4, 0.7, 0.7, 0.5, 0.6, 0.5, 1.2]
    pages += _paged({**common, "kicker": "P10 · COMPETITOR MOMENTUM & THREAT",
                     "title": (f"{th[0]['brand']} {th[0]['series']} tumbuh +{num(th[0]['delta'])} outlet" if th
                               else "Momentum kompetitor di level brand + series"),
                     "sub": "Musuh utama dibaca di level brand + series per KIMAP"},
                    [{"type": "chart", "size": "", "spec": tb} if th else
                     {"type": "note", "text": "Periode pembanding tidak tersedia; momentum tidak dihitung."}],
                    [("Threat / momentum naik", cmp_txt, mcols, mw, [mrow(t) for t in th]),
                     ("Potensi / momentum turun (conversion window)", cmp_txt, mcols, mw, [mrow(t) for t in conv])],
                    [{"type": "grid", "cols": "g3", "children": [[_cards_raw([i])] for i in [
                        {"tone": "ir", "label": "KOMPETITOR MENGUAT · DEFEND", "title": "Perkuat pertahanan KIMAP",
                         "body": "Aktivasi outlet, cek stock-out, perbaiki visibility & rekomendasi mekanik, evaluasi koridor "
                                 "harga dan TOV pada KIMAP head-to-head."},
                        {"tone": "ig", "label": "KOMPETITOR MELEMAH · EXPAND", "title": "Rebut outlet yang ditinggalkan",
                         "body": "Kampanye konversi outlet, kunjungan sales terarah, trial, pastikan supply & SKU tersedia."},
                        {"tone": "ib", "label": "VALIDATE", "title": "Gabungkan carry dengan AV, harga, TOV, regional",
                         "body": "Carry ↑ + AV ↑ = ancaman nyata; carry ↑ + AV ↓ = listing bertambah tetapi eksekusi lemah; "
                                 "carry ↓ + AV ↓ = conversion window."}]]}], head_rows=12 if th else 1)
    return pages


def _segment_pages(ds, x, no, sg, pairs, prios) -> list[dict]:
    pa, cmp_txt, common = x["pa"], x["cmp"], x["common"]
    pages: list[dict] = []
    ps = [p for p in pairs if p["segmen"] == sg]
    rows = [{"cells": [{"t": "", "dot": _status_dot(p["status"])}, p["usage"].title(), p["viscosity"], p["kimap"],
                       p["ptpl"], p["h2h"], p["h2h_series"], num(p["out_ptpl"]), num(p["out_comp"]),
                       delta_cell(p["av_gap"], gap), delta_cell(p["price_adv"], pct),
                       delta_cell(p.get("tov_gap"), rpl) if p.get("tov_gap") is not None else {"t": "—", "cls": "fl"},
                       {"t": p["status"], "cls": STATUS_CLS.get(p["status"], "")}]} for p in ps]
    ins = [{"tone": TONE_STATUS.get(p["status"], "ib"), "label": f"{p['kimap']} · {p['status']}",
            "title": f"{p['ptpl']} vs {p['h2h']} {p['h2h_series']}",
            "body": f"Outlet {num(p['out_ptpl'])} vs {num(p['out_comp'])}; AV {av(p['av_ptpl'])} vs {av(p['av_comp'])}; "
                    f"keunggulan harga {pct(p['price_adv'])}. Aksi: {ACTION_OF.get(p['status'], 'pantau')}."}
           for p in sorted(ps, key=lambda p: -p["out_ptpl"])[:3]]
    pages += _paged({**common, "kicker": f"{no} · BRAND MANAGER · {seg(sg).upper()}",
                     "title": f"{SEG_FULL[sg]} — head-to-head per KIMAP",
                     "sub": "Harga customer bukan proksi kekuatan planogram: baca harga, TOV, dan rak bersama-sama"}, [],
                    [(f"Head-to-head {seg(sg)}", f"{len(ps)} KIMAP · {pa}",
                      ["", "Usage", "Visco", "KIMAP", "Seri PTPL", "Kompetitor", "Series", "Outlet PTPL", "Outlet komp.",
                       "Gap AV", "Keunggulan harga", "TOV/L gap", "Status"],
                      [0.25, 0.8, 0.6, 0.9, 1.3, 1, 1.3, 0.7, 0.7, 0.6, 0.8, 0.8, 1.3], rows)],
                    [{"type": "grid", "cols": "g3", "children": [[_cards_raw([i])] for i in ins]}] if ins else [],
                    max_rows=22)
    tier = ds.get("second_tier", {}).get(sg, [])
    trows = [{"cells": [{"t": t["viscosity"], "cls": "nm"}, t["brand"], t["series"],
                        f"{t['ptpl_h2h']} · {t['kimap']}" if t["ptpl_h2h"] else t["kimap"], num(t["carry"]),
                        delta_cell(t["delta_pct"], pct), av(t["av"]), delta_cell(t["delta_av"], gap), rpl(t["hj"]),
                        rpl(t["hto"]), "Survei harga" if t["hj"] is not None else "Tidak ditemukan"]} for t in tier]
    up = sum(1 for t in tier if (t["delta_pct"] or 0) > 0)
    pages += _paged({**common, "kicker": f"{no}A · BATTLEFIELD & SECOND TIER",
                     "title": f"{SEG_FULL[sg]} — secondary brand battlefield",
                     "sub": "Brand di luar First Tier (5 brand kompetitor dengan carry terbesar) yang head-to-head dengan KIMAP PTPL"},
                    [{"type": "kpis", "items": [
                        {"label": "Produk second tier terbaca", "value": num(len(tier)), "mono": pa, "tone": "kb"},
                        {"label": "Carry naik", "value": num(up), "mono": cmp_txt, "desc": "Bukan bukti switching konsumen.",
                         "tone": "kw"}]}],
                    [("Second tier", pa, ["Visco", "Brand", "Series", "Produk PTPL head-to-head", "Outlet carry", "Δ outlet",
                                          "AV", "Δ AV", "Harga jual/L", "HTO/L", "Sumber harga"],
                      [0.6, 0.9, 1.4, 1.8, 0.7, 0.7, 0.5, 0.6, 0.8, 0.8, 0.9], trows)],
                    [{"type": "note", "text": "Bila carry second tier naik di kategori yang sama sementara harga/L lebih rendah, "
                                              "sinyal konsisten dengan konsumen makin price-conscious — konfirmasi butuh panel "
                                              "outlet yang sama atau data transaksi."}], head_rows=6)
    pr_s = [r for r in prios if r["segmen"] == sg]
    pts = [r for r in pr_s if r["position"] is not None and r["attractiveness"] is not None]
    if pr_s:
        ms = {"type": "matrix", "xTitle": "Posisi kompetitif", "yTitle": "Daya tarik battlefield", "xUnit": "", "yUnit": "",
              "xLine": 50, "yLine": 50, "quadrants": ["INVESTASI / SCALE", "PERBAIKI LALU INVESTASI", "PANTAU", "PERTAHANKAN"],
              "points": [{"label": f"{r['usage'].title()} {r['viscosity']}", "x": r["position"], "y": r["attractiveness"],
                          "size": bubble(r), "color": SEG_COLOR.get(sg, "#5483A0")} for r in pts]}
        mrows = [{"cells": [{"t": f"{r['usage'].title()} · {r['viscosity']}", "cls": "nm"}, idx(r["attractiveness"]),
                            idx(r["idx_price"]), idx(r["idx_eco"]), idx(r["idx_plan"]), idx(r["position"]),
                            {"t": f"{r['band']} · {idx(r['priority'])}", "cls": BAND_CLS.get(r["band"], "")}, r["reading"]]}
                 for r in pr_s]
        pages.append({**common, "kicker": f"{no}B · PORTFOLIO STRATEGY MATRIX",
                      "title": f"{SEG_FULL[sg]} — matriks portofolio", "sub": "Daya tarik battlefield × posisi kompetitif",
                      "blocks": [{"type": "grid", "cols": "g-4060", "children": [
                          [{"type": "chart", "size": "xl", "spec": ms} if pts else
                           {"type": "note", "text": "Posisi belum dapat dihitung."}],
                          [{"type": "table", "columns": ["Kategori", "Daya tarik", "Risiko harga", "Risiko ekonomi",
                                                         "Risiko rak", "Posisi", "Prioritas", "Bacaan strategis"],
                            "widths": [1.1, 0.6, 0.6, 0.6, 0.6, 0.5, 0.8, 2.2], "rows": mrows[:22]}]]},
                                 {"type": "note", "text": "Indeks relatif dalam portofolio yang dianalisis; lihat P03D untuk "
                                                          "formula."}]})
    return pages


# --------------------------------------------------------------------------
def _p_sales(ds, narr, x) -> list[dict]:
    pa, cmp_txt, common, has_b = x["pa"], x["cmp"], x["common"], x["has_b"]
    pairs = ds.get("pairs", [])
    pages = [{"layout": "divider", "kicker": "STAKEHOLDER REVIEW · 03", "title": "Sales Regional Review",
              "body": "Terjemahkan sinyal nasional menjadi prioritas regional: produk yang diserang, dipertahankan, "
                      "dikonversi, atau dipantau berdasarkan carry, AV, dan bukti harga.",
              "foot": f"Competitive Battlefield · {pa}"}]

    # P11 regional battlefield
    regs = ds.get("regions", [])
    segs5 = ["MCO", "PCO", "COMMERCIAL"]
    rs = {"type": "stack", "labels": [r["sr"] for r in regs],
          "series": [{"name": seg(s_), "data": [r["double_weakness"].get(s_, 0) for r in regs],
                      "color": SEG_COLOR[s_]} for s_ in segs5
                     if any(r["double_weakness"].get(s_, 0) for r in regs)]}
    has_dw = any(r["dw_total"] for r in regs)
    rrows = [{"cells": [{"t": "", "dot": "d-r" if r["dw_total"] >= 5 else "d-w" if r["dw_total"] else "d-g"},
                        {"t": r["sr"], "cls": "nm"}] + [str(r["double_weakness"].get(s_, 0)) for s_ in segs5] +
              [{"t": str(r["dw_total"]), "cls": "h5c" if r["dw_total"] >= 3 else "h3c" if r["dw_total"] else "h1c"}]}
             for r in regs]
    trow = [{"cells": [{"t": r["sr"], "cls": "nm"}, seg(t["segmen"]), f"{t['brand']} · {t['series']}", t["kimap"],
                       t["ptpl_h2h"] or "Tanpa PTPL", delta_cell(t["delta"], num), pct(t["growth_pct"]),
                       delta_cell(t["delta_av"], gap), t["type"]]}
            for r in regs for t in (r.get("top_threats") or [])]
    pages += _paged({**common, "kicker": "P11 · SALES REGIONAL MANAGER",
                     "title": (f"{max(regs, key=lambda r: r['dw_total'])['sr']} paling padat double weakness" if has_dw
                               else "Regional battlefield — prioritas sampai Segmen → KIMAP"),
                     "sub": "Double weakness = rasio carry PTPL di bawah ambang DAN AV di bawah kompetitor utama di SR"},
                    [{"type": "grid", "cols": "g2", "children": [
                        [{"type": "sec", "title": "Double weakness per SR", "acc": f"{pa} · jumlah KIMAP"},
                         {"type": "chart", "size": "lg", "spec": rs} if has_dw else
                         {"type": "note", "text": "Tidak ada KIMAP double weakness di periode ini."}],
                        [{"type": "sec", "title": "Ringkasan per SR"},
                         {"type": "table", "columns": ["", "SR", "MCO", "PCO", "Commercial", "Total"],
                          "widths": [0.3, 0.6, 0.6, 0.6, 0.8, 0.6], "rows": _sec_rows(rrows)}]]}],
                    [("Momentum kompetitor paling relevan per SR", cmp_txt if has_b else "butuh periode pembanding",
                      ["SR", "Segmen", "Brand · series", "KIMAP", "PTPL head-to-head", "Δ outlet", "Growth", "Δ AV", "Tipe"],
                      [0.5, 0.7, 1.6, 0.9, 1.5, 0.6, 0.6, 0.5, 1.3], trow)],
                    [_cards(narr.get("regional", [])[:2])], head_rows=15)

    # P12 prioritas produk per SR
    rp_rows = []
    for g_ in ds.get("regional_priorities", []):
        for it in g_["items"]:
            rp_rows.append({"cells": [{"t": g_["sr"] if it["rank"] == 1 else "", "cls": "nm"}, str(it["rank"]), it["label"],
                                      f"{it['ptpl']} · {it['kimap']}",
                                      f"{num(it['ptpl_carry'])} vs {it['leader']} {num(it['leader_carry'])}",
                                      delta_cell(it["av_gap"], gap),
                                      {"t": it["action"], "cls": {"ATTACK / CONVERT": "h5c", "FIX / BUILD": "h3c"}.get(
                                          it["action"], "h2c")}]})
    pages += _paged({**common, "kicker": "P12 · REGIONAL PORTFOLIO & ACTION MAP", "title": "Prioritas produk per Sales Region",
                     "sub": "Tiga KIMAP prioritas lokal per SR — diserang, diperbaiki, atau dipertahankan"},
                    [], [("Prioritas per SR", pa, ["SR", "#", "Segmen · kategori", "Produk PTPL · KIMAP",
                                                   "Outlet PTPL vs leader", "Gap AV", "Aksi"],
                          [0.5, 0.3, 1.6, 2, 1.8, 0.6, 1.1], rp_rows)],
                    [{"type": "note", "text": f"ATTACK / CONVERT = rasio carry < {ds['ratio_line']:g}% dan AV di bawah leader; "
                                              "FIX / BUILD = salah satu lemah; DEFEND / MONITOR = keduanya aman. Sebelum "
                                              "mengunci target, Sales Region memvalidasi outlet sasaran, harga aktual, program "
                                              "TOV, dan supply."}])

    # P13 action matrix
    arows = []
    for diag, signal, owner, action, metric in ACTIONS:
        ex = [p for p in pairs if p["status"] == diag]
        arows.append({"cells": [{"t": diag, "cls": "nm"}, signal, str(len(ex)),
                                ", ".join(p["ptpl"] for p in ex[:2]) or "—", owner, action, metric],
                      "cls": "hl" if diag == "Double Jeopardy" and ex else ""})
    # Diagnosis momentum kompetitor (master prompt §9 / V7 P13): dari P10, bukan status produk PTPL
    moms = (ds.get("threats") or []) + (ds.get("conversion") or [])
    for diag, typ, signal, owner, action, metric in MOMENTUM_ACTIONS:
        ex = [m for m in moms if m.get("type") == typ]
        arows.append({"cells": [{"t": diag, "cls": "nm"}, signal, str(len(ex)) if ds.get("has_b") else "n/a",
                                ", ".join(f"{m['brand']} {m['series']}" for m in ex[:2]) or "—", owner, action, metric]})
    rec_rows =[{"cells": [{"t": r["temuan"], "cls": "nm"}, r["implikasi"], r["aksi"], r["owner"]]}
                for r in narr.get("rekomendasi", [])[:6]]
    pages.append({**common, "kicker": "P13 · ACTIONABLE INSIGHTS", "title": "Action matrix — dari diagnosis ke owner",
                  "sub": "Prinsip: jangan membuat aksi harga untuk masalah distribusi/eksekusi, dan sebaliknya",
                  "blocks": [{"type": "table", "columns": ["Diagnosis", "Sinyal", "Jumlah", "Contoh produk", "Owner", "Aksi",
                                                           "Metrik sukses"],
                              "widths": [1.3, 1.6, 0.5, 1.9, 1.2, 2.2, 1.4], "rows": arows},
                             {"type": "sec", "title": "Rekomendasi", "acc": "Management · Brand Owner · Sales Region"},
                             {"type": "table", "columns": ["Temuan", "Implikasi", "Aksi", "Owner"],
                              "widths": [2.2, 2.2, 2.6, 1], "rows": _sec_rows(rec_rows)}]})

    # P14 validation trail
    vrows = [{"cells": [{"t": p["kimap"], "cls": "nm"}, p["ptpl"], num(p["out_ptpl"]), av(p["av_ptpl"]),
                        num(p["n_price_ptpl"]), num(p["n_price_comp"]), p["price_basis"],
                        {"t": "TERVALIDASI", "cls": "h2c"} if p["price_ok"] is not None else
                        {"t": "HARGA BELUM CUKUP", "cls": "h3c"}]} for p in pairs]
    notes = [f"Kunci gabung harga × rak: KIMAP. Harga per liter dari survei retail (AVAILABILITY 1, outlier DATA USE, "
             f"≥ {ds['min_price_n']} sampel); outlet & AV dari survei planogram (satu outlet satu suara)."]
    if not has_b:
        notes.append("Periode pembanding tidak tersedia; momentum berisi n/a.")
    if not ds.get("has_price"):
        notes.append("Data harga retail tidak tersedia untuk periode ini.")
    pages += _paged({**common, "kicker": "P14 · APPENDIX · VALIDATION TRAIL", "title": "Validasi per produk",
                     "sub": "Jejak sumber angka per KIMAP"}, [],
                    [("Validasi KIMAP", pa, ["KIMAP", "Seri PTPL", "Outlet", "AV", "Sampel harga PTPL", "Sampel pembanding",
                                             "Basis harga", "Status"], [0.9, 1.5, 0.7, 0.5, 0.8, 0.8, 1.5, 0.9], vrows)],
                    [{"type": "note", "text": " ".join(notes)},
                     {"type": "sec", "title": "Sumber data & metodologi", "acc": "Jejak angka laporan"},
                     {"type": "table", "columns": ["Komponen", "Sumber / rumus"], "widths": [1.4, 6.6],
                      "rows": _sec_rows(lineage_rows(ds))}])
    return pages


def lineage_rows(ds: dict[str, Any]) -> list[dict]:
    """Pemetaan sumber data & rumus (master prompt MIR §2, §12, §14): dari mana setiap kelompok angka berasal."""
    per = ds.get("period", {})
    so = ds.get("so_mix") or {}
    so_txt = (f"Sell-out {so.get('source') or 'BigQuery'} bulan {so.get('month')}: porsi Kiloliter Approved dalam "
              "Segmen × Usage (segmen, usage, viskositas dibaca dari nama produk, hanya oli mesin)"
              if so.get("available") else "Tidak tersedia untuk periode ini — dimensi SO ditampilkan “—”")
    rows = [
        ("Periode", f"Utama {per.get('a')}" + (f" · baseline/pembanding {per.get('b')}" if per.get("b") else "")
         + " (kuartal kalender; hanya bulan yang ada di data yang terhitung)"),
        ("Sumber", (ds.get("notes") or {}).get("sumber") or ds.get("source_label") or "BigQuery"),
        ("Planogram", "Outlet carry = jumlah outlet unik yang men-carry; AV = rata-rata skor AV survei rak (satu outlet satu "
                      "suara). Carry = exposure, bukan market share."),
        ("Harga & margin", f"Rata-rata harga jual, harga tebus, margin, TOV survei per KIMAP (≥ {ds.get('min_price_n')} "
                           "sampel); kunci gabung KIMAP — kompetitor dengan KIMAP sama = head-to-head."),
        ("Status produk", "Harga ✓ = harga jual PTPL lebih rendah; Ekonomi ✓ = margin PTPL tidak lebih kecil; Planogram ✓ "
                          f"= rasio carry ≥ {ds.get('ratio_line'):g}% dan gap AV ≥ 0."),
        ("Dinamika pasar", f"{KLINE_SOURCE}; MCO CAGR ML 2024–2029, PCO/Commercial 2025–2030 (horizon berbeda, "
                           "dibaca relatif)."),
        ("Kepentingan SO", so_txt),
        ("Indeks prioritas", "Rata-rata indeks dimensi yang tersedia, dinormalisasi ke kategori dengan ≥ 4/5 bukti; "
                             "data kosong ditandai “—”, tidak diisi proksi."),
    ]
    return [{"cells": [{"t": k, "cls": "nm"}, v]} for k, v in rows]
