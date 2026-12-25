"""Riset tren & industri dari web (Gemini + Google Search grounding), selalu dengan daftar sumber.

Dipakai skill trend-research, competitor-benchmark, market-sizing (asumsi publik). Batasan PTPL: harga & foto produk
untuk laporan TIDAK diambil dari web; hasil web adalah informasi publik bertanggal, bukan data internal, dan angka
web wajib disebut sumbernya. Saklar tanpa deploy: settings.json `web_research_enabled` (default aktif).
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)
MAX_SOURCES = 12

PROMPT = """Anda peneliti pasar untuk tim Marketing Intelligence PT Pertamina Lubricants (pelumas, Indonesia).
Cari informasi TERBARU dan kredibel di web tentang: {topik}
{fokus}
Tulis ringkasan Bahasa Indonesia:
1. Temuan utama (poin-poin, masing-masing dengan tanggal/periode dan nama sumber).
2. Angka penting persis seperti di sumber (sebut sumber & tahun tiap angka). Jangan menghitung atau mengarang angka.
3. Pisahkan FAKTA (dari sumber) dan OPINI/PROYEKSI (pendapat analis/pemberitaan).
4. Celah informasi: apa yang tidak ditemukan.
Utamakan sumber resmi (asosiasi industri, BPS, Gaikindo/AISI, kementerian, laporan perusahaan, media bisnis kredibel).
Jangan menampilkan data pribadi."""


def search(topik: str, fokus: str = "") -> dict[str, Any]:
    """{'ringkasan', 'sumber': [{'judul','url'}], 'kueri'}; melempar bila layanan gagal (pemanggil menangani)."""
    from google.genai import types

    from .clients import genai_client
    from .config import settings

    model = settings.model_fast
    config = types.GenerateContentConfig(temperature=0.2, max_output_tokens=4096,
                                         tools=[types.Tool(google_search=types.GoogleSearch())])
    prompt = PROMPT.format(topik=topik.strip(), fokus=f"Fokus: {fokus.strip()}" if fokus.strip() else "")
    resp = genai_client("global").models.generate_content(model=model, contents=prompt, config=config)
    try:
        from .report_engine import _record_gemini

        _record_gemini(resp, model)
    except Exception:  # noqa: BLE001 - meteran tidak boleh menggagalkan riset
        logger.debug("meteran riset web gagal", exc_info=True)
    sources, queries = [], []
    for cand in getattr(resp, "candidates", None) or []:
        meta = getattr(cand, "grounding_metadata", None)
        if not meta:
            continue
        queries += list(getattr(meta, "web_search_queries", None) or [])
        for ch in getattr(meta, "grounding_chunks", None) or []:
            web = getattr(ch, "web", None)
            if web and getattr(web, "uri", None):
                item = {"judul": getattr(web, "title", "") or getattr(web, "domain", "") or "", "url": web.uri}
                if item not in sources:
                    sources.append(item)
    return {"ringkasan": (resp.text or "").strip(), "sumber": sources[:MAX_SOURCES], "kueri": queries[:8]}
