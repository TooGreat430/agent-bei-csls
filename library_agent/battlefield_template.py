"""Battlefield dari CONTOH HTML user ("cetakan") — flex sesuai master prompt & permintaan modifikasi user.

Alur (keputusan 30 Des 2026, keluhan MIR "GE tidak menuruti HTML saya"):
1. Angka tetap dihitung kode: dataset battlefield (battlefield_data.build_dataset) untuk periode yang diminta.
2. HTML contoh user dipecah per halaman (<section>). <head>, CSS, dan script dipertahankan apa adanya.
3. Permintaan user (+ master prompt) dipetakan ke halaman oleh Claude (catatan per halaman + halaman baru).
4. Tiap halaman diisi ulang PARALEL oleh Claude: markup/class/style contoh dipertahankan, angka & narasi diganti
   dengan potongan DATA halaman itu. Grafik SVG contoh diganti penanda; grafik baru digambar KODE (svg_scatter)
   dengan gaya yang sama — model tidak menghitung koordinat.
5. Pemeriksa angka per halaman (angka harus ada di DATA). Gagal -> tulis ulang sekali -> masih gagal / waktu habis ->
   halaman cadangan (struktur halaman yang sama + tabel data dari kode). User tidak pernah melihat error.
6. Link/gambar dari internet di contoh dibuang (harga & foto tidak boleh dari web).
Jika terlalu banyak halaman gagal, fill() mengembalikan None -> pemanggil memakai template battlefield standar.
"""
from __future__ import annotations

import html as _html
import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any, Callable

logger = logging.getLogger(__name__)

MAX_WORKERS = 15            # V7 = 30 halaman -> ±2 gelombang
MASTER_CHARS = 12000
PAGE_CHARS = 30000
FALLBACK_LIMIT = 0.5          # > 50% halaman cadangan -> pakai template standar
FOOTER_OLD = ("Chat GPT Analytics", "ChatGPT Analytics")
SEG_COLOR = {"MCO": "#D9B36C", "PCO": "#B99BBF", "COMMERCIAL": "#93B5A1"}
KICKER_CLASSES = ("kicker", "eyebrow", "divider-kicker", "cover-eyebrow", "closing-eyebrow")
_SECTION = re.compile(r"<section\b[^>]*>.*?</section>", re.S | re.I)
_SVG = re.compile(r"<svg\b.*?</svg>", re.S | re.I)
_GRAFIK = re.compile(r"\[\[GRAFIK:([A-Za-z0-9_\-]+)\]\]")
_ASAL = re.compile(r"\[\[GRAFIK_ASAL_\d+\]\]")
_IMG = re.compile(r"<img\b[^>]*>", re.I)
_FOTO = re.compile(r"\[\[FOTO:([A-Za-z0-9_\-]+)\]\]")
_FOTO_ASAL = re.compile(r"\[\[FOTO_ASAL_\d+\]\]")


# ==========================================================================
# Memecah contoh HTML
# ==========================================================================
def split_template(template_html: str) -> dict[str, Any] | None:
    """{'head', 'styles', 'scripts', 'pages': [{'html','key','kicker','title','layout'}]} atau None bila bukan HTML
    berhalaman (<section>)."""
    m = re.search(r"<body\b[^>]*>", template_html or "", re.I)
    if not m:
        return None
    rest = template_html[m.end():]
    end = rest.lower().rfind("</body>")
    inner = rest[:end] if end >= 0 else rest
    scripts = "".join(re.findall(r"<script\b.*?</script>", inner, flags=re.S | re.I))
    pages = []
    for sm in _SECTION.finditer(inner):
        raw = sm.group(0)
        pages.append({"html": raw, **page_meta(raw)})
    if not pages:
        return None
    # style di luar <section> (mis. <style> penutup) ikut dipertahankan; style di dalam section tetap di halamannya
    outside = _SECTION.sub("", inner)
    styles = "".join(re.findall(r"<style\b.*?</style>", outside, flags=re.S | re.I))
    return {"head": template_html[:m.end()], "styles": styles, "scripts": scripts, "pages": pages}


def _strip_tags(s: str) -> str:
    return _html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or ""))).strip()


def page_meta(section_html: str) -> dict[str, str]:
    """Kode halaman (P03D, P07A, ...), kicker, judul, dan jenis tata letak."""
    kicker = ""
    for cls in KICKER_CLASSES:
        km = re.search(rf"<div[^>]*class=\"[^\"]*\b{cls}\b[^\"]*\"[^>]*>(.*?)</div>", section_html, re.S | re.I)
        if km:
            kicker = _strip_tags(km.group(1))
            break
    tm = re.search(r"<h1\b[^>]*>(.*?)</h1>", section_html, re.S | re.I)
    title = _strip_tags(tm.group(1)) if tm else ""
    code = re.search(r"\bP(\d{2})([A-E]?)\b", kicker)
    opening = section_html[:300].lower()
    layout = ("cover" if "cover" in opening else "divider" if "stakeholder-divider" in opening or "divider" in opening
              else "closing" if "closing" in opening else "content")
    return {"key": f"P{code.group(1)}{code.group(2)}" if code else "", "kicker": kicker, "title": title,
            "layout": layout}


def mask_page(section_html: str) -> tuple[str, int]:
    """Ganti SVG contoh dengan penanda [[GRAFIK_ASAL_n]] (hemat token, angka lama tidak terbawa)."""
    n = 0

    def sub(_m):
        nonlocal n
        n += 1
        return f"[[GRAFIK_ASAL_{n}]]"
    return _SVG.sub(sub, section_html), n


# Pengaman tata letak (31 Des, keluhan teks menabrak footer & ukuran font tabel tidak seragam): halaman contoh
# berukuran tetap (overflow:hidden, footer absolut). Isi baru bisa lebih panjang -> halaman boleh memanjang dan
# footer selalu di bawah isi; tabel memakai satu ukuran font yang terbaca.
LAYOUT_GUARD = """<style id="ge-layout-guard">
body section.page, body section.report-page { height: auto !important; min-height: 210mm;
  overflow: visible !important; padding-bottom: 16mm !important; }
body section .footer, body section .foot { position: absolute !important; bottom: 4mm !important; }
body section table td, body section table th { font-size: 7px !important; line-height: 1.2 !important; }
body section .callout, body section .small, body section [class*="note"], body section [class*="commentary"] {
  font-size: 7.4px !important; line-height: 1.3 !important; }
body section code { font-family: inherit; background: none; }
body section h2 { font-size: 11px !important; line-height: 1.25 !important; margin: 6px 0 3px !important; }
body section h3 { font-size: 8.5px !important; line-height: 1.25 !important; }
body section h2 span, body section h2 small, body section h3 span, body section h3 small {
  font-size: 7.4px !important; font-weight: 400 !important; margin-left: 6px; color: #5b6f7c; }
body section p, body section li { font-size: 7.4px; line-height: 1.3; }
</style>"""


def mask_images(section_html: str) -> tuple[str, int]:
    """Gambar contoh (foto produk dari internet) -> penanda [[FOTO_ASAL_n]]: slotnya diisi foto SKU dari sistem."""
    n = 0

    def sub(_m):
        nonlocal n
        n += 1
        return f"[[FOTO_ASAL_{n}]]"
    return _IMG.sub(sub, section_html), n


def photo_slots(photos: list[dict] | None) -> dict[str, dict]:
    """Foto produk sorotan -> {id penanda: {...}}. photos: [{brand, series, label, segmen, data(bytes|None), src}]."""
    out = {}
    for i, p in enumerate(photos or [], 1):
        out[f"produk{i}"] = p
    return out


def _photo_tag(p: dict) -> str:
    from .ptpl_design import _img_uri

    uri = _img_uri(p.get("data"))
    if not uri:
        return ""
    alt = _html.escape(f"{p.get('brand', '')} {p.get('series', '')}".strip(), quote=True)
    return f'<img src="{uri}" alt="{alt}" style="object-fit:contain">'


def insert_photos(section_html: str, slots: dict[str, dict]) -> str:
    """[[FOTO:id]] -> foto SKU (data URI); slot contoh tersisa diisi foto yang belum dipakai, sisanya dikosongkan.
    Produk tanpa foto -> slot dihapus (tidak ada kotak kosong / gambar rusak)."""
    used = set()

    def sub(m):
        cid = m.group(1)
        if cid in slots:
            used.add(cid)
            return _photo_tag(slots[cid])
        return ""
    out = _FOTO.sub(sub, section_html)
    left = [p for cid, p in slots.items() if cid not in used]

    def asal(_m):
        return _photo_tag(left.pop(0)) if left else ""
    return _FOTO_ASAL.sub(asal, out)


def strip_web(section_html: str) -> str:
    """Buang gambar & link internet (harga/foto tidak boleh dari web); teks link dipertahankan bila aman."""
    s = re.sub(r"<img\b[^>]*\bsrc=\"https?://[^\"]*\"[^>]*>", "", section_html, flags=re.I)
    return re.sub(r"<a\b[^>]*\bhref=\"https?://[^\"]*\"[^>]*>(.*?)</a>", r"\1", s, flags=re.S | re.I)


# ==========================================================================
# Potongan data per halaman (semua angka dari dataset battlefield)
# ==========================================================================
def _seg_of(key: str) -> str | None:
    return {"P07": "MCO", "P08": "PCO", "P09": "COMMERCIAL"}.get(key[:3])


def page_data(ds: dict[str, Any], key: str, layout: str = "content") -> dict[str, Any]:
    """Data yang relevan untuk satu halaman (dipilih dari kode halaman). Selalu memuat periode."""
    from .battlefield_data import compact

    base = {"periode_utama": ds["period"]["a"], "periode_pembanding": ds["period"]["b"]}
    if layout in ("cover", "divider", "closing") or key in ("", "P01", "P02"):
        return {**base, "nasional": ds.get("national"), "jumlah_status": ds.get("status_counts")}
    pairs, prios = ds.get("pairs", []), ds.get("priorities", [])
    seg = _seg_of(key)
    if key == "P03A":
        return {**base, "kategori": ds.get("categories", []), "white_space": ds.get("white_space", []),
                "pemimpin_kategori": ds.get("cat_leaders", [])}
    if key == "P03B":
        return {**base, "produk_head_to_head": pairs, "jumlah_status": ds.get("status_counts"),
                "status_per_segmen": ds.get("status_by_segment")}
    if key == "P03C":
        return {**base, "pergeseran_produk": [{k: p.get(k) for k in (
            "kimap", "segmen", "viscosity", "ptpl", "h2h", "out_ptpl", "price_adv", "price_adv_b", "price_adv_delta",
            "av_gap", "av_gap_b", "av_gap_delta", "status")} for p in pairs],
            "white_space": ds.get("white_space", []), "ancaman_kompetitor": ds.get("threats", [])}
    if key in ("P03D", "P03E"):
        return {**base, "prioritas_kategori": prios, "so_mix": ds.get("so_mix")}
    if key == "P04":
        return {**base, "kategori": ds.get("categories", []), "prioritas_kategori": prios}
    if key == "P05":
        return {**base, "pemimpin_kategori": ds.get("cat_leaders", [])}
    if key.startswith("P06"):
        return {**base, "white_space": ds.get("white_space", []),
                "pemimpin_kategori": [c for c in ds.get("cat_leaders", []) if c.get("white_space")]}
    if seg and key.endswith("A"):
        return {**base, "segmen": seg, "second_tier": (ds.get("second_tier") or {}).get(seg, [])}
    if seg and key.endswith("B"):
        return {**base, "segmen": seg, "prioritas_kategori": [r for r in prios if r["segmen"] == seg],
                "white_space": [c for c in ds.get("white_space", []) if c["segmen"] == seg]}
    if seg:
        return {**base, "segmen": seg, "produk_head_to_head": [p for p in pairs if p["segmen"] == seg],
                "white_space": [c for c in ds.get("white_space", []) if c["segmen"] == seg]}
    if key == "P10":
        return {**base, "ancaman_kompetitor": ds.get("threats", []), "conversion_window": ds.get("conversion", [])}
    if key == "P11":
        return {**base, "regional": ds.get("regions", [])}
    if key == "P12":
        return {**base, "prioritas_regional": ds.get("regional_priorities", [])}
    if key == "P13":
        return {**base, "jumlah_status": ds.get("status_counts"),
                "produk_per_status": {s: [p["ptpl"] for p in pairs if p["status"] == s][:3]
                                      for s in (ds.get("status_counts") or {})},
                "ancaman_kompetitor": ds.get("threats", [])[:6], "conversion_window": ds.get("conversion", [])[:6]}
    if key == "P14":
        return {**base, "validasi": [{k: p.get(k) for k in ("kimap", "ptpl", "out_ptpl", "av_ptpl", "n_price_ptpl",
                                                             "n_price_comp", "price_basis", "price_ok")} for p in pairs],
                "catatan_data": ds.get("notes"), "so_mix": ds.get("so_mix")}
    return {**base, **compact(ds)}


# ==========================================================================
# Grafik (digambar kode, gaya V7)
# ==========================================================================
def _f(v: float) -> str:
    return f"{v:.1f}"


def svg_scatter(points: list[dict], x_label: str, y_label: str, x_ref: float | None = None,
                y_ref: float | None = None, quads: tuple[str, str, str, str] | None = None,
                grid9: bool = False, w: int = 730, h: int = 330) -> str:
    """Scatter/bubble SVG. points: {x, y, label, sub?, color?, size?}. quads = (kiri-atas, kanan-atas, kiri-bawah,
    kanan-bawah). grid9 = latar 3×3 (matriks portofolio)."""
    pts = [p for p in points if p.get("x") is not None and p.get("y") is not None]
    L, T, R, B = 60, 24, w - 20, h - 50
    if not pts:
        return (f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto">'
                f'<rect x="{L}" y="{T}" width="{R - L}" height="{B - T}" fill="#fbfcfd" stroke="#dbe4ea"/>'
                f'<text x="{(L + R) / 2}" y="{(T + B) / 2}" text-anchor="middle" font-size="12" fill="#718392">'
                'Data tidak tersedia untuk grafik ini</text></svg>')
    xs = [float(p["x"]) for p in pts] + ([x_ref] if x_ref is not None else [])
    ys = [float(p["y"]) for p in pts] + ([y_ref] if y_ref is not None else [])
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    px, py = (x1 - x0) * 0.08 or 1, (y1 - y0) * 0.1 or 1
    x0, x1, y0, y1 = x0 - px, x1 + px, y0 - py, y1 + py

    def sx(v):
        return L + (float(v) - x0) / (x1 - x0) * (R - L)

    def sy(v):
        return B - (float(v) - y0) / (y1 - y0) * (B - T)
    sizes = [float(p.get("size") or 0) for p in pts]
    smax = max(sizes) or 1
    out = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto">',
           f'<rect x="{L}" y="{T}" width="{R - L}" height="{B - T}" rx="5" fill="#fbfcfd" stroke="#dbe4ea"/>']
    if grid9:
        fills = ["#dfeee7", "#f4dddd", "#f7edcf", "#f7edcf", "#dfeee7", "#f4dddd", "#f4dddd", "#f7edcf", "#dfeee7"]
        cw, ch = (R - L) / 3, (B - T) / 3
        for i in range(3):
            for j in range(3):
                out.append(f'<rect x="{_f(L + j * cw)}" y="{_f(T + i * ch)}" width="{_f(cw)}" height="{_f(ch)}" '
                           f'fill="{fills[i * 3 + j]}" stroke="#fff" stroke-width="2"/>')
    if x_ref is not None:
        out.append(f'<line x1="{_f(sx(x_ref))}" x2="{_f(sx(x_ref))}" y1="{T}" y2="{B}" stroke="#9fb1bd" '
                   'stroke-dasharray="4 3"/>')
    if y_ref is not None:
        out.append(f'<line x1="{L}" x2="{R}" y1="{_f(sy(y_ref))}" y2="{_f(sy(y_ref))}" stroke="#9fb1bd" '
                   'stroke-dasharray="4 3"/>')
    if quads:
        for (tx, ty, anchor), text in zip(((L + 6, T + 13, "start"), (R - 6, T + 13, "end"),
                                           (L + 6, B - 6, "start"), (R - 6, B - 6, "end")), quads):
            if text:
                out.append(f'<text x="{tx}" y="{ty}" text-anchor="{anchor}" font-size="10" font-weight="700" '
                           f'fill="#718392">{_html.escape(text)}</text>')
    for p in sorted(pts, key=lambda q: -float(q.get("size") or 0)):
        r = 6 + 10 * (float(p.get("size") or 0) / smax) ** 0.5
        cx, cy = sx(p["x"]), sy(p["y"])
        col = p.get("color") or "#6d93ae"
        out.append(f'<circle cx="{_f(cx)}" cy="{_f(cy)}" r="{_f(r)}" fill="{col}" fill-opacity=".86" '
                   'stroke="#536979" stroke-width="1"/>')
        anchor = "end" if cx > (L + R) / 2 else "start"
        lx = cx - r - 3 if anchor == "end" else cx + r + 3
        out.append(f'<text x="{_f(lx)}" y="{_f(cy - 1)}" text-anchor="{anchor}" font-size="9.5" font-weight="700" '
                   f'fill="#344e60">{_html.escape(str(p.get("label", "")))}</text>')
        if p.get("sub"):
            out.append(f'<text x="{_f(lx)}" y="{_f(cy + 9)}" text-anchor="{anchor}" font-size="8" fill="#718392">'
                       f'{_html.escape(str(p["sub"]))}</text>')
    out.append(f'<text x="{(L + R) / 2}" y="{h - 12}" text-anchor="middle" font-size="11" font-weight="700" '
               f'fill="#526b7b">{_html.escape(x_label)}</text>')
    out.append(f'<text x="14" y="{(T + B) / 2}" text-anchor="middle" font-size="11" font-weight="700" fill="#526b7b" '
               f'transform="rotate(-90 14 {(T + B) / 2})">{_html.escape(y_label)}</text>')
    out.append("</svg>")
    return "".join(out)


def _num_id(v: Any) -> str:
    from .planogram_report import num

    return num(v) if v is not None else "n/a"


def page_charts(ds: dict[str, Any], key: str) -> dict[str, dict[str, str]]:
    """{id: {'desc', 'svg'}} grafik yang tersedia untuk halaman ini (semua koordinat dari data)."""
    pairs, prios = ds.get("pairs", []), ds.get("priorities", [])
    seg = _seg_of(key)
    charts: dict[str, dict[str, str]] = {}

    def portfolio(rows, cid, desc):
        pts = [{"x": r.get("position"), "y": r.get("attractiveness"), "label": r["label"],
                "sub": f"{r.get('band') or '—'} · prioritas {_num_id(r.get('priority'))}",
                "color": SEG_COLOR.get(r["segmen"]), "size": r.get("so_mix") or r.get("ptpl_carry")} for r in rows]
        charts[cid] = {"desc": desc, "svg": svg_scatter(pts, "Posisi kompetitif → lebih kuat",
                                                        "Daya tarik portofolio → lebih tinggi", grid9=True)}
    if key == "P03C":
        pts = [{"x": p["price_adv_delta"], "y": p["av_gap_delta"], "label": p["ptpl"],
                "sub": f"{_num_id(p['out_ptpl'])} outlet", "color": SEG_COLOR.get(p["segmen"]), "size": p["out_ptpl"]}
               for p in pairs if p.get("price_adv_delta") is not None and p.get("av_gap_delta") is not None]
        charts["pergeseran_existing"] = {
            "desc": "Bubble produk existing: X = Δ keunggulan harga (pp), Y = Δ gap AV, ukuran = outlet PTPL",
            "svg": svg_scatter(pts, f"Δ keunggulan harga customer {ds['period']['b']}→{ds['period']['a']} (pp)",
                               "Δ gap AV", 0, 0, ("Harga melemah · AV membaik", "Harga + AV membaik",
                                                  "Harga + AV melemah", "Harga membaik · AV melemah"))}
        ws = ds.get("white_space", [])
        pts = [{"x": c["exposure"], "y": c["av"], "label": c["label"],
                "sub": f"{_num_id(c['exposure'])} outlet", "color": SEG_COLOR.get(c["segmen"]), "size": c["exposure"]}
               for c in ws]
        charts["white_space"] = {"desc": "Bubble white space: X = exposure kompetitor, Y = AV kompetitor",
                                 "svg": svg_scatter(pts, f"Exposure kompetitor {ds['period']['a']}",
                                                    f"AV kompetitor {ds['period']['a']}")}
    elif key == "P03E":
        portfolio(prios, "matriks_portofolio", "Matriks portofolio semua segmen (X posisi kompetitif, Y daya tarik)")
    elif seg and key.endswith("B"):
        portfolio([r for r in prios if r["segmen"] == seg], f"matriks_{seg.lower()}",
                  f"Matriks portofolio {seg} (X posisi kompetitif, Y daya tarik)")
    elif key == "P12":
        for g in ds.get("regional_priorities", []):
            pts = [{"x": round(i["ptpl_carry"] / max(i["leader_carry"], 1) * 100, 1), "y": i["av_gap"],
                    "label": str(i["rank"]), "color": SEG_COLOR.get(i["segmen"]), "size": i["ptpl_carry"]}
                   for i in g["items"]]
            charts[f"matriks_{g['sr'].lower()}"] = {
                "desc": f"Matriks {g['sr']}: X = rasio carry PTPL/leader (%), Y = gap AV; label = prioritas 1–3",
                "svg": svg_scatter(pts, "Rasio carry PTPL ÷ leader (%)", "Gap AV", ds.get("ratio_line"), 0,
                                   w=300, h=170)}
    return charts


# ==========================================================================
# Prompt & pengisian halaman
# ==========================================================================
def _clip(text: str, n: int) -> str:
    return text if len(text) <= n else text[:n] + "\n…(dipotong)"


def page_prompt(example: str, data: dict, charts: dict[str, dict], meta: dict, period: dict, master: str,
                request: str, page_note: str, bad: list[str] | None = None,
                photos: dict[str, dict] | None = None) -> str:
    chart_list = "\n".join(f"- [[GRAFIK:{cid}]] — {c['desc']}" for cid, c in charts.items()) or "- (tidak ada)"
    photo_rule = ""
    if photos:
        plist = "\n".join(f"- [[FOTO:{pid}]] — {p.get('brand', '')} {p.get('series', '')} ({p.get('label', '')}, "
                          f"{p.get('segmen', '')}); foto {'tersedia' if p.get('data') else 'BELUM tersedia'}"
                          for pid, p in photos.items())
        photo_rule = f"""
FOTO PRODUK: di posisi [[FOTO_ASAL_n]] (foto produk di contoh) tulis penanda [[FOTO:id]] produk yang dibahas kartu
itu. Kartu produk diisi PRODUK SOROTAN berikut (urutan sama), BUKAN produk contoh lama. Foto "BELUM tersedia" -> tetap
tulis penandanya (sistem mengosongkan) tanpa menyebut sumber foto. Jangan menulis <img> sendiri.
{plist}
"""
    fix = ""
    if bad:
        fix = ("\nPERBAIKAN WAJIB: angka berikut di jawaban sebelumnya TIDAK ADA di DATA (kemungkinan disalin dari "
               f"contoh lama atau dihitung sendiri): {', '.join(bad[:15])}. Tulis ulang tanpa angka tersebut.\n")
    return f"""Anda analis Marketing Intelligence PTPL. Tugas: MENGISI ULANG SATU HALAMAN laporan HTML "Competitive
Battlefield" untuk periode {period['a']} (pembanding/baseline: {period['b'] or '-'}), memakai CONTOH HALAMAN sebagai
cetakan desain.

ATURAN
1. Pertahankan struktur, tag, class, atribut style, dan urutan elemen CONTOH HALAMAN. Tulis HANYA satu
   <section ...>...</section> (tag pembuka section sama dengan contoh). Jangan menulis <style>, <script>, <html>.
2. SEMUA angka, nama produk/brand, dan narasi contoh adalah data periode lama — WAJIB diganti dengan DATA halaman
   ini. DILARANG memakai angka dari contoh. Angka hanya dari DATA, apa adanya (tanpa pembulatan), format Indonesia
   (7.760; 1,54; 23,9%; Rp 77.120). Jangan menjumlah/menghitung angka baru. Ganti juga label periode lama
   (mis. "Q3 2026") dengan periode di atas.
3. Jumlah baris tabel/kartu mengikuti DATA (boleh lebih atau kurang dari contoh; maksimal ±25 baris per tabel,
   urut sesuai kepentingan). Bagian yang datanya tidak ada: tetap tampil, isi "—" + catatan singkat alasannya.
4. Grafik: di posisi [[GRAFIK_ASAL_n]] tulis penanda [[GRAFIK:id]] dari daftar GRAFIK TERSEDIA yang paling cocok.
   Jangan menggambar SVG sendiri. Bila tidak ada yang cocok, ganti dengan <p class="small">Grafik tidak tersedia:
   alasan singkat</p>. Bar mini berbasis HTML (style width:%) boleh diisi dari DATA.
5. Jangan menambah gambar atau link internet; hapus link/harga marketplace dari contoh kecuali ada di DATA.
6. Narasi: interpretasi strategis + implikasi aksi (Bahasa Indonesia). Pisahkan fakta, interpretasi, hipotesis bila
   relevan. Carry outlet = exposure, BUKAN market share; cross-tab = asosiasi, bukan sebab-akibat.
7. Ikuti MASTER PROMPT dan PERMINTAAN USER bila berlaku untuk halaman ini (CATATAN HALAMAN di bawah). Jika permintaan
   tidak menyangkut halaman ini, cukup perbarui datanya.
8. Footer: ganti label "Chat GPT Analytics" (bila ada) dengan "GE MIR-PTPL Analysis".
9. Halaman berukuran tetap (A4 landscape): panjang teks narasi/catatan TIDAK BOLEH melebihi contoh (usahakan sama
   atau lebih ringkas). Jangan menambah paragraf/catatan baru kecuali diminta user.
10. Teks yang terlihat user dalam bahasa bisnis: DILARANG menulis nama field/kolom teknis (mis. idx_dyn, score_cagr,
   price_ok, n_price_ptpl, weak_sr, comp_threat), kata "JSON"/"dataset"/"DATA", atau teks dalam backtick/<code>.
   Pakai istilah bisnis (Indeks Dinamika, sampel harga, region lemah, ancaman kompetitor, "data belum tersedia").
11. Tipografi: pakai HANYA tag & class yang ada di contoh (jangan membuat class/heading baru). Judul subbagian dan
   keterangannya dipisah: keterangan di <span> dalam judul atau di <p class="small"> di bawahnya, bukan disambung
   dalam satu teks judul. Jangan menulis font-size di atribut style.
{fix}
HALAMAN: {meta.get('kicker') or meta.get('title') or '(tanpa kicker)'}
CATATAN HALAMAN DARI PERMINTAAN USER: {page_note or '-'}

GRAFIK TERSEDIA:
{chart_list}
{photo_rule}
PERMINTAAN USER:
{_clip(request or '-', 4000)}

MASTER PROMPT USER (aturan analisis):
{_clip(master or '-', MASTER_CHARS)}

DATA HALAMAN (JSON, dihitung kode):
{json.dumps(data, ensure_ascii=False, default=str)}

CONTOH HALAMAN (cetakan desain; angkanya JANGAN dipakai):
```html
{_clip(example, PAGE_CHARS)}
```

Jawab HANYA dengan satu blok ```html berisi <section>...</section>."""


def parse_section(text: str) -> str:
    m = re.search(r"```html\s*(.*?)```", text or "", re.S | re.I)
    body = m.group(1) if m else (text or "")
    s = body.find("<section")
    e = body.rfind("</section>")
    if s < 0 or e < s:
        return ""
    out = body[s:e + len("</section>")]
    return re.sub(r"<(script|style)\b.*?</\1>", "", out, flags=re.S | re.I)


def page_pool(data: dict, extra: str = "") -> list[float]:
    from .custom_report import number_pool

    return number_pool(json.dumps(data, ensure_ascii=False, default=str) + "\n" + extra)


def check_page(section_html: str, pool: list[float]) -> list[str]:
    from .custom_report import check_numbers

    text = _FOTO.sub(" ", _GRAFIK.sub(" ", section_html))
    text = re.sub(r"style=\"[^\"]*\"", "", text)            # lebar bar (%) bukan angka laporan
    return check_numbers(text, pool)


def insert_charts(section_html: str, charts: dict[str, dict]) -> str:
    used = set()

    def sub(m):
        cid = m.group(1)
        if cid in charts:
            used.add(cid)
            return charts[cid]["svg"]
        return ""
    out = _GRAFIK.sub(sub, section_html)
    left = [c for cid, c in charts.items() if cid not in used]

    def asal(_m):
        return left.pop(0)["svg"] if left else ""
    return _ASAL.sub(asal, out)


def fallback_page(page: dict, data: dict, charts: dict[str, dict], period: dict) -> str:
    """Halaman cadangan: tag section & kicker/judul contoh + grafik kode + tabel data (tanpa angka contoh)."""
    from .planogram_report import num

    om = re.match(r"<section\b[^>]*>", page["html"], re.I)
    opening = om.group(0) if om else '<section class="page">'
    parts = [opening]
    if page.get("kicker"):
        parts.append(f'<div class="kicker">{_html.escape(page["kicker"])}</div>')
    if page.get("title"):
        parts.append(f"<h1>{_html.escape(page['title'])}</h1>")
    if page.get("layout") != "content":
        parts.append(f'<p>{_html.escape(period["a"])}' + (f' vs {_html.escape(period["b"])}' if period.get("b") else "")
                     + "</p>")
    for c in charts.values():
        parts.append(c["svg"])
    rows = next((v for v in data.values() if isinstance(v, list) and v and isinstance(v[0], dict)), None)
    if rows:
        cols = [k for k, v in rows[0].items() if not isinstance(v, (dict, list))][:10]

        def cell(v):
            if isinstance(v, bool):
                return "ya" if v else "tidak"
            if isinstance(v, (int, float)):
                return num(v) if float(v).is_integer() else str(v).replace(".", ",")
            return _html.escape("—" if v in (None, "") else str(v))
        parts.append("<table><thead><tr>" + "".join(f"<th>{_html.escape(c)}</th>" for c in cols) + "</tr></thead><tbody>"
                     + "".join("<tr>" + "".join(f"<td>{cell(r.get(c))}</td>" for c in cols) + "</tr>" for r in rows[:25])
                     + "</tbody></table>")
    if page.get("layout") == "content":
        parts.append('<p class="small">Halaman ini disajikan dalam format ringkas dari data yang dihitung sistem.</p>')
    parts.append('<div class="footer">Marketing Intelligence &amp; Research — PTPL · GE MIR-PTPL Analysis</div>')
    parts.append("</section>")
    return "".join(parts)


def plan_modifications(request: str, master: str, pages: list[dict]) -> dict[str, Any]:
    """Petakan permintaan user ke halaman: {'catatan': {kode/kicker: catatan}, 'halaman_baru': [...]}. Tidak melempar."""
    if not (request or "").strip():
        return {"catatan": {}, "halaman_baru": []}
    from .report_engine import _generate_json

    listing = "\n".join(f"- {p.get('key') or '-'} | {p.get('kicker') or p.get('title')}" for p in pages)
    schema = {"type": "object", "properties": {
        "catatan": {"type": "array", "items": {"type": "object", "properties": {
            "halaman": {"type": "string"}, "catatan": {"type": "string"}}, "required": ["halaman", "catatan"]}},
        "halaman_baru": {"type": "array", "items": {"type": "object", "properties": {
            "setelah": {"type": "string"}, "kicker": {"type": "string"}, "judul": {"type": "string"},
            "isi": {"type": "string"}}, "required": ["setelah", "judul", "isi"]}}},
        "required": ["catatan", "halaman_baru"]}
    prompt = f"""Petakan PERMINTAAN USER untuk laporan battlefield ke halaman yang ada.
- catatan: untuk setiap halaman yang terdampak, tulis instruksi perubahan konkret (kolom/elemen/chart/teks yang
  ditambah, diubah, atau dihapus). "halaman" = kode halaman persis dari daftar (mis. P03D) atau kicker bila tanpa kode.
- halaman_baru: hanya bila user meminta halaman/bagian baru yang tidak cocok ditempel ke halaman yang ada;
  "setelah" = kode halaman tempat halaman baru disisipkan.
- Abaikan permintaan periode/format (sudah ditangani). Jangan mengarang permintaan.

DAFTAR HALAMAN:
{listing}

PERMINTAAN USER:
{_clip(request, 6000)}

MASTER PROMPT (konteks):
{_clip(master or '-', 4000)}"""
    try:
        got = _generate_json(prompt, schema)
    except Exception:  # noqa: BLE001
        logger.exception("battlefield cetakan: pemetaan permintaan gagal; permintaan dikirim ke semua halaman")
        return {"catatan": {}, "halaman_baru": [], "semua": request}
    notes = {}
    for c in got.get("catatan") or []:
        k = str(c.get("halaman", "")).strip()
        if k:
            notes[k] = (notes.get(k, "") + " " + str(c.get("catatan", ""))).strip()
    return {"catatan": notes, "halaman_baru": list(got.get("halaman_baru") or [])[:4]}


def _note_for(plan: dict, page: dict) -> str:
    notes = plan.get("catatan") or {}
    for k in (page.get("key"), page.get("kicker"), page.get("title")):
        if k and k in notes:
            return notes[k]
    return plan.get("semua", "")


def fill(template_html: str, ds: dict[str, Any], request: str = "", master: str = "", title: str = "",
         budget_s: float = 300.0, gen: Callable[[str], str] | None = None,
         photos: list[dict] | None = None) -> dict[str, Any] | None:
    """Isi contoh HTML dengan dataset. {'html', 'body', 'pages', 'fallback_pages', 'new_pages'} atau None (pakai
    template standar). gen: fungsi teks model (default report_engine.generate_text; diganti di uji)."""
    from .report_engine import generate_text

    gen = gen or generate_text
    parts = split_template(template_html)
    if not parts:
        return None
    period = ds["period"]
    t0 = time.monotonic()
    plan = plan_modifications(request, master, parts["pages"])
    jobs: list[dict] = []
    slots = photo_slots(photos)
    photo_pages = 0
    for i, pg in enumerate(parts["pages"]):
        with_img, n_img = mask_images(pg["html"])
        masked, _ = mask_page(strip_web(with_img))
        data = page_data(ds, pg["key"], pg["layout"])
        pslots = {}
        if n_img and slots and pg["layout"] == "content":     # halaman berfoto produk (V7: kartu P06B)
            pslots = slots
            photo_pages += 1
            data = {**data, "produk_sorotan": [{k: p.get(k) for k in (
                "brand", "series", "label", "segmen", "viscosity", "comp_exposure", "white_space", "price")}
                for p in slots.values()]}
        elif n_img:
            masked = _FOTO_ASAL.sub("", masked)
        jobs.append({"i": float(i), "page": pg, "example": masked, "data": data, "charts": page_charts(ds, pg["key"]),
                     "note": _note_for(plan, pg), "photos": pslots})
    for j, np_ in enumerate(plan.get("halaman_baru") or []):
        after = str(np_.get("setelah", ""))
        idx = next((k for k, x in enumerate(jobs) if x["page"]["key"] == after), len(parts["pages"]) - 1)
        sib = jobs[int(idx)] if jobs else None
        if not sib:
            continue
        pg = {"html": sib["page"]["html"], "key": "", "kicker": np_.get("kicker") or "ANALISIS TAMBAHAN",
              "title": np_.get("judul", ""), "layout": "content"}
        jobs.append({"i": idx + 0.5 + j * 0.01, "page": pg, "example": sib["example"],
                     "data": {**page_data(ds, "*"), "permintaan": np_.get("isi", "")},
                     "charts": {}, "photos": {}, "note": f"HALAMAN BARU — kicker '{pg['kicker']}', judul '{pg['title']}': "
                                           f"{np_.get('isi', '')}. Pakai gaya contoh, isi baru sesuai permintaan."})

    # ambang/aturan di master prompt & permintaan user (mis. "≥70%") boleh disebut; konstanta metodologi dataset juga
    extra_pool = "\n".join([master or "", request or "", json.dumps(
        {"ratio_line": ds.get("ratio_line"), "min_price_n": ds.get("min_price_n")}, default=str)])

    def run(job: dict) -> tuple[str, bool]:
        pool = page_pool(job["data"], extra_pool)
        bad = None
        for _attempt in (1, 2):
            if time.monotonic() - t0 > budget_s:
                break
            try:
                text = gen(page_prompt(job["example"], job["data"], job["charts"], job["page"], period, master,
                                       request, job["note"], bad, job["photos"]))
            except Exception:  # noqa: BLE001
                logger.exception("battlefield cetakan: halaman %s gagal ditulis", job["page"].get("key"))
                break
            sec = parse_section(text)
            if not sec:
                bad = ["(jawaban tidak berisi <section>)"]
                continue
            bad = check_page(sec, pool)
            if not bad:
                return insert_photos(strip_web(insert_charts(sec, job["charts"])), job["photos"]), False
            logger.warning("battlefield cetakan: %s angka tidak terverifikasi %s", job["page"].get("key"), bad[:8])
        return fallback_page(job["page"], job["data"], job["charts"], period), True

    results: dict[float, tuple[str, bool]] = {}
    pool = ThreadPoolExecutor(max_workers=min(MAX_WORKERS, max(len(jobs), 1)), thread_name_prefix="bf-cetakan")
    futs = {pool.submit(run, j): j for j in jobs}
    done, _pending = wait(list(futs), timeout=max(30.0, budget_s - (time.monotonic() - t0) + 30))
    pool.shutdown(wait=False, cancel_futures=True)
    for f, j in futs.items():
        if f in done and not f.exception():
            results[j["i"]] = f.result()
        else:
            results[j["i"]] = (fallback_page(j["page"], j["data"], j["charts"], period), True)
    n_fb = sum(1 for _, fb in results.values() if fb)
    content = [j for j in jobs if j["page"]["layout"] == "content"]
    fb_content = sum(1 for j in content if results[j["i"]][1])
    if content and fb_content / len(content) > FALLBACK_LIMIT:
        logger.warning("battlefield cetakan: %d/%d halaman isi cadangan; pakai template standar", fb_content, len(content))
        return None
    body = "\n".join(results[k][0] for k in sorted(results))
    for old in FOOTER_OLD:
        body = body.replace(old, "GE MIR-PTPL Analysis")
    head = parts["head"]
    if title:
        head = re.sub(r"<title>.*?</title>", f"<title>{_html.escape(title)}</title>", head, count=1, flags=re.S | re.I)
    doc = (head + "\n" + parts["styles"] + "\n" + LAYOUT_GUARD + "\n" + body + "\n" + parts["scripts"]
           + "\n</body>\n</html>\n")
    return {"html": doc, "body": body, "pages": len(results), "fallback_pages": n_fb,
            "new_pages": len(plan.get("halaman_baru") or []), "photo_pages": photo_pages,
            "photos_shown": body.count('<img src="data:image/')}
