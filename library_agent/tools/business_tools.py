"""Skill analisis bisnis (25 skill: marketing, intelligence, sales, strategi, pricing, konsumen, kompetitor, laporan)
+ kalkulator bisnis (angka dihitung kode) + riset web bersumber.

Skill = panduan kerja (`skills/bisnis/<nama>.md` + `_aturan.md`), dimuat sebelum menganalisis. Perhitungan lewat
`kalkulator_bisnis` agar angka tidak dihitung model; hasil tool ikut menjadi dasar pemeriksa angka.
"""
from __future__ import annotations

import functools
import logging
import os
import re
from typing import Any

from google.adk.tools import ToolContext

logger = logging.getLogger(__name__)
SKILLS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "skills", "bisnis")
SORRY = "Bagian ini belum bisa diproses saat ini. Coba lagi sebentar lagi."


def _safe(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception:  # noqa: BLE001
            logger.exception("%s gagal", func.__name__)
            return {"status": "error", "message": SORRY + " Sampaikan dengan sopan tanpa istilah teknis."}
    return wrapper


@functools.lru_cache(maxsize=1)
def _skills() -> dict[str, dict[str, str]]:
    out = {}
    for fn in sorted(os.listdir(SKILLS_DIR)):
        if not fn.endswith(".md") or fn.startswith("_"):
            continue
        text = open(os.path.join(SKILLS_DIR, fn), encoding="utf-8").read()
        meta, body = {}, text
        m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
        if m:
            body = m.group(2).strip()
            for line in m.group(1).splitlines():
                k, _, v = line.partition(":")
                meta[k.strip()] = v.strip()
        name = meta.get("name") or fn[:-3]
        out[name] = {"bidang": meta.get("bidang", ""), "judul": meta.get("judul", name),
                     "pemicu": meta.get("pemicu", ""), "panduan": body}
    return out


@functools.lru_cache(maxsize=1)
def _rules() -> str:
    return open(os.path.join(SKILLS_DIR, "_aturan.md"), encoding="utf-8").read().strip()


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


ALIASES = {"stp": "stp-analysis", "segmentasi": "stp-analysis", "positioning": "stp-analysis",
           "campaign": "campaign-performance", "roas": "campaign-performance", "funnel": "campaign-performance",
           "4p": "marketing-mix", "7p": "marketing-mix", "budget": "budget-roi", "roi": "budget-roi",
           "tam": "market-sizing", "market size": "market-sizing", "tren": "trend-research", "trend": "trend-research",
           "pivot": "data-analysis", "excel": "data-analysis", "kuesioner": "research-design", "fgd": "research-design",
           "pipeline": "pipeline-analysis", "forecast": "sales-forecasting", "proyeksi": "sales-forecasting",
           "distributor": "channel-distributor", "sell in": "channel-distributor", "negosiasi": "negotiation-prep",
           "swot": "strategy-frameworks", "pestel": "strategy-frameworks", "porter": "strategy-frameworks",
           "ansoff": "strategy-frameworks", "bcg": "strategy-frameworks", "break even": "financial-modeling",
           "p l": "financial-modeling", "unit economics": "financial-modeling", "issue tree": "problem-solving",
           "root cause": "problem-solving", "akar masalah": "problem-solving", "gtm": "gtm-roadmap",
           "roadmap": "gtm-roadmap", "elastisitas": "price-elasticity", "elasticity": "price-elasticity",
           "van westendorp": "pricing-methods", "conjoint": "pricing-methods", "cost plus": "pricing-methods",
           "promo": "promo-analysis", "diskon": "promo-analysis", "persona": "customer-journey",
           "journey": "customer-journey", "rfm": "customer-analytics", "churn": "customer-analytics",
           "clv": "customer-analytics", "cohort": "customer-analytics", "sentimen": "voice-of-customer",
           "ulasan": "voice-of-customer", "komplain": "voice-of-customer", "benchmark": "competitor-benchmark",
           "battlecard": "competitor-response", "presentasi": "insight-reporting", "dashboard": "insight-reporting"}


def find(nama: str) -> str | None:
    """Nama skill dari kunci persis, alias, atau kata kunci pemicu."""
    sk = _skills()
    key = (nama or "").strip().lower().replace("_", "-").replace(" ", "-")
    if key in sk:
        return key
    n = _norm(nama)
    for alias, target in ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", n):
            return target
    best, score = None, 0
    words = set(n.split())
    for k, v in sk.items():
        s = len(words & set(_norm(v["pemicu"] + " " + v["judul"]).split()))
        if s > score:
            best, score = k, s
    return best if score >= 2 else None


@_safe
def daftar_skill_bisnis(tool_context: ToolContext) -> dict[str, Any]:
    """Daftar 25 skill analisis bisnis (marketing, intelligence, sales, strategi, pricing, konsumen, kompetitor,
    laporan) beserta bidangnya. Panggil bila ragu skill mana yang cocok."""
    out: dict[str, list] = {}
    for k, v in _skills().items():
        out.setdefault(v["bidang"], []).append({"nama": k, "judul": v["judul"]})
    return {"status": "ok", "skill": out}


@_safe
def muat_skill_bisnis(nama: str, tool_context: ToolContext) -> dict[str, Any]:
    """WAJIB dipanggil sebelum mengerjakan analisis bisnis (STP, performa campaign, 4P/7P, budget & ROI, market
    sizing, riset tren, analisa data, desain riset/kuesioner/FGD, pipeline, forecasting, channel & distributor,
    negosiasi, SWOT/Five Forces/PESTEL/Ansoff/BCG, model finansial/break-even, issue tree/root cause, GTM/roadmap,
    elastisitas harga, metode penetapan harga, promo/diskon, persona/journey, RFM/cohort/churn/CLV, sentimen
    ulasan, benchmark kompetitor, battlecard, insight & presentasi). Mengembalikan langkah kerja, sumber data di
    ADK, rumus kalkulator, dan aturan PTPL. Boleh memuat lebih dari satu skill.

    Args:
        nama: Nama skill (mis. "stp-analysis", "market-sizing", "price-elasticity") atau kata kunci ("SWOT",
            "kuesioner", "battlecard").
    """
    from .. import business_calc as bc

    key = find(nama)
    if not key:
        return {"status": "invalid", "message": f"Skill '{nama}' tidak ditemukan; pilih dari daftar.",
                "skill": sorted(_skills())}
    sk = _skills()[key]
    used = [f for f in bc.FORMULAS if re.search(rf"`{f}`|\b{f}\b", sk["panduan"])]
    rumus = [{"rumus": f, "keterangan": bc.FORMULAS[f][1], "parameter": bc.params_of(f)} for f in used]
    return {"status": "ok", "skill": key, "judul": sk["judul"], "bidang": sk["bidang"], "panduan": sk["panduan"],
            "aturan": _rules(), "rumus_kalkulator": rumus,
            "catatan": "Ikuti langkahnya. Angka dari alat data atau kalkulator_bisnis saja. Jangan sebut nama skill/alat ke user."}


@_safe
def kalkulator_bisnis(rumus: str, nilai: str, tool_context: ToolContext, variasi: str = "") -> dict[str, Any]:
    """Menghitung metrik bisnis secara pasti (WAJIB untuk setiap angka hasil perhitungan; jangan menghitung sendiri).

    Rumus: ctr, cvr, cpc, cpl, cac, roas, marketing_roi, funnel, ltv_cac, market_size, market_size_lubricant,
    tam_sam_som, cagr, growth, share, sample_size, win_rate, sales_velocity, pipeline_coverage, weighted_pipeline,
    sell_through, stock_cover, coverage, outlet_productivity, achievement, forecast_error, contribution_margin,
    break_even, profit, payback, npv, elasticity, price_change, cost_plus, margin_to_price, price_per_liter,
    price_index, promo_uplift, promo_profit, promo_breakeven_uplift, clv, churn, nps. Persentase ditulis dalam
    persen (25 = 25%). Kosongkan nilai untuk melihat parameter sebuah rumus.

    Args:
        rumus: Nama rumus, mis. "roas", "break_even", "price_change".
        nilai: Parameter "nama=angka" dipisah ";", mis. "revenue=150.000.000; ad_spend=30 juta".
        variasi: Opsional, tabel sensitivitas satu parameter: "price_change_pct=-10,-5,0,5,10" (desimal pakai
            pemisah ";" mis. "elasticity_value=-0,8;-1,2").
    """
    from .. import business_calc as bc

    try:
        key = rumus.strip().lower().replace(" ", "_").replace("-", "_")
        if not nilai.strip():
            if key in bc.FORMULAS:
                return {"status": "needs_input", "rumus": key, "keterangan": bc.FORMULAS[key][1],
                        "parameter": bc.params_of(key)}
            return {"status": "ok", "katalog": bc.catalog()}
        res = bc.hitung(rumus, bc.parse_values(nilai), variasi)
    except bc.CalcError as exc:
        return {"status": "invalid", "message": str(exc)}
    return {"status": "ok", **res,
            "catatan": "Tulis angka hasil persis (format Indonesia), sebut input & asumsinya."}


@_safe
def riset_web(topik: str, tool_context: ToolContext, fokus: str = "") -> dict[str, Any]:
    """Mencari dan merangkum informasi TERBARU dari web (Google Search) beserta daftar sumber: tren industri pelumas,
    regulasi, makro, aktivitas/produk kompetitor, data publik untuk asumsi market sizing. BUKAN untuk harga atau
    foto produk laporan. Setiap angka dari web wajib disebut sumber & tanggalnya.

    Args:
        topik: Topik riset, mis. "tren pasar pelumas motor Indonesia 2026".
        fokus: Opsional, sudut pandang/pertanyaan spesifik, mis. "dampak motor listrik ke permintaan oli".
    """
    from .. import web_research
    from ..config import live

    if not live("web_research_enabled"):
        return {"status": "unavailable",
                "message": ("Riset web sedang tidak diaktifkan. Sampaikan ke user dengan sopan dan minta mereka "
                            "mengunggah artikel/dokumen sumbernya bila ingin dianalisis.")}
    if not topik.strip():
        return {"status": "needs_input", "message": "Tanyakan topik riset yang diinginkan user."}
    try:
        res = web_research.search(topik, fokus)
    except Exception:  # noqa: BLE001
        logger.exception("riset_web gagal: %s", topik[:120])
        return {"status": "error", "message": ("Pencarian web belum berhasil saat ini. Sampaikan dengan sopan, tawarkan "
                                               "mencoba lagi atau memakai dokumen dari user. Jangan sebut istilah teknis.")}
    if not res["ringkasan"]:
        return {"status": "empty", "message": "Tidak ditemukan informasi yang cukup; sarankan topik yang lebih spesifik."}
    return {"status": "ok", "topik": topik, **res,
            "catatan": "Sebut sumber (judul + link) untuk setiap angka/temuan; pisahkan fakta dan opini."}


BUSINESS_TOOLS = [daftar_skill_bisnis, muat_skill_bisnis, kalkulator_bisnis]
WEB_TOOLS = [riset_web]
