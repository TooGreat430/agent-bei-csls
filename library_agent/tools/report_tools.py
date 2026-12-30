"""Tool ADK untuk Report sub-agent: laporan TEMPLATE (retail, industri, planogram) dan laporan CUSTOM."""
from __future__ import annotations

import logging
import re
import time
from typing import Any

from google.adk.tools import ToolContext

from .. import insights, report_engine
from ..clients import get_user_id
from . import template_mod
from .rfm_tools import RFM_TOOLS, heavy_turn, is_rfm_request
from .visual_report_tools import VISUAL_TOOLS, buat_laporan_visual, revisi_laporan_visual  # noqa: F401

logger = logging.getLogger(__name__)


def _budget(func):
    """Laporan memakai banyak token: tolak dengan pesan jelas bila batas pemakaian harian/bulanan tercapai."""
    import functools

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        from ..usage import heavy_allowed

        ok, msg = heavy_allowed()
        if not ok:
            return {"status": "budget_limit", "message": msg + " Sampaikan pesan ini apa adanya ke user; jangan "
                                                                "membuat laporan dalam bentuk teks sebagai pengganti."}
        return func(*args, **kwargs)
    return wrapper


def _logged(func):
    import functools

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            result = func(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001  (jangan biarkan error menjatuhkan agent)
            logger.exception("%s gagal", func.__name__)
            result = {"status": "error", "message": f"Laporan gagal dibuat karena kendala teknis: {str(exc)[:200]}"}
        if isinstance(result, dict) and result.get("status") != "ok":
            logger.warning("%s -> %s: %s", func.__name__, result.get("status"), str(result.get("message"))[:300])
        return result
    return wrapper


DASHBOARD_ID = "dashboard_daya_saing_harga"
DASHBOARD_INFO = {
    "template_id": DASHBOARD_ID,
    "title": "Dashboard Daya Saing Harga Retail (langsung dari BigQuery)",
    "description": ("Dashboard eksekutif lengkap: Executive Summary multizona, lalu per zona (Nasional, Zona 1-3) "
                    "halaman konsumen (HET vs harga jual) dan outlet (HTO & margin bengkel), dengan KPI, tabel SKU, "
                    "grafik per segmen, anomali, dan kompetitor yang perlu diwaspadai. Data diambil langsung dari "
                    "BigQuery untuk periode yang diminta (bisa dibandingkan dengan periode lain); tidak butuh insight."),
    "formats": ["html", "pdf", "pptx"],
}
CONTENT_TYPES = {"html": "text/html; charset=utf-8", "pdf": "application/pdf",
                 "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}


def _render_dashboard(pages: list, meta: dict, fmt: str) -> bytes:
    from .. import dashboard_render as dr

    return {"html": dr.render_html, "pdf": dr.render_pdf, "pptx": dr.render_pptx}[fmt](pages, meta)


def generate_price_dashboard(tool_context: ToolContext, period: str = "", compare_period: str = "",
                             output_format: str = "", title: str = "", file_id: str = "",
                             modifikasi: str = "") -> dict[str, Any]:
    """Membuat LAPORAN (dashboard daya saing harga retail) langsung dari data BigQuery.

    Ini SATU-SATUNYA cara membuat laporan. Gunakan untuk semua permintaan laporan, termasuk
    "buatkan laporan dari insight tadi" (periode diambil otomatis dari insight di chat).

    Args:
        period: Periode utama. Format: "2026-Q3", "2026-07", atau rentang "2026-04:2026-06".
            Kosongkan jika user tidak menyebut periode; periode diambil dari insight di chat (atau bulan
            terakhir di file jika file_id diisi).
        file_id: Isi (mis. "f1") jika laporan dibuat dari FILE unggahan format survei retail, bukan BigQuery.
        compare_period: Periode pembanding (opsional, HANYA jika user meminta perbandingan), format sama.
        output_format: "pdf", "pptx" (PowerPoint), atau "html". Kosongkan jika user belum menyebut.
        title: Judul laporan (opsional).
        modifikasi: Catatan modifikasi user atas template, apa adanya (mis. "pisahkan halaman PCO dan MCO, tampilkan
            TOV per produk, pakai bar chart & heatmap, untuk C-Level/Brand Manager/Sales Regional Manager"). Isi bila
            user meminta perubahan isi/halaman/chart/audiens/detail; template akan DISESUAIKAN (bukan ditolak).
    """
    from .. import price_dashboard, price_data
    from ..config import live, settings

    t0 = time.monotonic()

    frame, entry = (None, None)
    if file_id.strip():
        frame, entry = _file_frame(tool_context, file_id.strip(), "retail")
        if frame is None:
            return {"status": "error", "message": entry}
        if not period.strip():
            period = _latest_month(frame)
    if not period.strip():
        texts = []
        for it in insights.list_full(tool_context.state):
            if it.get("source") != "bigquery":
                continue
            texts += [it.get("title", ""), it.get("content", ""), " ".join(it.get("citations") or []),
                      ((it.get("data") or {}).get("question") or "")]
        period = price_data.infer_period(texts) or ""
        if not period:
            return {"status": "needs_input",
                    "message": "Tanyakan ke user periode laporannya (mis. Juli 2026, atau Q3 2026 vs Q2 2026)."}
    fmt = report_engine.normalize_format(output_format)
    if not fmt:
        return {"status": "needs_input", "available_formats": DASHBOARD_INFO["formats"],
                "message": "Tanyakan ke user format yang diinginkan: PDF, PowerPoint, atau HTML (dengan tab)."}
    try:
        pa = price_data.parse_period(period)
        pb = price_data.parse_period(compare_period) if compare_period.strip() else None
    except ValueError as exc:
        return {"status": "error", "message": str(exc)}
    heroes = list(live("hero_products") or settings.hero_products)
    try:
        if frame is not None:
            from .. import data_engine as de

            agg, monthly = de.retail_report_rows(frame, pa, pb, heroes)
        else:
            agg, monthly = price_data.fetch(pa, pb, heroes, live("price_table") or settings.price_table)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Query dashboard gagal")
        hint = " Service account agent belum punya akses ke tabel BigQuery." if "403" in str(exc) or "Access Denied" in str(exc) else ""
        return {"status": "error", "message": f"Data BigQuery tidak bisa diambil.{hint}", "detail": str(exc)[:300]}
    dataset = price_data.build_dataset(agg, monthly, heroes, pa, pb, live("status_aman_below"), live("status_kritis_above"))
    if entry:
        dataset["source_label"] = f"File unggahan {entry['filename']}"
    if not dataset["has_data"]:
        return {"status": "error", "message": f"Tidak ada data survei untuk periode {pa['label']}. Coba periode lain."}
    mod_note = ""
    modifikasi = template_mod.effective(modifikasi)
    if modifikasi:
        got = template_mod.render(tool_context, "harga", dataset, modifikasi, output_format, fmt, title.strip(), t0)
        if got:
            return got
        mod_note = template_mod.FALLBACK_NOTE
    has_b = any(r["PERIOD"] == "B" for r in agg)
    company = live("company_name")
    narrative = price_dashboard.generate_narrative(dataset, company)
    chat_cards = [{"kategori": "INSIGHT DARI DISKUSI", "judul": i.get("title", ""),
                   "uraian": (i.get("content") or "")[:320], "tingkat": "perhatian"}
                  for i in insights.list_full(tool_context.state) if i.get("source") == "bigquery"]
    narrative["insight_eksekutif"] = (chat_cards[:2] + narrative.get("insight_eksekutif", []))[:4]
    pages = price_dashboard.build_pages(dataset, narrative, company)
    periode = f"{pb['label']} vs {pa['label']}" if pb else pa["label"]
    title = title.strip() or f"Dashboard Daya Saing Harga Retail {periode}"
    meta = {"report_title": title, "period_text": f"{periode} · Standardized per liter (IDR/L)", "company": company}
    try:
        data = _render_dashboard(pages, meta, fmt)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Render dashboard gagal")
        return {"status": "error", "message": f"Dashboard gagal dibuat: {exc}"}
    links = report_engine.save_output(get_user_id(tool_context), DASHBOARD_ID, title, data, fmt, CONTENT_TYPES[fmt],
                                      record={"source": "bigquery", "periode": pa["label"],
                                              "pembanding": pb["label"] if pb else None})
    note = "" if not pb or has_b else f" Data periode pembanding {pb['label']} tidak ditemukan, jadi kolom tren kosong."
    logger.info("Dashboard dibuat: %s (%s)", title, fmt)
    return {"status": "ok", "report_title": title, **links, "message": f"Dashboard siap.{note}{mod_note}"}


def preview_price_dashboard(tool_context: ToolContext, output_format: str = "") -> dict[str, Any]:
    """Contoh tampilan dashboard daya saing harga dengan DATA ILUSTRASI (bukan data asli).

    Args:
        output_format: "pdf", "pptx", atau "html". Kosongkan jika user belum menyebut.
    """
    from .. import price_dashboard, price_data, sample_price

    fmt = report_engine.normalize_format(output_format)
    if not fmt:
        return {"status": "needs_input", "available_formats": DASHBOARD_INFO["formats"],
                "message": "Tanyakan ke user format contoh yang diinginkan (PDF, PowerPoint, atau HTML)."}
    agg, monthly = sample_price.make()
    pa, pb = price_data.parse_period("2026-Q3"), price_data.parse_period("2026-Q2")
    dataset = price_data.build_dataset(agg, monthly, sample_price.HEROES, pa, pb)
    pages = price_dashboard.build_pages(dataset, {"ringkasan": [], "insight_eksekutif": [], "zona": {}}, "PT Pertamina Lubricants")
    for p in pages:
        p["footer"] = "CONTOH TAMPILAN — angka ilustrasi, bukan data asli · " + p["footer"]
    title = "CONTOH TAMPILAN - Dashboard Daya Saing Harga Retail"
    meta = {"report_title": title, "period_text": "Q2 2026 vs Q3 2026 · ILUSTRASI", "company": "PT Pertamina Lubricants"}
    data = _render_dashboard(pages, meta, fmt)
    links = report_engine.save_output(get_user_id(tool_context), DASHBOARD_ID, title, data, fmt, CONTENT_TYPES[fmt],
                                      record={"preview": True})
    return {"status": "ok", "report_title": title, **links,
            "message": "Ini contoh tampilan dengan angka ilustrasi, bukan data asli."}


generate_price_dashboard = _logged(_budget(heavy_turn("Dashboard Daya Saing Harga")(generate_price_dashboard)))
preview_price_dashboard = _logged(preview_price_dashboard)
INDUSTRY_ID = "daya_saing_harga_industri"


def _file_frame(tool_context: ToolContext, file_id: str, expected_kind: str):
    """Frame file unggahan yang sudah diberi aturan bisnis. Mengembalikan (frame, entry) atau (None, pesan)."""
    from .. import data_engine as de
    from ..config import live

    entry = next((f for f in tool_context.state.get("data_files", []) if f["file_id"] == file_id), None)
    if not entry:
        return None, f"File {file_id} tidak ada di chat ini."
    df, _ = de.load_frame(entry["uri"], entry["filename"], entry.get("sheet"))
    kind = de.detect_kind(df)
    if kind != expected_kind:
        return None, (f"File {entry['filename']} bukan format survei {expected_kind} (terdeteksi: {kind}); "
                      "laporan template ini tidak bisa dibuat dari file tersebut.")
    prepared, _ = de.prepare(df, kind, list(live("hero_products") or [])
                             )
    return prepared, entry


def _latest_month(df) -> str:
    months = sorted(m for m in df.get("PERIODE", []).dropna().unique() if isinstance(m, str) and len(m) == 7) \
        if "PERIODE" in df.columns else []
    return months[-1] if months else ""


def _industry_period(tool_context: ToolContext, period: str) -> str:
    from .. import price_data

    if period.strip():
        return period
    texts = []
    for it in insights.list_full(tool_context.state):
        if it.get("source") == "bigquery_industri":
            texts += [it.get("title", ""), it.get("content", ""), ((it.get("data") or {}).get("question") or "")]
    found = price_data.infer_period(texts) or ""
    return found.split(":")[-1] if ":" in found else ("" if "Q" in found else found)


def generate_industry_report(tool_context: ToolContext, period: str = "", output_format: str = "",
                             competitor: str = "", title: str = "", file_id: str = "",
                             modifikasi: str = "") -> dict[str, Any]:
    """Membuat laporan "Price Competitiveness Analysis — B2B Segment" (INDUSTRI) dari survei industri BigQuery.

    One-pager: tombol Early/Next Stage, KPI per kategori produk & segmen customer, matriks gap per zona
    dan per segmen customer (Agro, Construction, Fleet, Manufacturing, Marine, Mining), executive summary.
    Gap (%) = (harga kompetitor − HTD PTPL+3%) / HTD PTPL+3%; POSITIF = PTPL kompetitif.

    Args:
        period: Bulan laporan "YYYY-MM" (mis. "2026-08"). Dibandingkan otomatis dengan bulan sebelumnya.
            Kosongkan jika user tidak menyebut; diambil dari insight industri di chat.
        output_format: "pdf", "pptx", atau "html". Kosongkan jika user belum menyebut.
        competitor: Merek pembanding (default dari pengaturan, mis. SHELL).
        title: Judul laporan (opsional).
        file_id: Isi (mis. "f1") jika laporan dibuat dari FILE unggahan format survei industri, bukan BigQuery.
        modifikasi: Catatan modifikasi user atas template, apa adanya (mis. "pisahkan halaman PCO dan MCO, tampilkan
            TOV per produk, pakai bar chart & heatmap, untuk C-Level/Brand Manager/Sales Regional Manager"). Isi bila
            user meminta perubahan isi/halaman/chart/audiens/detail; template akan DISESUAIKAN (bukan ditolak).
    """
    from .. import industry_data as idm
    from .. import industry_report as ir
    from ..config import live

    t0 = time.monotonic()

    frame, entry = (None, None)
    if file_id.strip():
        frame, entry = _file_frame(tool_context, file_id.strip(), "industri")
        if frame is None:
            return {"status": "error", "message": entry}
        if not period.strip():
            period = _latest_month(frame)
    period = _industry_period(tool_context, period)
    if not period:
        return {"status": "needs_input", "message": "Tanyakan ke user bulan laporannya (mis. Agustus 2026)."}
    fmt = report_engine.normalize_format(output_format)
    if not fmt:
        return {"status": "needs_input", "available_formats": ["pdf", "pptx", "html"],
                "message": "Tanyakan ke user format yang diinginkan: PDF, PowerPoint, atau HTML (dengan tombol stage)."}
    try:
        pa = idm.month_period(period)
        pb = idm.month_period(idm.previous_month(pa["months"][0]))
    except ValueError as exc:
        return {"status": "error", "message": str(exc)}
    comps = [competitor.strip().upper()] if competitor.strip() else list(live("industry_competitors") or ["SHELL"])
    try:
        if frame is not None:
            from .. import data_engine as de

            rows = de.industry_report_rows(frame, pa, pb, live("industry_htd_column"),
                                           live("industry_segment_column") or "channel")
        else:
            rows = idm.fetch(pa, pb, live("industry_table"), live("industry_htd_column"),
                             live("industry_segment_column") or "channel")
    except Exception as exc:  # noqa: BLE001
        logger.exception("Query industri gagal")
        hint = " Service account agent belum punya akses ke tabel survei industri." if "403" in str(exc) or "Access Denied" in str(exc) else ""
        return {"status": "error", "message": f"Data survei industri tidak bisa diambil.{hint}", "detail": str(exc)[:300]}
    ds = idm.build_dataset(rows, list(live("industry_focus_products")), comps, pa, pb,
                           segments_focus=list(live("industry_segments") or []))
    if entry:
        ds["source_label"] = f"File unggahan {entry['filename']}"
    if not ds["has_data"]:
        msg = f"Tidak ada data survei industri untuk {pa['label']} dengan pembanding {', '.join(comps)}."
        if ds["unmatched"]:
            msg += " Nama produk di data tidak cocok dengan daftar produk fokus; contoh: " + ", ".join(ds["unmatched"][:5])
        return {"status": "error", "message": msg}
    mod_note = ""
    modifikasi = template_mod.effective(modifikasi)
    if modifikasi:
        got = template_mod.render(tool_context, "industri", ds, modifikasi, output_format, fmt, title.strip(), t0)
        if got:
            return got
        mod_note = template_mod.FALLBACK_NOTE
    company = live("company_name")
    narr = ir.generate_narrative(ds, comps[0])
    title = title.strip() or f"Price Competitiveness B2B {pa['label']}"
    meta = {"report_title": title, "company": company, "competitor": comps[0]}
    data = ir.RENDERERS[fmt](ds, narr, meta)
    links = report_engine.save_output(get_user_id(tool_context), INDUSTRY_ID, title, data, fmt, CONTENT_TYPES[fmt],
                                      record={"source": "bigquery_industri", "periode": pa["label"]})
    note = ""
    if ds["unmatched"]:
        note = f" Catatan: {len(ds['unmatched'])} nama produk di data tidak termasuk produk fokus dan tidak dihitung."
    return {"status": "ok", "report_title": title, **links, "message": "Laporan industri siap." + note + mod_note}


def preview_industry_report(tool_context: ToolContext, output_format: str = "") -> dict[str, Any]:
    """Contoh tampilan laporan industri (B2B) dengan DATA ILUSTRASI (bukan data asli).

    Args:
        output_format: "pdf", "pptx", atau "html". Kosongkan jika user belum menyebut.
    """
    from .. import industry_data as idm
    from .. import industry_report as ir

    fmt = report_engine.normalize_format(output_format)
    if not fmt:
        return {"status": "needs_input", "available_formats": ["pdf", "pptx", "html"],
                "message": "Tanyakan ke user format contoh yang diinginkan (PDF, PowerPoint, atau HTML)."}
    pa, pb = idm.month_period("2026-08"), idm.month_period("2026-07")
    ds = idm.build_dataset(ir.sample_rows(), idm.DEFAULT_FOCUS, ["SHELL"], pa, pb)
    title = "CONTOH TAMPILAN - Price Competitiveness B2B (ILUSTRASI)"
    meta = {"report_title": title, "company": "PT Pertamina Lubricants", "competitor": "SHELL"}
    data = ir.RENDERERS[fmt](ds, {}, meta)
    links = report_engine.save_output(get_user_id(tool_context), INDUSTRY_ID, title, data, fmt, CONTENT_TYPES[fmt],
                                      record={"preview": True})
    return {"status": "ok", "report_title": title, **links, "message": "Ini contoh tampilan dengan angka ilustrasi, bukan data asli."}


generate_industry_report = _logged(_budget(heavy_turn("Laporan Industri B2B")(generate_industry_report)))
preview_industry_report = _logged(preview_industry_report)


# ==========================================================================
# Pilihan laporan
# ==========================================================================
def list_report_options() -> dict[str, Any]:
    """Pilihan laporan yang tersedia: TEMPLATE (kerangka baku, bisa disesuaikan lewat modifikasi) atau CUSTOM (disusun bebas oleh model
    utama dengan design system PTPL, mengikuti prompt laporan MIR). Tampilkan ke user saat jenis belum jelas."""
    return {"status": "ok",
            "template": [
                {"nama": "Daya Saing Harga Retail", "sumber": "BigQuery retail / file survei retail",
                 "format": ["pdf", "pptx", "html"], "tool": "generate_price_dashboard"},
                {"nama": "Daya Saing Harga Industri (B2B)", "sumber": "BigQuery industri / file survei industri",
                 "format": ["pdf", "pptx", "html"], "tool": "generate_industry_report"},
                {"nama": "Kinerja Planogram PTPL vs Kompetitor", "sumber": "BigQuery planogram / file VM_PLANOGRAM",
                 "isi": "sebaran outlet (carry & ND), availability & visibility, whitespace, rekomendasi per audiens",
                 "format": ["pdf", "pptx", "html"], "tool": "generate_planogram_report"},
                {"nama": "Competitive Battlefield (Retail × Planogram)",
                 "sumber": "BigQuery retail + planogram (atau file retail + file planogram)",
                 "isi": "battlefield kategori, head-to-head harga × ekonomi × rak per KIMAP, momentum kompetitor, "
                        "white space, Sales Region, action matrix",
                 "format": ["pdf", "pptx", "html"], "tool": "generate_battlefield_report"}],
            "catatan": "Gabungan sumber hanya Retail × Planogram; Industri tidak bisa digabung (kunci produk berbeda).",
            "modifikasi_template": ("Semua template bisa disesuaikan dengan catatan user (pisah halaman per segmen, "
                                    "metrik per produk, jenis chart, audiens, versi detail) lewat parameter modifikasi."),
            "custom": {"sumber": ["retail", "industri", "planogram", "retail + planogram (gabungan)",
                                  "sellout (Selling Out Intelligence — hanya custom, belum ada template)", "file unggahan"],
                       "format": ["html", "pdf", "pptx"], "instruksi_tambahan": "dokumen unggahan (prompt/template) bisa dipakai lewat instruction_doc_id",
                       "status": "DRAFT sampai user menyetujui (approve)", "tool": "generate_custom_report"}}


# ==========================================================================
# Template planogram
# ==========================================================================
PLANOGRAM_ID = "kinerja_planogram"
PLANOGRAM_RENDER = {"html": "render_html", "pdf": "render_pdf", "pptx": "render_pptx"}


def _planogram_file_rows(tool_context: ToolContext, file_id: str, pa: dict, pb: dict | None):
    from .. import data_engine as de
    from .. import planogram_data as pdm

    entry = next((f for f in tool_context.state.get("data_files", []) if f["file_id"] == file_id), None)
    if not entry:
        return None, f"File {file_id} tidak ada di chat ini.", {}
    df, _ = de.load_frame(entry["uri"], entry["filename"], entry.get("sheet"))
    kind = entry.get("kind") if entry.get("kind_manual") else de.detect_kind(df)
    if kind != "planogram":
        return None, (f"File {entry['filename']} bukan format survei planogram VM_PLANOGRAM (terdeteksi: {kind}); "
                      "template planogram tidak bisa dibuat dari file tersebut."), {}
    prepared, notes = de.prepare(df, "planogram")
    return pdm.to_rows(prepared, pa, pb), entry, notes


def generate_planogram_report(tool_context: ToolContext, period: str = "", compare_period: str = "",
                              output_format: str = "", title: str = "", file_id: str = "",
                              focus: str = "", modifikasi: str = "") -> dict[str, Any]:
    """Membuat laporan TEMPLATE "Kinerja Planogram PTPL vs Kompetitor" (6 halaman, gaya design system PTPL).

    Isi: ringkasan eksekutif (KPI), sebaran outlet per SR (carry & ND), posisi per viskositas, availability &
    visibility (matriks KIMAP), analisa whitespace, dan rekomendasi untuk Management, Brand Owner, Sales Region.

    Args:
        period: Kuartal utama, mis. "2026-Q3". Kosongkan untuk default (dari pengaturan, mis. Q3 2026).
        compare_period: Kuartal pembanding. Kosongkan untuk kuartal sebelumnya secara otomatis.
        output_format: "pdf", "pptx" (PowerPoint), atau "html". Kosongkan jika user belum menyebut.
        title: Judul laporan (opsional).
        file_id: Isi (mis. "f1") jika laporan dibuat dari FILE unggahan berformat VM_PLANOGRAM, bukan BigQuery.
        focus: Penekanan tambahan dari user untuk narasi (opsional, mis. "fokus MCO Automatic di SR5").
        modifikasi: Catatan modifikasi user atas template, apa adanya (mis. "pisahkan halaman PCO dan MCO, tampilkan
            TOV per produk, pakai bar chart & heatmap, untuk C-Level/Brand Manager/Sales Regional Manager"). Isi bila
            user meminta perubahan isi/halaman/chart/audiens/detail; template akan DISESUAIKAN (bukan ditolak).
    """
    from .. import data_engine as de
    from .. import planogram_data as pdm
    from .. import planogram_report as pr
    from .. import ptpl_design
    from ..config import live

    t0 = time.monotonic()

    fmt = report_engine.normalize_format(output_format)
    if not fmt:
        return {"status": "needs_input", "available_formats": ["pdf", "pptx", "html"],
                "message": "Tanyakan ke user format yang diinginkan: PDF, PowerPoint, atau HTML."}
    try:
        pa = pdm.parse_period(period.strip() or live("planogram_default_period") or "2026-Q3")
        pb = pdm.parse_period(compare_period) if compare_period.strip() else pdm.previous_period(pa)
    except ValueError as exc:
        return {"status": "error", "message": str(exc)}
    entry, notes = None, {}
    if file_id.strip():
        rows, entry, notes = _planogram_file_rows(tool_context, file_id.strip(), pa, pb)
        if rows is None:
            return {"status": "error", "message": entry}
    else:
        try:
            raw = pdm.fetch(pa, pb, live("planogram_table"))
        except Exception as exc:  # noqa: BLE001
            logger.exception("Query planogram gagal")
            hint = (" Service account agent belum punya akses ke tabel VM_PLANOGRAM."
                    if "403" in str(exc) or "Access Denied" in str(exc) else "")
            return {"status": "error", "message": f"Data planogram tidak bisa diambil.{hint}", "detail": str(exc)[:300]}
        if raw.empty:
            return {"status": "error", "message": f"Tidak ada data planogram untuk {pa['label']}. Coba periode lain."}
        prepared, notes = de.prepare(raw, "planogram")
        rows = pdm.to_rows(prepared, pa, pb)
    keep = {k: v for k, v in notes.items() if k in ("excluded", "viskositas_2T_dinormalisasi")}
    ds = pdm.build_dataset(rows, pa, pb, float(live("planogram_carry_ratio_line") or 70),
                           int(live("planogram_min_carry") or 30), keep)
    if entry:
        ds["source_label"] = f"File unggahan {entry['filename']} (format VM_PLANOGRAM)"
    if not ds["has_data"]:
        return {"status": "error", "message": f"Tidak ada data oli mesin untuk {pa['label']}. Coba periode lain."}
    mod_note = ""
    modifikasi = template_mod.effective(modifikasi)
    if modifikasi:
        got = template_mod.render(tool_context, "planogram", ds, " ".join(x for x in (modifikasi.strip(), focus.strip()) if x),
                                  output_format, fmt, title.strip(), t0)
        if got:
            return got
        mod_note = template_mod.FALLBACK_NOTE
    narr = pr.generate_narrative(ds, live("company_name"), focus)
    pages = pr.build_pages(ds, narr)
    for p in pages:
        p["draft"] = False
    periode = f"{pb['label']} vs {pa['label']}" if ds["has_b"] else pa["label"]
    title = title.strip() or f"Kinerja Planogram PTPL vs Kompetitor {periode}"
    data = getattr(ptpl_design, PLANOGRAM_RENDER[fmt])(pages, title)
    links = report_engine.save_output(get_user_id(tool_context), PLANOGRAM_ID, title, data, fmt,
                                      report_engine.FORMATS[fmt][1],
                                      record={"source": "file" if entry else "bigquery_planogram", "periode": pa["label"],
                                              "pembanding": pb["label"] if pb else None})
    note = "" if ds["has_b"] or not pb else f" Data pembanding {pb['label']} tidak ditemukan, jadi kolom perubahan berisi n/a."
    return {"status": "ok", "report_title": title, **links, "message": f"Laporan planogram siap.{note}{mod_note}"}


def preview_planogram_report(tool_context: ToolContext, output_format: str = "") -> dict[str, Any]:
    """Contoh tampilan laporan planogram dengan DATA ILUSTRASI (bukan data asli).

    Args:
        output_format: "pdf", "pptx", atau "html". Kosongkan jika user belum menyebut.
    """
    from .. import data_engine as de
    from .. import planogram_data as pdm
    from .. import planogram_report as pr
    from .. import ptpl_design, sample_planogram

    fmt = report_engine.normalize_format(output_format)
    if not fmt:
        return {"status": "needs_input", "available_formats": ["pdf", "pptx", "html"],
                "message": "Tanyakan ke user format contoh yang diinginkan (PDF, PowerPoint, atau HTML)."}
    pa, pb = pdm.parse_period("2026-Q3"), pdm.parse_period("2026-Q2")
    prepared, notes = de.prepare(sample_planogram.rows(), "planogram")
    ds = pdm.build_dataset(pdm.to_rows(prepared, pa, pb), pa, pb, 70, 30,
                           {"viskositas_2T_dinormalisasi": notes.get("viskositas_2T_dinormalisasi")})
    ds["source_label"] = "CONTOH TAMPILAN — angka ilustrasi, bukan data asli"
    pages = pr.build_pages(ds, pr.fallback_narrative(ds))
    for p in pages:
        p["draft"] = False
    title = "CONTOH TAMPILAN - Kinerja Planogram PTPL vs Kompetitor (ILUSTRASI)"
    data = getattr(ptpl_design, PLANOGRAM_RENDER[fmt])(pages, title)
    links = report_engine.save_output(get_user_id(tool_context), PLANOGRAM_ID, title, data, fmt,
                                      report_engine.FORMATS[fmt][1], record={"preview": True})
    return {"status": "ok", "report_title": title, **links, "message": "Ini contoh tampilan dengan angka ilustrasi, bukan data asli."}


# ==========================================================================
# Template gabungan Retail × Planogram (Competitive Battlefield)
# ==========================================================================
BATTLEFIELD_ID = "competitive_battlefield"


def _file_entry(tool_context: ToolContext, file_id: str) -> dict | None:
    return next((f for f in tool_context.state.get("data_files", []) if f["file_id"] == file_id), None)


def battlefield_dataset(tool_context: ToolContext, period: str = "", compare_period: str = "",
                        retail_file_id: str = "", planogram_file_id: str = "") -> tuple[dict | None, str]:
    """Dataset Retail × Planogram dari BigQuery (default) atau dari dua file unggahan. (dataset, pesan error)."""
    import pandas as pd

    from .. import battlefield_data as bd
    from .. import data_engine as de
    from .. import planogram_data as pdm
    from ..config import live

    try:
        pa = pdm.parse_period(period.strip() or live("planogram_default_period") or "2026-Q3")
        pb = pdm.parse_period(compare_period) if compare_period.strip() else pdm.previous_period(pa)
    except ValueError as exc:
        return None, str(exc)
    notes: dict = {}
    # planogram
    if planogram_file_id.strip():
        rows, entry, pnotes = _planogram_file_rows(tool_context, planogram_file_id.strip(), pa, pb)
        if rows is None:
            return None, entry
        plan_src = f"file {entry['filename']}"
    else:
        try:
            raw = pdm.fetch(pa, pb, live("planogram_table"))
        except Exception as exc:  # noqa: BLE001
            logger.exception("Query planogram gagal")
            return None, "Data planogram tidak bisa diambil" + (
                " (service account belum punya akses ke VM_PLANOGRAM)." if "403" in str(exc) or "Access Denied" in str(exc) else ".")
        prepared, pnotes = de.prepare(raw, "planogram") if not raw.empty else (raw, {})
        rows = pdm.to_rows(prepared, pa, pb) if not raw.empty else pd.DataFrame()
        plan_src = "BigQuery VM_PLANOGRAM"
    if rows is None or rows.empty:
        return None, f"Tidak ada data planogram untuk {pa['label']}."
    # retail
    if retail_file_id.strip():
        entry = _file_entry(tool_context, retail_file_id.strip())
        if not entry:
            return None, f"File {retail_file_id} tidak ada di chat ini."
        df, _ = de.load_frame(entry["uri"], entry["filename"], entry.get("sheet"))
        kind = entry.get("kind") if entry.get("kind_manual") else de.detect_kind(df)
        if kind != "retail":
            return None, f"File {entry['filename']} bukan format survei retail (terdeteksi: {kind})."
        rprep, rnotes = de.prepare(df, "retail", live("hero_products"))
        price = bd.retail_rows_from_frame(rprep, pa, pb)
        retail_src = f"file {entry['filename']}"
    else:
        try:
            price = bd.fetch_retail(pa, pb, live("price_table"))
        except Exception as exc:  # noqa: BLE001
            logger.exception("Query retail gagal")
            return None, f"Data harga retail tidak bisa diambil: {str(exc)[:150]}"
        rnotes = {}
        retail_src = "BigQuery SURVEY_PRODUCTS"
    notes = {"planogram_dikecualikan": (pnotes or {}).get("excluded"), "retail_dikecualikan": (rnotes or {}).get("excluded"),
             "sumber": f"Planogram: {plan_src} · Retail: {retail_src}"}
    from .. import battlefield_dims as bdim

    so = bdim.so_mix(pa["end"])  # SO Mix P03D (sell-out BigQuery / Data Agent); {} bila tidak tersedia, tanpa error
    ds = bd.build_dataset(rows, price, pa, pb, float(live("planogram_carry_ratio_line") or 70),
                          int(live("battlefield_min_price_n") or 10), int(live("planogram_min_carry") or 30), notes,
                          so_mix=so)
    if not ds.get("pairs") and not ds.get("categories"):
        return None, f"Tidak ada KIMAP yang bisa dibandingkan untuk {pa['label']}."
    if retail_file_id.strip() or planogram_file_id.strip():
        ds["source_label"] = notes["sumber"]
    return ds, ""


def generate_battlefield_report(tool_context: ToolContext, period: str = "", compare_period: str = "",
                                output_format: str = "", title: str = "", retail_file_id: str = "",
                                planogram_file_id: str = "", focus: str = "", modifikasi: str = "",
                                foto_produk: str = "", sumber_foto: str = "", harga_marketplace: str = "",
                                data_tambahan: str = "", pertanyaan_tambahan: str = "",
                                file_tambahan: str = "", contoh_html: str = "",
                                master_prompt: str = "") -> dict[str, Any]:
    """Membuat laporan TEMPLATE gabungan "Competitive Battlefield: Review on Planogram & Price Competitiveness" (struktur &
    tampilan MIR V7 ±30 halaman, SELALU utuh). Permintaan user di luar template menjadi bagian terpisah
    "Analisis Tambahan" di akhir laporan (parameter modifikasi).

    Menggabungkan survei harga RETAIL dan survei rak PLANOGRAM per KIMAP. Isi: cover & kerangka; 01 Management
    C-Level (produk fokus, H2H, pergeseran & white space, indeks prioritas P1–P4, matriks portofolio); 02 Brand Owner
    (battlefield nasional, arsitektur harga, white space + foto & harga SKU yang di-highlight, per segmen MCO/PCO/
    COMMERCIAL: H2H, second tier, matriks; momentum kompetitor); 03 Sales Region (SR1–SR7, prioritas per SR, action
    matrix, validation trail). Status: Pemenang / Gap Eksekusi / Gap Ekonomi / Gap Harga / Double Jeopardy.

    Args:
        period: Kuartal utama, mis. "2026-Q3". Kosongkan untuk default.
        compare_period: Kuartal pembanding. Kosongkan untuk kuartal sebelumnya.
        output_format: "pdf", "pptx" (PowerPoint), atau "html". Kosongkan jika user belum menyebut.
        title: Judul laporan (opsional).
        retail_file_id: ID file survei retail unggahan (opsional; default BigQuery).
        planogram_file_id: ID file VM_PLANOGRAM unggahan (opsional; default BigQuery).
        focus: Penekanan tambahan dari user untuk narasi (opsional).
        modifikasi: Kebutuhan user DI LUAR template, apa adanya (KLine CAGR & SO Mix sudah otomatis di P03D; mis.
            "heatmap TOV per produk"). Template V7 tetap utuh; kebutuhan ini disajikan sebagai bagian terpisah
            "Analisis Tambahan" di akhir laporan. Kosongkan bila user hanya meminta mengikuti template.
        foto_produk: Foto produk sorotan yang DIUNGGAH user di chat: "NAMA PRODUK=doc_id" dipisah ";" (mis.
            "SHELL Rimula R4 Plus=d3; Castrol GTX=d4"; doc_id dari list_documents, jenis Gambar). Produk sorotan
            yang tidak diberi foto dilengkapi otomatis dari data.
        sumber_foto: Kosongkan pada panggilan pertama (alat mengembalikan pertanyaan klarifikasi untuk user). Isi
            "otomatis" bila user tidak punya foto / meminta memakai data yang ada; "tanpa" bila ingin tanpa foto.
        harga_marketplace: Kosongkan pada panggilan pertama (ikut ditanyakan ke user). "survei" bila user tidak punya
            data marketplace (kartu memakai harga survei); "file" (file Excel/CSV harga marketplace terakhir yang
            diunggah) atau "file:<file_id>"; "bq:<project.dataset.table>" bila user menyebut tabel BigQuery.
        data_tambahan: Sumber data untuk kebutuhan di modifikasi yang tidak ada di data battlefield: "sellout",
            "retail", "planogram", "industri", "file" (CSV/Excel unggahan), "dokumen". Kosongkan bila tidak perlu.
        pertanyaan_tambahan: Pertanyaan ke Data Agent untuk data_tambahan, dipisah ";" (mis. "volume sell-out per
            KLine per kuartal 2025-2026"). Kosongkan bila data sudah ditarik di chat ini.
        file_tambahan: ID file unggahan untuk data_tambahan="file"/"dokumen" (opsional; default file terakhir).
        contoh_html: CONTOH LAPORAN dari user (cetakan desain): doc_id dokumen unggahan (HTML paling akurat; PDF/
            PowerPoint/Word/gambar juga diterima). Laporan lalu DIBANGUN MENGIKUTI contoh itu (desain, urutan halaman,
            elemen) dengan data periode baru + permintaan di modifikasi. "tidak" bila user tidak punya contoh (pakai
            template standar). Kosongkan pada panggilan pertama bila belum jelas (alat akan menanyakannya).
        master_prompt: Master prompt / instruksi analisis user: doc_id dokumen atau teks apa adanya. Aturan di
            dalamnya diikuti bila berlaku (fleksibel). Kosongkan bila tidak ada.
    """
    from .. import battlefield_report as br
    from .. import ptpl_design
    from ..config import live

    t0 = time.monotonic()

    fmt = report_engine.normalize_format(output_format)
    if not fmt:
        return {"status": "needs_input", "available_formats": ["pdf", "pptx", "html"],
                "message": "Tanyakan ke user format yang diinginkan: PDF, PowerPoint, atau HTML."}
    ds, err = battlefield_dataset(tool_context, period, compare_period, retail_file_id, planogram_file_id)
    if not ds:
        return {"status": "error", "message": err}
    from .. import marketplace as mpl

    ex_kind, ex_doc, ex_content = _battlefield_example(tool_context, contoh_html)
    master_text = _battlefield_master(tool_context, master_prompt, ex_doc)
    cetakan_note = ""
    if ex_kind == "html":
        photos, foto_info, foto_note = _example_photos(tool_context, ds, sumber_foto, foto_produk)
        got = _battlefield_from_example(tool_context, ds, ex_doc, ex_content, master_text, modifikasi, focus, fmt,
                                        title, t0, photos=photos, foto_info=foto_info, foto_note=foto_note)
        if got:
            return got
        cetakan_note = EXAMPLE_FAILED
        sumber_foto, harga_marketplace = sumber_foto or "otomatis", harga_marketplace or "survei"
    elif ex_kind == "lain":
        focus = (focus + "\n" if focus else "") + EXAMPLE_HINT + ex_content[:4000]
        cetakan_note = EXAMPLE_OTHER.format(name=ex_doc.get("filename", "contoh"))
    if master_text and ex_kind != "html":
        focus = (focus + "\n" if focus else "") + "Aturan master prompt user (ikuti bila berlaku):\n" + master_text[:6000]
    modifikasi = template_mod.effective(modifikasi)
    mode = _photo_mode(sumber_foto, foto_produk)
    mp_mode, mp_ref = mpl.parse_mode(harga_marketplace)
    if not mode or not mp_mode:
        return _ask_inputs(ds, fmt, ask_photo=not mode, ask_market=not mp_mode, ask_example=not ex_kind,
                           found=_battlefield_example_found(tool_context) if not ex_kind else None)
    narr = br.generate_narrative(ds, live("company_name"), focus)
    periode = f"{ds['period']['b']} vs {ds['period']['a']}" if ds["has_b"] else ds["period"]["a"]
    title = title.strip() or f"Competitive Battlefield: Review on Planogram & Price Competitiveness {periode}"
    extra, extra_note = [], ""
    if modifikasi:
        got = _extra_section(tool_context, ds, modifikasi, data_tambahan, pertanyaan_tambahan, file_tambahan,
                             period, t0)
        if got.get("status") == "needs_authorization":
            return got
        extra, extra_note = got["pages"], got["note"]
    uploads, foto_note = _chat_product_photos(tool_context, ds, foto_produk)
    images, foto_info = br.load_images(ds, uploads, auto=mode != "tanpa")
    market, mp_note = _marketplace_prices(tool_context, ds, mp_mode, mp_ref)
    render = getattr(ptpl_design, PLANOGRAM_RENDER[fmt])
    try:
        data = render(br.build_pages(ds, narr, images=images, market=market, extra=extra), title)
    except Exception:  # noqa: BLE001 - foto rusak/bagian tambahan aneh → ulang tanpa foto & tanpa bagian tambahan
        logger.exception("battlefield: render lengkap gagal, ulang versi baku")
        data = render(br.build_pages(ds, narr, market=market), title)
        if extra:
            extra, extra_note = [], EXTRA_FAILED
    links = report_engine.save_output(get_user_id(tool_context), BATTLEFIELD_ID, title, data, fmt,
                                      report_engine.FORMATS[fmt][1],
                                      record={"source": "retail_planogram", "periode": ds["period"],
                                              "modifikasi": modifikasi or None})
    return {"status": "ok", "report_title": title, **links, "jumlah_status": ds.get("status_counts"),
            "produk_sorotan": foto_info, "halaman_tambahan": max(len(extra) - 1, 0),
            "message": "Laporan gabungan Retail × Planogram siap (struktur V7)." + cetakan_note + extra_note + mp_note
                       + foto_note}


EXAMPLE_FAILED = (" Contoh laporan dari user belum bisa diterapkan penuh pada percobaan ini, jadi laporan memakai "
                  "template battlefield standar (struktur V7) dengan data terbaru. Sampaikan dengan sopan dan tawarkan "
                  "mencoba lagi. Jangan menyebut error atau istilah teknis.")
EXAMPLE_OTHER = (" Contoh '{name}' bukan file HTML, jadi tampilannya mengikuti template battlefield standar (struktur "
                 "V7) dan isi contoh dipakai sebagai acuan penekanan analisis. Sampaikan: untuk tampilan yang sama "
                 "persis dengan contoh, user bisa mengunggah versi HTML-nya.")
EXAMPLE_HINT = ("Contoh laporan user (acuan struktur & penekanan; angka di dalamnya data LAMA, jangan dipakai):\n")
EXAMPLE_NO = {"tidak", "tidak_ada", "tanpa", "standar", "baku", "none", "no", "default", "template"}


def _battlefield_example(tool_context: ToolContext, contoh_html: str) -> tuple[str, dict | None, str]:
    """('html', doc, html) / ('lain', doc, teks) / ('standar', None, '') / ('', None, '') = belum ditanyakan.
    Contoh hanya dipakai bila disebut eksplisit (doc_id). Tidak pernah melempar."""
    from .. import battlefield_template as bt
    from .doc_tools import DOCS_KEY, document_instructions

    ref = (contoh_html or "").strip()
    docs = list(tool_context.state.get(DOCS_KEY, []) or [])
    if ref.lower().replace(" ", "_") in EXAMPLE_NO:
        return "standar", None, ""

    def as_html(doc):
        is_html = doc.get("jenis") == "HTML" or str(doc.get("filename", "")).lower().endswith((".html", ".htm"))
        if not is_html or not doc.get("uri"):
            return ""
        try:
            raw = _gcs_text(doc["uri"])
        except Exception:  # noqa: BLE001
            logger.warning("battlefield: contoh HTML %s tidak terbaca", doc.get("doc_id"), exc_info=True)
            return ""
        return raw if bt.split_template(raw) else ""
    if ref:
        doc = next((d for d in docs if d["doc_id"] == ref), None)
        if not doc:
            return "", None, ""
        raw = as_html(doc)
        if raw:
            return "html", doc, raw
        try:
            text = document_instructions(doc["doc_id"], tool_context.state, limit=20000)
        except Exception:  # noqa: BLE001
            text = ""
        return ("lain", doc, text) if text else ("standar", None, "")
    # Kosong -> TIDAK dipakai otomatis (31 Des): HTML lama di chat membuat permintaan "template battlefield" biasa
    # ikut meniru desain contoh. Pemanggil menanyakan dulu (menyebut file yang ditemukan).
    return "", None, ""


def _battlefield_example_found(tool_context: ToolContext) -> dict | None:
    """Dokumen HTML/HTM terakhir di chat yang mungkin contoh laporan (hanya untuk ditawarkan, tanpa membaca isi)."""
    from .doc_tools import DOCS_KEY

    for doc in reversed(list(tool_context.state.get(DOCS_KEY, []) or [])):
        if doc.get("jenis") == "HTML" or str(doc.get("filename", "")).lower().endswith((".html", ".htm")):
            return doc
    return None


def _battlefield_master(tool_context: ToolContext, master_prompt: str, example_doc: dict | None) -> str:
    """Teks master prompt: doc_id -> isi dokumen; teks -> apa adanya; kosong -> dokumen unggahan bernama *prompt*."""
    from .doc_tools import DOCS_KEY, document_instructions

    ref = (master_prompt or "").strip()
    docs = list(tool_context.state.get(DOCS_KEY, []) or [])
    try:
        if ref:
            doc = next((d for d in docs if d["doc_id"] == ref), None)
            return document_instructions(doc["doc_id"], tool_context.state, limit=60000) if doc else ref
        skip = (example_doc or {}).get("doc_id")
        for doc in reversed(docs):
            if doc["doc_id"] != skip and "prompt" in str(doc.get("filename", "")).lower():
                return document_instructions(doc["doc_id"], tool_context.state, limit=60000)
    except Exception:  # noqa: BLE001
        logger.warning("battlefield: master prompt tidak terbaca", exc_info=True)
    return ""


def _example_photos(tool_context: ToolContext, ds: dict, sumber_foto: str,
                    foto_produk: str) -> tuple[list[dict], list[dict], str]:
    """Foto SKU untuk laporan cetakan: jalur sama dengan template standar (unggahan chat -> pustaka -> Visual
    Merchandiser). Mode cetakan tidak menanyakan foto: default otomatis. Tidak pernah gagal."""
    from .. import battlefield_report as br
    from .. import product_images as pi

    try:
        mode = _photo_mode(sumber_foto, foto_produk) or "otomatis"
        if mode == "tanpa":
            return [], [], ""
        uploads, note = _chat_product_photos(tool_context, ds, foto_produk)
        images, info = br.load_images(ds, uploads, auto=True)
        photos = []
        for h in br.highlight_products(ds):
            data, src = images.get(pi.key(h["brand"], h["series"]), (None, ""))
            photos.append({**h, "data": data, "src": src})
        return photos, info, note
    except Exception:  # noqa: BLE001
        logger.warning("battlefield cetakan: foto produk gagal disiapkan; laporan tanpa foto", exc_info=True)
        return [], [], ""


def _example_photo_msg(got: dict, foto_info: list[dict], foto_note: str) -> str:
    """Pesan jujur soal foto produk pada laporan cetakan (31 Des: agent sempat mengklaim foto dari sistem)."""
    if not got.get("photo_pages"):
        return (" Contoh tidak memuat kotak foto produk, jadi laporan ini tanpa foto produk; JANGAN mengatakan foto "
                "diambil dari sistem.")
    shown = [i for i in foto_info if i.get("foto") and i["foto"] != "belum tersedia"]
    missing = [i["produk"] for i in foto_info if i.get("foto") == "belum tersedia"]
    if not got.get("photos_shown") or not shown:
        msg = (" Foto produk sorotan BELUM tersedia di sistem, jadi kotak foto pada kartu produk dikosongkan. Sampaikan "
               "jujur; JANGAN mengatakan foto diambil dari sistem. Tawarkan: user bisa mengunggah foto produk "
               "tersebut di chat (foto_produk) untuk dipasang.")
    else:
        msg = (" Foto produk sorotan dipasang di kartu produk; sumber per produk ada di produk_sorotan (unggahan user / "
               "pustaka foto SKU / crop rak Visual Merchandiser), sebutkan sesuai data itu.")
        if missing:
            msg += (" Foto untuk " + ", ".join(missing) + " belum tersedia (kotak dikosongkan); tawarkan user "
                    "mengunggahnya.")
    return msg + foto_note


def _battlefield_from_example(tool_context: ToolContext, ds: dict, doc: dict, html: str, master: str,
                              modifikasi: str, focus: str, fmt: str, title: str, t0: float,
                              photos: list[dict] | None = None, foto_info: list[dict] | None = None,
                              foto_note: str = "") -> dict[str, Any] | None:
    """Laporan battlefield mengikuti contoh HTML user (cetakan). None -> pemanggil memakai template standar."""
    from .. import battlefield_template as bt
    from .. import custom_report as cr
    from ..config import live
    from .rfm_tools import _num

    periode = f"{ds['period']['b']} vs {ds['period']['a']}" if ds["has_b"] else ds["period"]["a"]
    title = title.strip() or f"Competitive Battlefield: Review on Planogram & Price Competitiveness {periode}"
    request = "\n".join(x for x in (modifikasi.strip(), focus.strip()) if x)
    budget = max(60.0, _num(live("battlefield_template_budget"), 300) - (time.monotonic() - t0))
    try:
        got = bt.fill(html, ds, request, master, title, budget, photos=photos)
        if not got:
            return None
        if fmt == "html":
            data = got["html"].encode("utf-8")
        else:
            data = cr.render_format(title, got["body"], fmt, source=ds.get("source_label") or "")
    except Exception:  # noqa: BLE001
        logger.exception("battlefield: laporan dari contoh HTML gagal; pakai template standar")
        return None
    links = report_engine.save_output(get_user_id(tool_context), BATTLEFIELD_ID, title, data, fmt,
                                      report_engine.FORMATS[fmt][1],
                                      record={"source": "retail_planogram", "periode": ds["period"],
                                              "modifikasi": modifikasi or None, "contoh": doc.get("filename")})
    msg = (f"Laporan battlefield dibangun mengikuti contoh '{doc.get('filename', 'HTML')}' (desain & urutan halaman "
           f"dipertahankan) dengan data {periode}; semua angka dihitung ulang dari data."
           " Gambar dari contoh/internet tidak dipakai." + _example_photo_msg(got, foto_info or [], foto_note))
    if request:
        msg += " Permintaan modifikasi user sudah diterapkan pada halaman terkait; sebutkan singkat."
    if got["new_pages"]:
        msg += f" Ada {got['new_pages']} halaman baru sesuai permintaan."
    if got["fallback_pages"]:
        msg += (f" {got['fallback_pages']} halaman disajikan dalam format ringkas (tabel data) agar angkanya tetap "
                "akurat; sampaikan dengan sopan dan tawarkan membuat ulang bila perlu.")
    if fmt != "html":
        msg += (" Versi PDF/PowerPoint mengikuti struktur & isi contoh, tetapi tampilan paling identik ada di format "
                "HTML; tawarkan versi HTML.")
    if master:
        msg += " Aturan master prompt user diikuti sejauh berlaku."
    return {"status": "ok", "report_title": title, **links, "jumlah_status": ds.get("status_counts"),
            "halaman": got["pages"], "produk_sorotan": foto_info or [], "message": msg}


EXTRA_FAILED = (" Kebutuhan tambahan user belum bisa disajikan pada percobaan ini, jadi laporan berisi struktur baku V7. "
                "Sampaikan dengan sopan dan tawarkan mencoba lagi (user cukup mengirim ulang permintaan). Jangan "
                "menyebut error atau istilah teknis.")


def _extra_section(tool_context: ToolContext, ds: dict, modifikasi: str, data_tambahan: str, pertanyaan: str,
                   file_id: str, period: str, t0: float) -> dict[str, Any]:
    """Bagian "Analisis Tambahan" (berdiri sendiri) untuk kebutuhan di luar template. Tidak pernah melempar."""
    from .. import battlefield_extra as bx
    from .. import battlefield_report as br
    from ..config import live
    from .rfm_tools import _num

    try:
        texts = ["## DATA BATTLEFIELD RETAIL × PLANOGRAM (dihitung kode)\n" + template_mod.dataset_text(ds)]
        src_note = ""
        src = (data_tambahan or "").strip().lower()
        if src:
            qs = [q.strip() for q in re.split(r"[;\n]+", pertanyaan or "") if q.strip()]
            got = _gather_source(tool_context, modifikasi, src, qs or None, file_id, period)
            if got.get("status") == "needs_authorization":
                return got
            if got.get("status") == "ok":
                texts.append(f"## DATA TAMBAHAN — {got.get('label') or src} (sumber terpisah, disajikan berdampingan)\n"
                             + got["data_text"])
            else:
                src_note = (" Data tambahan yang diminta belum bisa diambil, jadi bagian tambahan hanya memakai data "
                            "battlefield; sampaikan dengan sopan.")
        spent = time.monotonic() - t0
        budget = max(45.0, _num(live("visual_report_budget"), 240) - spent - 30)
        foot = f"Competitive Battlefield · {ds['period']['a']}"
        pages, missing = bx.make_section(modifikasi, "\n\n".join(texts), br.page_common(ds), foot, budget)
    except Exception:  # noqa: BLE001
        logger.exception("battlefield: bagian analisis tambahan gagal")
        return {"status": "ok", "pages": [], "note": EXTRA_FAILED}
    if not pages:
        return {"status": "ok", "pages": [], "note": EXTRA_FAILED}
    note = (f" Kebutuhan di luar template disajikan sebagai bagian terpisah 'Analisis Tambahan' ({len(pages) - 1} "
            "halaman) sebelum penutup; struktur V7 tetap utuh. Sebutkan singkat isinya.")
    if missing:
        note += f" Sebagian belum bisa disajikan karena datanya belum ada: {missing}. Tanyakan apakah user punya datanya."
    return {"status": "ok", "pages": pages, "note": note + src_note}


def _marketplace_prices(tool_context: ToolContext, ds: dict, mode: str, ref: str) -> tuple[dict, str]:
    """Harga marketplace per produk sorotan dari file/tabel user. Gagal -> ({}, pesan sopan); tidak pernah melempar."""
    if mode not in ("file", "bq"):
        return {}, ""
    from .. import battlefield_report as br
    from .. import marketplace as mpl

    sorry = (" Data harga marketplace belum bisa dibaca{why}, jadi kartu produk memakai harga survei. Sampaikan dengan "
             "sopan dan minta user mengecek datanya (kolom nama produk, harga, isi kemasan).")
    try:
        if mode == "bq":
            df, label = mpl.fetch_table(ref), f"tabel {ref}"
        else:
            from .file_tools import _frame

            files = tool_context.state.get("data_files", [])
            entry = next((f for f in files if f["file_id"] == ref), None) if ref else (files[-1] if files else None)
            if not entry:
                return {}, (" Belum ada file harga marketplace yang diunggah, jadi kartu produk memakai harga survei. "
                            "Tawarkan user mengunggah file Excel/CSV-nya bila ingin dibandingkan.")
            df, label = _frame(entry)[0], f"file {entry['filename']}"
        rows, why = mpl.rows_from_frame(df)
        if not rows:
            return {}, sorry.format(why=f" ({why})")
        market = mpl.for_products(rows, br.highlight_products(ds))
        for v in market.values():
            v["sumber"] = label
    except Exception:  # noqa: BLE001
        logger.warning("Harga marketplace gagal dibaca (%s %s)", mode, ref, exc_info=True)
        return {}, sorry.format(why="")
    if not market:
        return {}, (" Data marketplace terbaca, tetapi tidak ada listing yang cocok dengan produk sorotan, jadi kartu "
                    "memakai harga survei. Sampaikan dengan sopan.")
    return market, f" Harga marketplace dari {label} ditampilkan di kartu produk sorotan (median per liter)."


PHOTO_AUTO = {"otomatis", "auto", "adk", "data", "tidak", "tidak_ada", "sistem", "ya_otomatis"}
PHOTO_NONE = {"tanpa", "tanpa_foto", "kosong", "none"}


def _photo_mode(sumber_foto: str, foto_produk: str) -> str:
    """'' (belum ditanyakan ke user) / 'unggahan' / 'otomatis' / 'tanpa'."""
    s = sumber_foto.strip().lower().replace(" ", "_")
    if foto_produk.strip():
        return "unggahan"
    if s in PHOTO_NONE:
        return "tanpa"
    if s in PHOTO_AUTO or s.startswith(("otomatis", "pakai", "gunakan")):
        return "otomatis"
    return ""


def _ask_inputs(ds: dict, fmt: str, ask_photo: bool = True, ask_market: bool = True,
                ask_example: bool = False, found: dict | None = None) -> dict[str, Any]:
    """Klarifikasi ke user SEKALIGUS sebelum laporan dibuat: contoh laporan, foto produk sorotan, harga marketplace."""
    from .. import battlefield_report as br

    prods = [f"{h['brand']} {h['series']} ({h['label']}, {h['kind']})" for h in br.highlight_products(ds)]
    example_q = ("(0) CONTOH LAPORAN: tanyakan apakah user punya contoh laporan battlefield (paling baik file HTML; "
                 "PDF/PowerPoint juga bisa) yang ingin diikuti tampilannya. Ada -> minta diunggah lalu isi "
                 "contoh_html=doc_id (pertanyaan foto & marketplace tidak perlu lagi). Tidak ada -> contoh_html=\"tidak\""
                 " (pakai template battlefield standar).")
    if found:
        example_q += (f" Di chat ini sudah ada file '{found.get('filename', 'HTML')}' (doc_id {found.get('doc_id')}): "
                      "tanyakan apakah laporan mau MENGIKUTI TAMPILAN file itu (contoh_html=doc_id tersebut) atau "
                      "memakai template battlefield standar (contoh_html=\"tidak\"). Jangan memilih sendiri.")
    if not prods:                                   # tidak ada kartu produk -> tidak ada yang perlu ditanyakan
        if ask_example:
            return {"status": "needs_input", "produk_sorotan": [], "output_format": fmt,
                    "message": "SEBELUM membuat laporan, tanyakan ke user dengan bahasa sederhana: " + example_q
                               + " Setelah user menjawab, panggil lagi dengan parameter yang sama + jawaban tersebut "
                                 "(serta sumber_foto=\"otomatis\" dan harga_marketplace=\"survei\")."}
        return {"status": "needs_input", "produk_sorotan": [], "output_format": fmt,
                "message": "Tidak ada produk sorotan; panggil lagi alat ini dengan sumber_foto=\"otomatis\" dan "
                           "harga_marketplace=\"survei\"."}
    parts = [example_q] if ask_example else []
    if ask_photo:
        parts.append("(1) FOTO: apakah user ingin mengunggah foto produk tersebut? Jika ya, minta diunggah (sebutkan "
                     "foto untuk produk mana) lalu isi foto_produk=\"NAMA PRODUK=doc_id\". Tidak punya / pakai data "
                     "yang ada -> sumber_foto=\"otomatis\"; tanpa foto -> sumber_foto=\"tanpa\".")
    if ask_market:
        parts.append("(2) HARGA MARKETPLACE: kartu produk memakai harga jual per liter dari survei. Tanyakan apakah user "
                     "punya data harga marketplace (file Excel/CSV untuk diunggah, atau nama tabel BigQuery) untuk "
                     "dibandingkan. Ada file -> minta diunggah lalu harga_marketplace=\"file\"; tabel BigQuery -> "
                     "harga_marketplace=\"bq:project.dataset.table\"; tidak ada -> harga_marketplace=\"survei\".")
    return {"status": "needs_input", "produk_sorotan": prods, "output_format": fmt,
            "message": ("SEBELUM membuat laporan, tanyakan ke user dalam SATU pesan dengan bahasa sederhana. Laporan "
                        "akan menyorot produk berikut (sebutkan produk_sorotan). " + " ".join(parts)
                        + " Setelah user menjawab, panggil lagi dengan parameter yang sama + jawaban tersebut.")}


def _chat_product_photos(tool_context: ToolContext, ds: dict, foto_produk: str) -> tuple[dict[str, bytes], str]:
    """Foto unggahan user -> {key produk sorotan: bytes}; juga disimpan ke pustaka (best effort). Tidak pernah gagal."""
    if not foto_produk.strip():
        return {}, ""
    from .. import battlefield_report as br
    from .. import product_images as pi
    from .. import vision

    out, skipped = {}, []
    try:
        items = br.highlight_products(ds)
        for name, doc_id in pi.parse_assignments(foto_produk):
            h = pi.match(name, items)
            got = vision.payloads(vision.images_for(tool_context.state, [doc_id]))
            if not h or not got:
                skipped.append(name)
                continue
            out[pi.key(h["brand"], h["series"])] = got[0][1]
            try:
                pi.save(h["brand"], h["series"], got[0][1])
            except Exception:  # noqa: BLE001 - tetap dipakai di laporan ini walau gagal disimpan
                logger.warning("Foto unggahan %s gagal disimpan ke pustaka", name, exc_info=True)
    except Exception:  # noqa: BLE001
        logger.warning("Foto unggahan user gagal diproses", exc_info=True)
    note = ""
    if skipped:
        note = (" Foto untuk " + ", ".join(skipped) + " tidak dipakai karena produk tersebut bukan produk sorotan "
                "laporan ini atau gambarnya tidak terbaca (lihat produk_sorotan).")
    return out, note


def preview_battlefield_report(tool_context: ToolContext, output_format: str = "") -> dict[str, Any]:
    """Contoh tampilan laporan Competitive Battlefield dengan DATA ILUSTRASI (bukan data asli).

    Args:
        output_format: "pdf", "pptx", atau "html". Kosongkan jika user belum menyebut.
    """
    from .. import battlefield_data as bd
    from .. import battlefield_report as br
    from .. import data_engine as de
    from .. import planogram_data as pdm
    from .. import ptpl_design, sample_planogram, sample_retail

    fmt = report_engine.normalize_format(output_format)
    if not fmt:
        return {"status": "needs_input", "available_formats": ["pdf", "pptx", "html"],
                "message": "Tanyakan ke user format contoh yang diinginkan (PDF, PowerPoint, atau HTML)."}
    pa, pb = pdm.parse_period("2026-Q3"), pdm.parse_period("2026-Q2")
    prep, _ = de.prepare(sample_planogram.rows(), "planogram")
    rprep, _ = de.prepare(sample_retail.rows(), "retail")
    ds = bd.build_dataset(pdm.to_rows(prep, pa, pb), bd.retail_rows_from_frame(rprep, pa, pb), pa, pb,
                          so_mix=bd.sample_so_mix(pdm.to_rows(prep, pa, pb)))
    ds["source_label"] = "CONTOH TAMPILAN — angka ilustrasi, bukan data asli"
    pages = br.build_pages(ds, br.fallback_narrative(ds))
    title = "CONTOH TAMPILAN - Competitive Battlefield (ILUSTRASI)"
    data = getattr(ptpl_design, PLANOGRAM_RENDER[fmt])(pages, title)
    links = report_engine.save_output(get_user_id(tool_context), BATTLEFIELD_ID, title, data, fmt,
                                      report_engine.FORMATS[fmt][1], record={"preview": True})
    return {"status": "ok", "report_title": title, **links, "message": "Ini contoh tampilan dengan angka ilustrasi, bukan data asli."}


# ==========================================================================
# Laporan custom (prompt MIR + model utama)
# ==========================================================================
CUSTOM_ID = "laporan_custom"
CUSTOM_KEY = "custom_reports"
INSIGHT_DOMAIN = {"bigquery": "retail", "bigquery_industri": "industri", "bigquery_planogram": "planogram",
                  "bigquery_retail_planogram": "retail_planogram"}


def _gcs_text(uri: str) -> str:
    from ..clients import parse_gcs_uri, storage_client

    bucket, path = parse_gcs_uri(uri)
    return storage_client().bucket(bucket).blob(path).download_as_text()


def _gcs_put(uri: str, text: str, content_type: str = "text/plain; charset=utf-8") -> None:
    from ..clients import parse_gcs_uri, storage_client

    bucket, path = parse_gcs_uri(uri)
    storage_client().bucket(bucket).blob(path).upload_from_string(text, content_type=content_type)


def _insight_blocks(tool_context: ToolContext, domain: str = "", file_based: bool = False) -> list[str]:
    from .. import custom_report as cr

    out = []
    for it in insights.list_full(tool_context.state):
        src = it.get("source", "")
        if file_based and not str(src).startswith("file"):
            continue
        if not file_based and INSIGHT_DOMAIN.get(src) != domain:
            continue
        data = it.get("data") or {}
        tables = [data] if data.get("columns") else []
        out.append(cr.data_block(f"Insight tersimpan: {it.get('title', '')}", it.get("content", ""), tables))
    return out


def _file_auto_analyses(kind: str) -> list[tuple[str, dict]]:
    """Analisis standar per jenis file untuk bahan laporan custom (dihitung pandas)."""
    if kind == "planogram":
        return [("ND PTPL per kuartal & SR", {"preset": "planogram_nd", "preset_args": {"group_by": ["SR"]}}),
                ("ND PTPL per segmen & viskositas", {"preset": "planogram_nd",
                                                      "preset_args": {"group_by": ["SEGMEN_USAGE", "VISCOSITY"]}}),
                ("Skor AV PTPL vs kompetitor per SR (dalam KIMAP)", {"preset": "planogram_av", "preset_args": {"group_by": ["SR"]}}),
                ("Skor AV per KIMAP", {"preset": "planogram_av", "preset_args": {"group_by": ["PAIR_KIMAP"]}}),
                ("Whitespace per SR", {"preset": "planogram_whitespace", "preset_args": {"group_by": ["SR"]}})]
    if kind == "retail":
        return [("Gap harga PTPL vs kompetitor (KIMAP) per zona", {"preset": "gap_kimap",
                                                                   "preset_args": {"metrics": ["HJ_L", "HTO_L", "MARG_L"],
                                                                                   "group_by": ["ZONA"]}}),
                ("Gap harga Product Hero per zona", {"preset": "gap_kimap", "preset_args": {
                    "metrics": ["HJ_L", "HTO_L"], "group_by": ["ZONA"], "hero_only": True}})]
    if kind == "industri":
        return [("Gap % per channel", {"group_by": ["channel"], "metrics": [{"column": "GAP_PCT", "agg": "mean",
                                                                              "name": "GAP_PCT_RATA2"}]}),
                ("Gap % per zona", {"group_by": ["ZONA"], "metrics": [{"column": "GAP_PCT", "agg": "mean",
                                                                         "name": "GAP_PCT_RATA2"}]})]
    return []


def _file_data_text(tool_context: ToolContext, file_id: str) -> tuple[str, str, str]:
    """(teks data, jenis file, sumber) dari file unggahan: analisis standar + hasil analisis & insight di chat."""
    from .. import custom_report as cr
    from .. import data_engine as de
    from .data_tools import LAST_KEY
    from .file_tools import _prepared

    files = tool_context.state.get("data_files", [])
    entry = next((f for f in files if f["file_id"] == file_id), None) if file_id else (files[-1] if files else None)
    if not entry:
        return "", "", ""
    frame, notes, kind = _prepared(entry)
    head = (f"### File: {entry['filename']} (jenis data: {kind}; baris dipakai {notes.get('rows_used')}; "
            f"dikecualikan: {notes.get('excluded') or 'tidak ada'})")
    if notes.get("tata_letak"):
        head += f"\nTata letak: {notes['tata_letak'].get('jenis')} — header bertingkat sudah digabung menjadi nama kolom."
    if notes.get("harga_per_liter"):
        head += "\nPENTING: " + notes["harga_per_liter"]
    blocks = [head]
    for label, plan in _file_auto_analyses(kind):
        try:
            res = de.run_plan({"f": frame}, {"file": "f", "limit": 200, **plan})
            blocks.append(cr.data_block(label, "", [{"columns": res["columns"], "rows": res["rows"],
                                                     "total_rows": res["rows_total"]}]))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Analisis standar '%s' gagal: %s", label, str(exc)[:200])
    if kind not in ("retail", "industri", "planogram"):
        blocks.append(_frame_block(frame))
    from .file_tools import ANALYSES_KEY

    for a in [x for x in tool_context.state.get(ANALYSES_KEY, []) or [] if x.get("file") == entry["filename"]][-6:]:
        try:
            res = de.run_plan({a["plan"]["file"]: frame}, a["plan"], max_rows=200)
            blocks.append(cr.data_block(f"Analisis di chat: {a['question']}", "",
                                        [{"columns": res["columns"], "rows": res["rows"], "total_rows": res["rows_total"]}]))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Analisis %s tidak bisa dijalankan ulang: %s", a.get("id"), str(exc)[:200])
    blocks += _code_result_blocks(tool_context)
    blocks += _chart_blocks(tool_context)
    last = tool_context.state.get(LAST_KEY) or {}
    if not tool_context.state.get(ANALYSES_KEY) and last.get("domain") == "file" and last.get("file_id") == entry["file_id"]:
        blocks.append(cr.data_block(f"Analisis terakhir di chat: {last.get('question', '')}", "", last.get("tables")))
    blocks += _insight_blocks(tool_context, file_based=True)
    return "\n\n".join(blocks) if len(blocks) > 1 else "", kind, f"File unggahan {entry['filename']}"


DOC_SOURCE_CHARS = 100_000


def _document_data_text(tool_context: ToolContext, doc_id: str = "") -> tuple[str, str]:
    """Isi dokumen hasil analisis (TXT/PDF/Word/PPT) sebagai data laporan. Angka laporan dicek terhadap teks ini."""
    from .. import custom_report as cr
    from .doc_tools import DOCS_KEY, document_instructions

    docs = [d for d in tool_context.state.get(DOCS_KEY, []) or [] if d.get("text_uri")]
    if doc_id:
        docs = [d for d in docs if d["doc_id"] == doc_id]
    elif docs:
        docs = docs[-3:]
    if not docs:
        return "", ""
    per_doc = DOC_SOURCE_CHARS // len(docs)
    blocks = [cr.data_block(f"Dokumen hasil analisis: {d['filename']} ({d.get('jenis')})",
                            document_instructions(d["doc_id"], tool_context.state, per_doc)) for d in docs]
    return "\n\n".join(blocks), "Dokumen unggahan " + ", ".join(d["filename"] for d in docs)


def _pull_blocks(tool_context: ToolContext, domains: tuple[str, ...]) -> list[str]:
    """Data BigQuery yang SUDAH ditarik di chat ini (jawaban + tabel), untuk laporan dari "data tadi"."""
    from .. import custom_report as cr
    from .. import data_agent
    from .data_tools import PULLS_KEY

    out = []
    for p in tool_context.state.get(PULLS_KEY, []) or []:
        if p.get("domain") in domains:
            out.append(cr.data_block(f"Data yang sudah ditarik di chat — {data_agent.SOURCE_LABELS.get(p['domain'], p['domain'])}"
                                     f" — {p.get('question', '')}", p.get("answer", ""), p.get("tables")))
    return out


def _chart_blocks(tool_context: ToolContext) -> list[str]:
    """Chart insight yang sudah dibuat di chat (judul + angka sorotan) agar laporan bisa memakai ulang."""
    from .. import custom_report as cr
    from .chart_insight_tools import CHARTS_KEY

    charts = tool_context.state.get(CHARTS_KEY, []) or []
    if not charts:
        return []
    rows = [[c.get("judul"), c.get("jenis"), c.get("data_id"), "; ".join(c.get("fakta") or [])] for c in charts[-12:]]
    return [cr.data_block("Chart insight yang sudah dibuat di chat (pakai ulang jenis chart & temuannya bila relevan)",
                          "", [{"columns": ["Headline", "Jenis chart", "Data", "Angka sorotan"], "rows": rows}])]


def _code_result_blocks(tool_context: ToolContext) -> list[str]:
    """Hasil analisis berbasis kode (sandbox) di chat ini: ringkasan output + tabel CSV/XLSX yang dihasilkan."""
    import io

    import pandas as pd

    from .. import custom_report as cr
    from ..code_exec import RESULTS_KEY
    from ..clients import parse_gcs_uri, storage_client

    blocks = []
    for r in (tool_context.state.get(RESULTS_KEY, []) or [])[-8:]:
        tables = []
        for f in r.get("files", []):
            if not f["name"].lower().endswith((".csv", ".xlsx")):
                continue
            try:
                bucket, path = parse_gcs_uri(f["gcs_uri"])
                raw = storage_client().bucket(bucket).blob(path).download_as_bytes()
                df = pd.read_csv(io.BytesIO(raw)) if f["name"].lower().endswith(".csv") else pd.read_excel(io.BytesIO(raw))
                total = len(df)
                df = df.head(200).round(6)
                tables.append({"columns": [f"{f['name']} · {c}" if i == 0 else str(c) for i, c in enumerate(df.columns)],
                               "rows": df.astype(object).where(df.notna(), None).values.tolist(), "total_rows": total})
            except Exception as exc:  # noqa: BLE001
                logger.warning("Output sandbox %s tidak terbaca: %s", f.get("name"), str(exc)[:150])
        blocks.append(cr.data_block(f"Hasil analisis berbasis kode (langkah {r.get('step')}): {r.get('purpose', '')}",
                                    r.get("stdout", ""), tables))
    return blocks


FULL_TABLE_ROWS = 300
FULL_TABLE_CHARS = 60000


def _frame_block(frame) -> str:
    """Isi file (format umum) untuk laporan: utuh bila kecil; bila besar, 100 baris pertama + ringkasan angka."""
    from .. import custom_report as cr

    df = frame.copy()
    for c in df.columns:
        if df[c].dtype.kind == "f":
            df[c] = df[c].round(6)            # angka asli (hanya buang derau float), tanpa pembulatan 2 desimal
    df = df.astype(object).where(df.notna(), None)
    rows = df.values.tolist()
    full = cr.data_block("Data lengkap file (sudah dirapikan kode)", "", [{"columns": [str(c) for c in df.columns],
                                                                         "rows": rows}])
    if len(df) <= FULL_TABLE_ROWS and len(full) <= FULL_TABLE_CHARS:
        return full
    num = frame.select_dtypes("number")
    parts = [cr.data_block(f"Contoh 100 baris pertama dari {len(df)} baris", "",
                           [{"columns": [str(c) for c in df.columns], "rows": rows[:100], "total_rows": len(df)}])]
    if not num.empty:
        desc = num.describe().T.round(4).reset_index()
        parts.append(cr.data_block("Ringkasan angka seluruh baris (dihitung kode)", "",
                                   [{"columns": ["kolom"] + [str(c) for c in desc.columns[1:]],
                                     "rows": desc.astype(object).where(desc.notna(), None).values.tolist()}]))
    return "\n\n".join(parts)


def _reference_images(tool_context: ToolContext, doc_ids: list[str] | None) -> tuple[list, list[str]]:
    """Gambar referensi (doc_ids) -> ([(bytes, mime)], [doc_id yang terpakai]). Kosong bila tidak ada."""
    from .. import vision

    if not doc_ids:
        return [], []
    loaded = vision.payloads(vision.images_for(tool_context.state, doc_ids))
    return [(data, mime) for _, data, mime in loaded], [i for i, _, _ in loaded]


def _render_and_save(tool_context: ToolContext, title: str, body: str, formats: list[str], template_html: str,
                     record: dict, approved_label: str = "", source: str = "") -> dict[str, dict]:
    """Simpan HTML induk (selalu, untuk revisi/approve) + setiap format yang diminta. -> {format: links}."""
    from .. import custom_report as cr

    user = get_user_id(tool_context)
    out = {"html": report_engine.save_output(user, CUSTOM_ID, title,
                                             cr.render_format(title, body, "html", template_html, approved_label),
                                             "html", cr.FORMAT_TYPES["html"], record=record)}
    for fmt in formats:
        if fmt != "html":
            out[fmt] = report_engine.save_output(user, CUSTOM_ID, title,
                                                 cr.render_format(title, body, fmt, template_html, approved_label, source),
                                                 fmt, cr.FORMAT_TYPES[fmt], record=record)
    return out


def _save_custom(tool_context: ToolContext, result: dict, domain: str, request: str, data_text: str, source: str,
                 parent: str = "", extra: str = "", template_uri: str = "", formats: list[str] | None = None,
                 image_ids: list[str] | None = None) -> dict[str, Any]:
    formats = formats or ["html"]
    title = result["title"]
    template_html = _gcs_text(template_uri) if template_uri else ""
    saved = _render_and_save(tool_context, title, result["body"], formats, template_html,
                             {"source": source, "domain": domain, "status": "DRAFT", "parent": parent,
                              "angka_tidak_terverifikasi": result["unverified"]}, source=source)
    links = saved["html"]
    data_uri = links["gcs_uri"].rsplit(".", 1)[0] + ".data.txt"
    _gcs_put(data_uri, data_text)
    extra_uri = ""
    if extra:
        extra_uri = data_uri.replace(".data.txt", ".instruksi.txt")
        _gcs_put(extra_uri, extra)
    reports = list(tool_context.state.get(CUSTOM_KEY, []))
    rid = f"r{len(reports) + 1}"
    reports.append({"report_id": rid, "title": title, "domain": domain, "request": request, "source": source,
                    "html_uri": links["gcs_uri"], "data_uri": data_uri, "status": "DRAFT", "parent": parent,
                    "extra_uri": extra_uri, "template_uri": template_uri, "formats": formats,
                    "image_ids": image_ids or []})
    tool_context.state[CUSTOM_KEY] = reports[-10:]
    msg = ("Laporan custom berstatus DRAFT. Minta user meninjau, lalu ketik 'approve' untuk menerbitkan versi FINAL "
           "atau berikan masukan untuk revisi.")
    if result["unverified"]:
        msg += (" Pemeriksa angka menemukan angka yang tidak cocok dengan data sumber dan sudah diberi catatan di "
                "halaman terakhir: " + ", ".join(result["unverified"][:8]) + ". Sampaikan ini ke user.")
    if [f for f in formats if f != "html"]:
        msg += " Format lain (HTML/PDF/PowerPoint) bisa dibuat kapan saja dengan konversi_laporan_custom."
    return {"status": "ok", "report_id": rid, "report_title": title, "file": {f: saved[f]["url"] for f in formats},
            "status_laporan": "DRAFT",
            "angka_tidak_terverifikasi": result["unverified"], "penjelasan_model": result.get("explanation", ""),
            "message": msg}


def _gather_source(tool_context: ToolContext, request: str, src: str, data_questions: list[str] | None = None,
                   file_id: str = "", period: str = "") -> dict[str, Any]:
    """Bahan laporan dari satu sumber -> {"status": "ok", "data_text", "domain", "label"} atau dict status lain
    (needs_input / invalid / error / needs_authorization) yang langsung dikembalikan ke model."""
    from .. import custom_report as cr
    from .. import data_agent
    from .data_tools import pull

    combined = src in ("retail_planogram", "retail+planogram", "planogram+retail", "gabungan", "retailxplanogram",
                       "retail×planogram", "battlefield")
    if "sellout" in src.replace("-", "").replace("sellingout", "sellout") and any(x in src for x in ("+", "×", "gabung")):
        return {"status": "invalid", "message": "Data Sell-out berdiri sendiri dan saat ini tidak digabung dengan sumber "
                                                "lain. Tawarkan laporan Sell-out terpisah."}
    if src in ("industri+retail", "retail+industri", "industri+planogram", "planogram+industri"):
        return {"status": "invalid", "message": "Gabungan sumber hanya bisa Retail × Planogram. Data Industri tidak "
                                                "punya kunci produk yang sama dengan Retail/Planogram."}
    if combined:
        blocks, errors = _pull_blocks(tool_context, ("retail", "planogram", "retail_planogram")), []
        have = bool(blocks)
        for dom in ("retail", "planogram"):
            for q in (data_questions or ([] if have else [request]))[:3]:
                res = pull(q, tool_context, dom)
                if res.get("status") == "needs_authorization":
                    return res
                if res.get("status") != "ok":
                    errors.append(f"{dom}: {res.get('message', 'gagal')}")
                    continue
                blocks.append(cr.data_block(f"Hasil {data_agent.SOURCE_LABELS[dom]} — {q}", res["answer"], res["tables"]))
            blocks += _insight_blocks(tool_context, dom)
        blocks += _insight_blocks(tool_context, "retail_planogram")
        ds, err = battlefield_dataset(tool_context, period)
        if ds:
            blocks.append(cr.battlefield_block(ds))
        elif err:
            errors.append(f"analisis silang: {err}")
        if not blocks:
            return {"status": "error", "message": "Data tidak bisa diambil: " + "; ".join(errors)[:300]}
        data_text, domain = "\n\n".join(blocks), "retail_planogram"
        label = "Survey Response Report Retail × Planogram Marketing Intelligence (VM_PLANOGRAM)"
    elif src in ("dokumen", "document", "doc", "txt", "pdf", "teks"):
        data_text, label = _document_data_text(tool_context, file_id.strip())
        if not data_text:
            return {"status": "needs_input", "message": ("Belum ada dokumen berisi hasil analisis yang bisa dibaca di chat ini. "
                                                        "Minta user mengunggah dokumennya (TXT, PDF, Word, dll.).")}
        domain = "umum"
    elif src in ("file", "upload", "unggahan", "csv", "excel"):
        data_text, kind, label = _file_data_text(tool_context, file_id.strip())
        if not data_text:
            return {"status": "needs_input",
                    "message": ("Belum ada file CSV/Excel atau hasil analisis yang bisa dipakai. Minta user mengunggah file "
                                "atau menganalisisnya dulu.") if not label else
                               ("Format file tidak dikenali sehingga belum ada angka untuk laporan. Minta user menganalisis "
                                "file dulu (mis. cross-tab) atau menyimpan hasilnya sebagai insight.")}
        domain = kind if kind in ("retail", "industri", "planogram", "sellout") else "umum"
    else:
        domain = data_agent.normalize_domain(src)
        blocks, errors = _pull_blocks(tool_context, (domain,)), []
        fresh = data_questions or ([] if blocks else [request])       # data sudah ditarik -> tidak menarik ulang
        for q in fresh[:3]:
            res = pull(q, tool_context, domain)
            if res.get("status") == "needs_authorization":
                return res
            if res.get("status") != "ok":
                errors.append(res.get("message", "gagal"))
                continue
            blocks.append(cr.data_block(f"Hasil {data_agent.SOURCE_LABELS[domain]} — {q}", res["answer"], res["tables"]))
        blocks += _insight_blocks(tool_context, domain)
        blocks += _chart_blocks(tool_context)
        blocks = list(dict.fromkeys(blocks))
        if not blocks:
            return {"status": "error", "message": "Data tidak bisa diambil dari Data Agent: " + "; ".join(errors)[:300]}
        data_text = "\n\n".join(blocks)
        label = data_agent.SOURCE_LABELS[domain]
    return {"status": "ok", "data_text": data_text, "domain": domain, "label": label}


def generate_custom_report(request: str, source: str, tool_context: ToolContext,
                           data_questions: list[str] | None = None, file_id: str = "",
                           instruction_doc_id: str = "", period: str = "", output_format: str = "",
                           gambar_referensi: list[str] | None = None) -> dict[str, Any]:
    """Membuat laporan CUSTOM (HTML, gaya design system PTPL) yang disusun model utama sesuai permintaan user,
    memakai prompt laporan MIR (Retail Only / Industry Only / Planogram). Status awal DRAFT.

    Data diambil lebih dulu: dari Data Agent BigQuery (source retail/industri/planogram) atau dari file unggahan
    (source "file"). Angka di laporan diperiksa otomatis terhadap data tersebut.

    Args:
        request: Permintaan laporan user selengkap mungkin (fokus produk/segmen/wilayah/periode, audiens).
        source: "retail", "industri", "planogram", "sellout" (Selling Out Intelligence), "retail_planogram" (gabungan
            Retail × Planogram), "file" (data
            CSV/Excel), atau "dokumen" (TXT/PDF/Word berisi HASIL ANALISIS yang dibawa user, mis. dari chat lain).
            Gabungan hanya Retail × Planogram; Industri tidak bisa digabung.
        data_questions: 1-3 pertanyaan data untuk Data Agent yang bersama-sama mencakup permintaan (opsional;
            default: request). Untuk "retail_planogram" pertanyaan dikirim ke kedua Data Agent. Abaikan jika "file".
        file_id: ID file (mis. "f1") jika source "file", atau ID dokumen (mis. "d1") jika source "dokumen";
            kosongkan untuk file/dokumen terakhir.
        instruction_doc_id: ID dokumen unggahan (mis. "d1") berisi prompt/template/arahan laporan dari user (opsional).
        period: Kuartal utama untuk analisis silang Retail × Planogram (opsional, mis. "2026-Q3").
        output_format: "html", "pdf", "pptx", atau gabungan (mis. "pdf,pptx"). Kosongkan jika user belum memilih —
            tool akan meminta Anda menanyakannya.
        gambar_referensi: ID gambar unggahan (mis. ["d2", "d3"]) yang menjadi contoh bentuk laporan (tata letak,
            pengelompokan, simbol). Penulis laporan melihat gambar ini; angka tetap dari data.
    """
    from .. import custom_report as cr

    if not request.strip():
        return {"status": "needs_input", "message": "Tanyakan ke user isi laporan yang diinginkan (fokus, periode, audiens)."}
    src = source.strip().lower().replace(" ", "")
    if "sellout" in src.replace("-", "").replace("sellingout", "sellout") and is_rfm_request(request):
        return {"status": "redirect", "tool": "analisis_rfm",
                "message": ("Laporan RFM outlet sell-out TIDAK dibuat dengan laporan custom (data tanya-jawab terlalu "
                            "ringkas, bagian laporan jadi n/a). Panggil analisis_rfm SATU KALI: region='semua' untuk "
                            "nasional + semua Sales Region, daftar mis. 'SR2, SR3' untuk beberapa region, atau satu "
                            "region; hasilnya laporan HTML 8 section + Excel register (dihitung kode) + halaman paket.")}
    formats = cr.parse_formats(output_format)
    if not formats:
        return {"status": "needs_input", "available_formats": ["html", "pdf", "pptx"],
                "message": ("Tanyakan ke user format laporan yang diinginkan (boleh lebih dari satu): HTML (interaktif, "
                            "grafik bisa disorot), PDF (siap cetak/kirim), atau PowerPoint (siap presentasi).")}
    got = _gather_source(tool_context, request, src, data_questions, file_id, period)
    if got.get("status") != "ok":
        return got
    data_text, domain, label = got["data_text"], got["domain"], got["label"]
    extra, template_uri, template_html = "", "", ""
    if instruction_doc_id.strip():
        from .doc_tools import DOCS_KEY, document_instructions

        doc = next((d for d in tool_context.state.get(DOCS_KEY, []) if d["doc_id"] == instruction_doc_id.strip()), None)
        if doc and doc.get("jenis") == "HTML":
            template_uri = doc["uri"]                       # template desain: laporan dibangun di dalam template ini
            template_html = _gcs_text(template_uri)
            if not cr.template_parts(template_html):
                template_uri, template_html = "", ""
        if not template_html:
            extra = document_instructions(instruction_doc_id.strip(), tool_context.state)
            if not extra:
                return {"status": "error", "message": f"Dokumen {instruction_doc_id} tidak ada atau tidak bisa dibaca."}
    images, image_ids = _reference_images(tool_context, gambar_referensi)
    result = cr.generate(domain, request, data_text, extra_instructions=extra, template_html=template_html,
                         images=images)
    if result["status"] == "no_data":
        return {"status": "error", "message": "Data dari sumber tidak berisi angka yang bisa dipakai untuk laporan. "
                                              + result["message"][:200]}
    return _save_custom(tool_context, result, domain, request, data_text, label, extra=extra, template_uri=template_uri,
                        formats=formats, image_ids=image_ids)


def _find_report(tool_context: ToolContext, report_id: str) -> dict | None:
    reports = tool_context.state.get(CUSTOM_KEY, [])
    if report_id:
        return next((r for r in reports if r["report_id"] == report_id), None)
    return reports[-1] if reports else None


def revise_custom_report(feedback: str, tool_context: ToolContext, report_id: str = "",
                         gambar_referensi: list[str] | None = None) -> dict[str, Any]:
    """Menulis ulang laporan CUSTOM dengan masukan user (data sama, status kembali DRAFT).

    Args:
        feedback: Masukan revisi dari user, persis seperti yang diminta (termasuk keterangan simbol/aturan bila ada).
        report_id: ID laporan (mis. "r1"); kosongkan untuk laporan custom terakhir.
        gambar_referensi: ID gambar unggahan yang menjadi contoh bentuk revisi (mis. ["d2", "d3"]). Kosongkan untuk
            tetap memakai gambar referensi laporan sebelumnya (bila ada).
    """
    from .. import custom_report as cr

    rec = _find_report(tool_context, report_id.strip())
    if not rec:
        return {"status": "error", "message": "Belum ada laporan custom di chat ini untuk direvisi."}
    html_doc = _gcs_text(rec["html_uri"])
    template_html = _gcs_text(rec["template_uri"]) if rec.get("template_uri") else ""
    body = cr.parse_output("```html\n" + html_doc + "\n```", template_mode=bool(template_html))["body"]
    data_text = _gcs_text(rec["data_uri"])
    extra = _gcs_text(rec["extra_uri"]) if rec.get("extra_uri") else ""
    images, image_ids = _reference_images(tool_context, gambar_referensi or rec.get("image_ids"))
    result = cr.generate(rec["domain"], rec["request"], data_text, previous_body=body, feedback=feedback,
                         extra_instructions=extra, template_html=template_html, images=images)
    if result["status"] != "ok":
        return {"status": "error", "message": result.get("message", "Revisi gagal dibuat.")}
    return _save_custom(tool_context, result, rec["domain"], rec["request"], data_text, rec["source"],
                        parent=rec["report_id"], extra=extra, template_uri=rec.get("template_uri", ""),
                        image_ids=image_ids,
                        formats=rec.get("formats") or ["html"])


def _report_body(rec: dict) -> tuple[str, str]:
    """(isi body, template_html) dari HTML induk laporan custom yang tersimpan."""
    from .. import custom_report as cr

    template_html = _gcs_text(rec["template_uri"]) if rec.get("template_uri") else ""
    doc = _gcs_text(rec["html_uri"])
    body = cr.parse_output("```html\n" + doc + "\n```", template_mode=bool(template_html))["body"]
    return body, template_html


def approve_report(tool_context: ToolContext, report_id: str = "") -> dict[str, Any]:
    """Menyetujui laporan CUSTOM: label DRAFT diganti "FINAL · Disetujui <user> · <tanggal>" dan file FINAL diterbitkan
    dalam semua format yang dipilih user (HTML/PDF/PowerPoint).

    Panggil HANYA jika user secara eksplisit menyetujui (mis. "approve", "setuju", "ok final").

    Args:
        report_id: ID laporan (mis. "r2"); kosongkan untuk laporan custom terakhir.
    """
    from .. import custom_report as cr

    rec = _find_report(tool_context, report_id.strip())
    if not rec:
        return {"status": "error", "message": "Belum ada laporan custom di chat ini untuk disetujui."}
    if rec["status"] == "FINAL":
        return {"status": "ok", "report_title": rec["title"], "file": rec.get("final_files") or {"html": rec.get("final_url")},
                "message": "Laporan ini sudah FINAL."}
    user = get_user_id(tool_context)
    label = cr.approved_label(user)
    body, template_html = _report_body(rec)
    title = f"{rec['title']} (FINAL)"
    formats = rec.get("formats") or ["html"]
    saved = _render_and_save(tool_context, title, body, formats, template_html,
                             {"source": rec["source"], "domain": rec["domain"], "status": "FINAL", "approved_by": user,
                              "draft": rec["html_uri"]}, approved_label=label, source=rec.get("source", ""))
    files = {f: saved[f]["url"] for f in formats}
    reports = list(tool_context.state.get(CUSTOM_KEY, []))
    for r in reports:
        if r["report_id"] == rec["report_id"]:
            r.update(status="FINAL", final_url=saved["html"]["url"], final_html_uri=saved["html"]["gcs_uri"],
                     final_files=files)
    tool_context.state[CUSTOM_KEY] = reports
    return {"status": "ok", "report_id": rec["report_id"], "report_title": title, "file": files,
            "status_laporan": "FINAL", "message": f"Laporan disetujui ({label})."}


def konversi_laporan_custom(output_format: str, tool_context: ToolContext, report_id: str = "") -> dict[str, Any]:
    """Membuat laporan CUSTOM yang sudah ada dalam format lain: HTML, PDF, atau PowerPoint (bisa beberapa sekaligus).

    Isi laporan tidak ditulis ulang; status DRAFT/FINAL mengikuti laporan aslinya.

    Args:
        output_format: "html", "pdf", "pptx", atau gabungan (mis. "pdf,pptx").
        report_id: ID laporan (mis. "r2"); kosongkan untuk laporan custom terakhir.
    """
    from .. import custom_report as cr

    formats = cr.parse_formats(output_format)
    if not formats:
        return {"status": "needs_input", "available_formats": ["html", "pdf", "pptx"],
                "message": "Tanyakan format yang diinginkan: HTML, PDF, atau PowerPoint."}
    rec = _find_report(tool_context, report_id.strip())
    if not rec:
        return {"status": "error", "message": "Belum ada laporan custom di chat ini."}
    final = rec["status"] == "FINAL"
    body, template_html = _report_body(rec if not final else {**rec, "html_uri": rec.get("final_html_uri") or rec["html_uri"]})
    label = cr.approved_label(get_user_id(tool_context)) if final else ""
    title = rec["title"] + (" (FINAL)" if final else "")
    user = get_user_id(tool_context)
    files = {}
    for fmt in formats:
        links = report_engine.save_output(user, CUSTOM_ID, title,
                                          cr.render_format(title, body, fmt, template_html, label, rec.get("source", "")),
                                          fmt, cr.FORMAT_TYPES[fmt],
                                          record={"source": rec["source"], "status": rec["status"], "konversi_dari": rec["html_uri"]})
        files[fmt] = links["url"]
    note = (" PDF/PowerPoint dari laporan bertemplate desain user disusun ulang bergaya PTPL (isi sama, tampilan tidak "
            "identik dengan template)." if template_html and set(formats) - {"html"} else "")
    return {"status": "ok", "report_id": rec["report_id"], "report_title": title, "file": files,
            "status_laporan": rec["status"], "message": "Berikan link file ke user." + note}


generate_planogram_report = _logged(_budget(heavy_turn("Laporan Planogram")(generate_planogram_report)))
preview_planogram_report = _logged(preview_planogram_report)
generate_battlefield_report = _logged(_budget(heavy_turn("Competitive Battlefield")(generate_battlefield_report)))
preview_battlefield_report = _logged(preview_battlefield_report)
generate_custom_report = _logged(_budget(heavy_turn("laporan custom")(generate_custom_report)))
revise_custom_report = _logged(_budget(heavy_turn("revisi laporan custom")(revise_custom_report)))
approve_report = _logged(approve_report)
konversi_laporan_custom = _logged(konversi_laporan_custom)
from .batch_tools import buat_laporan_sekaligus as _batch  # noqa: E402

buat_laporan_sekaligus = _logged(_budget(_batch))
REPORT_TOOLS = [list_report_options, generate_price_dashboard, preview_price_dashboard, generate_industry_report,
                preview_industry_report, generate_planogram_report, preview_planogram_report,
                generate_battlefield_report, preview_battlefield_report, generate_custom_report,
                revise_custom_report, approve_report, konversi_laporan_custom, buat_laporan_sekaligus, *RFM_TOOLS,
                *VISUAL_TOOLS]
