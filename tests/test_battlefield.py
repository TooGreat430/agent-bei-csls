"""Uji analisis silang Retail × Planogram (Competitive Battlefield): klasifikasi, perhitungan, dan template."""
import io
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import _stubs  # noqa: E402

_stubs.install()

import pandas as pd  # noqa: E402

from library_agent import battlefield_data as bd  # noqa: E402
from library_agent import battlefield_report as br  # noqa: E402
from library_agent import custom_report as cr  # noqa: E402
from library_agent import data_engine as de  # noqa: E402
from library_agent import planogram_data as pdm  # noqa: E402
from library_agent import ptpl_design, sample_planogram, sample_retail  # noqa: E402
from test_planogram import TINY  # noqa: E402

PA, PB = pdm.parse_period("2026-Q3"), pdm.parse_period("2026-Q2")


def retail_row(brand, hj, marg, date="2026-08-20", kimap="K1", qnr=None):
    return {"SURVEY_DATE": date, "SALES_REGION_CUSTOMER": 5, "QNR": qnr or f"{brand} PRODUK 0.8 LITER",
            "SEGMENT": "MCO", "HARGA_TEBUS": hj - marg, "HARGA_JUAL": hj, "HTO": hj - marg, "HET": hj, "USED_FOR": "Automatic",
            "VISCOSITY": "10W-30", "BRAND": brand, "CONTENT": 0.8, "KIMAP": kimap, "OUTLIER_HTO": "DATA USE",
            "OUTLIER_HET": "DATA USE", "MARGIN_SURVEY": marg, "AVAILABILITY": "1", "DT_PR": date}


class ClassifyTest(unittest.TestCase):
    def test_rules(self):
        self.assertEqual(bd.classify(True, True, True), "Pemenang Kompetitif")
        self.assertEqual(bd.classify(True, None, True), "Pemenang Kompetitif")
        self.assertEqual(bd.classify(True, False, True), "Gap Ekonomi")
        self.assertEqual(bd.classify(True, True, False), "Gap Eksekusi")
        self.assertEqual(bd.classify(True, False, False), "Gap Ekonomi + Eksekusi")
        self.assertEqual(bd.classify(False, True, True), "Gap Harga")
        self.assertEqual(bd.classify(False, True, False), "Double Jeopardy")
        self.assertEqual(bd.classify(None, True, True), "Data harga belum tersedia")

    def test_threat_types(self):
        self.assertEqual(bd._threat(5, 0.1), "TRUE THREAT")
        self.assertEqual(bd._threat(5, -0.1), "DISTRIBUTION THREAT")
        self.assertEqual(bd._threat(-5, -0.1), "CONVERSION WINDOW")
        self.assertEqual(bd._threat(-5, 0.1), "MONITOR")


class TinyDatasetTest(unittest.TestCase):
    def setUp(self):
        prep, _ = de.prepare(TINY, "planogram")
        plan = pdm.to_rows(prep, PA, PB)
        retail = pd.DataFrame([retail_row("PERTAMINA", 40000, 6000), retail_row("PERTAMINA", 40000, 6000),
                               retail_row("AHM", 44000, 5000), retail_row("AHM", 44000, 5000),
                               retail_row("PERTAMINA", 42000, 6000, "2026-05-20"), retail_row("AHM", 44000, 5000, "2026-05-20")])
        rprep, _ = de.prepare(retail, "retail")
        self.ds = bd.build_dataset(plan, bd.retail_rows_from_frame(rprep, PA, PB), PA, PB, 70, min_price_n=1)

    def test_pair_numbers(self):
        p = self.ds["pairs"][0]
        self.assertEqual((p["kimap"], p["h2h"], p["out_ptpl"], p["out_comp"]), ("K1", "AHM", 2, 2))
        self.assertEqual(p["hj_ptpl"], 50000)                  # 40.000 / 0,8 L
        self.assertEqual(p["hj_comp"], 55000)
        self.assertEqual(p["price_adv"], 9.1)                  # (55.000 − 50.000) / 55.000
        self.assertEqual(p["eco_gap"], 1250)                   # (6.000 − 5.000) / 0,8
        self.assertEqual((p["ratio"], p["av_gap"]), (100.0, 1.0))
        self.assertEqual(p["status"], "Pemenang Kompetitif")
        self.assertEqual(p["price_adv_b"], 4.5)                # Q2: (55.000 − 52.500) / 55.000
        self.assertEqual(p["price_adv_delta"], 4.6)

    def test_categories(self):
        c = self.ds["categories"][0]
        self.assertEqual((c["label"], c["exposure"], c["ptpl_carry"], c["white_space"]), ("MCO Automatic 10W-30", 4, 2, False))

    def test_missing_price(self):
        prep, _ = de.prepare(TINY, "planogram")
        ds = bd.build_dataset(pdm.to_rows(prep, PA, PB), pd.DataFrame(columns=bd.PRICE_COLS), PA, PB)
        self.assertEqual(ds["pairs"][0]["status"], "Data harga belum tersedia")
        self.assertFalse(ds["has_price"])


class SampleTemplateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        prep, _ = de.prepare(sample_planogram.rows(), "planogram")
        rprep, _ = de.prepare(sample_retail.rows(), "retail")
        cls.ds = bd.build_dataset(pdm.to_rows(prep, PA, PB), bd.retail_rows_from_frame(rprep, PA, PB), PA, PB)
        cls.pages = br.build_pages(cls.ds, br.fallback_narrative(cls.ds))

    def test_variety_and_white_space(self):
        found = {s for s, n in self.ds["status_counts"].items() if n}
        self.assertGreaterEqual(len(found), 3)
        self.assertTrue(self.ds["white_space"])
        self.assertTrue(self.ds["threats"])

    def test_pages(self):
        """Struktur V7: cover, kerangka, 3 divider audiens, halaman per segmen, closing."""
        kick = " ".join(p.get("kicker", "") for p in self.pages)
        for part in ("P02", "P03A", "P03B", "P03C", "P03D", "P03E", "P04", "P05", "P06A", "P06B", "P07", "P08", "P09",
                     "P10", "P11", "P12", "P13", "P14", "STAKEHOLDER REVIEW · 03"):
            self.assertIn(part, kick)
        self.assertEqual(self.pages[0]["layout"], "cover")
        self.assertEqual(self.pages[-1]["layout"], "closing")
        self.assertEqual(sum(p.get("layout") == "divider" for p in self.pages), 3)
        self.assertTrue(all(not p.get("draft") for p in self.pages))

    def test_p14_data_lineage(self):
        """Master prompt MIR §2/§12: P14 memuat pemetaan sumber data & rumus, termasuk periode baseline."""
        txt = " ".join(str(p) for p in self.pages if "P14" in p.get("kicker", ""))
        for part in ("Sumber data & metodologi", "Dinamika pasar", "Kepentingan SO", "Indeks prioritas",
                     "bukan market share", str(self.ds["period"]["b"])):
            self.assertIn(part, txt)

    def test_p13_momentum_diagnoses(self):
        """Master prompt §9: action matrix juga memuat True Threat & Conversion Window."""
        txt = str(next(p for p in self.pages if "P13" in p.get("kicker", "")))
        self.assertIn("True Threat", txt)
        self.assertIn("Conversion Window", txt)

    def test_battlefield_prompt_rules_shared(self):
        """Aturan lampiran V7 / 'Q4 vs Q1' / 'lanjutkan' ada di agent data, laporan, dan file."""
        from library_agent import prompts

        for name in ("DATA_INSTRUCTION", "REPORT_INSTRUCTION", "FILE_INSTRUCTION"):
            text = getattr(prompts, name)
            self.assertNotIn("__BATTLEFIELD_RULES__", text)
            self.assertIn('compare_period="<tahun>-Q1"', text)
            self.assertIn("lanjutkan / lengkapi", text)
            self.assertIn("contoh_html=<doc_id contoh>", text)       # contoh HTML user diikuti (flex)
            self.assertIn("master_prompt=<doc_id>", text)
            self.assertNotIn("JANGAN memakai angka\n    dari lampiran", text)
        self.assertIn("PENGECUALIAN BATTLEFIELD", prompts.FILE_INSTRUCTION)

    def test_priorities_and_leaders(self):
        pr = self.ds["priorities"]
        self.assertTrue(pr)
        self.assertEqual([x["priority"] for x in pr], sorted((x["priority"] for x in pr), reverse=True))
        for x in pr:
            self.assertIn(x["band"], ("P1", "P2", "P3", "P4"))
            self.assertTrue(0 <= x["priority"] <= 100)
        self.assertEqual(pr[0]["band"], "P1")  # dinormalisasi ke maksimum
        self.assertTrue(self.ds["cat_leaders"])
        self.assertTrue(self.ds["regional_priorities"])
        self.assertIn("prioritas_kategori", bd.compact(self.ds))

    def test_highlight_products_price_from_survey(self):
        hl = br.highlight_products(self.ds)
        self.assertTrue(1 <= len(hl) <= 3)
        self.assertEqual(len({(h["brand"], h["series"]) for h in hl}), len(hl))
        for h in hl:
            if h["price"]:  # harga kartu = harga/L survei untuk produk yang sama (dihitung kode)
                self.assertGreater(h["price"]["hj"], 0)

    def test_product_photo_follows_highlight(self):
        from PIL import Image

        from library_agent import product_images as pi

        buf = io.BytesIO()
        Image.new("RGB", (60, 90), (200, 60, 60)).save(buf, "PNG")
        h = br.highlight_products(self.ds)[0]
        pages = br.build_pages(self.ds, br.fallback_narrative(self.ds), images={pi.key(h["brand"], h["series"]): buf.getvalue()})
        blocks = [b for p in pages for b in p.get("blocks", []) if b.get("type") == "products"]
        self.assertEqual(len(blocks), 1)
        items = blocks[0]["items"]
        self.assertIsNotNone(items[0]["image"])
        self.assertTrue(all(i["image"] is None for i in items[1:]))
        html = ptpl_design.render_html(pages, "Uji").decode()
        self.assertIn("data:image/png;base64,", html)
        self.assertIn(ptpl_design.NO_PHOTO, html)
        self.assertTrue(ptpl_design.render_pdf(pages, "Uji").startswith(b"%PDF"))
        self.assertTrue(ptpl_design.render_pptx(pages, "Uji"))

    def test_load_images_never_raises(self):
        from unittest import mock

        with mock.patch("library_agent.product_images.lookup", side_effect=RuntimeError("bucket")):
            self.assertEqual(br.load_images(self.ds), ({}, []))
        h = br.highlight_products(self.ds)[0]
        from library_agent import product_images as pi

        k = pi.key(h["brand"], h["series"])
        with mock.patch("library_agent.product_images.lookup", return_value=(None, "")) as lk:
            images, info = br.load_images(self.ds, {k: b"foto-user"})
        self.assertEqual(images[k], (b"foto-user", pi.SRC_CHAT))  # unggahan user diutamakan
        self.assertEqual(lk.call_count, len(info) - 1)
        self.assertTrue(all(i["foto"] == "belum tersedia" for i in info[1:]))

    def test_chat_upload_photo_used_and_saved(self):
        from types import SimpleNamespace as NS
        from unittest import mock

        from library_agent.tools import report_tools as rt

        h = br.highlight_products(self.ds)[0]
        spec = f"{h['brand']} {h['series']}=d3; Yamalube Silver=d4"
        with mock.patch("library_agent.vision.images_for", side_effect=lambda st, ids: [{"doc_id": ids[0]}]), \
                mock.patch("library_agent.vision.payloads", side_effect=lambda docs: [(docs[0]["doc_id"], b"J", "image/jpeg")]), \
                mock.patch("library_agent.product_images.save", side_effect=RuntimeError("izin")) as save:
            uploads, note = rt._chat_product_photos(NS(state={}), self.ds, spec)
        from library_agent import product_images as pi

        self.assertEqual(uploads, {pi.key(h["brand"], h["series"]): b"J"})
        save.assert_called_once()           # gagal simpan ke pustaka tidak menggagalkan laporan
        self.assertIn("Yamalube Silver", note)  # bukan produk sorotan -> dijelaskan, bukan error
        self.assertEqual(rt._chat_product_photos(NS(state={}), self.ds, ""), ({}, ""))

    def test_paged_long_table(self):
        rows = [{"cells": [{"t": str(i)}, {"t": "x"}]} for i in range(60)]
        pages = br._paged({"kicker": "PX", "title": "T"}, [], [("S", "", ["a", "b"], [1, 1], rows)], [], max_rows=26)
        self.assertEqual(len(pages), 2)  # halaman diisi penuh (±38 baris), bukan dipotong per 26 baris
        self.assertIn("LANJUTAN", pages[1]["kicker"])
        n = sum(len(b["rows"]) for p in pages for b in p["blocks"] if b.get("type") == "table")
        self.assertEqual(n, 60)  # tidak ada baris yang hilang
        for p in pages:
            self.assertLessEqual(sum(br._est(b) for b in p["blocks"]), br.BODY_PT)

    def test_paged_fills_page_before_continuing(self):
        """Kasus P03D (16 kategori + kartu formula + 4 kartu aksi) muat dalam 1 halaman; lanjutan hanya bila penuh."""
        cols = ["Segmen", "Usage", "Kategori", "Indeks", "Bacaan strategis", "Bukti"]
        rows = [{"cells": ["PCO", "Gasoline", "10W-40", "72", "Perbaiki margin/program outlet sebelum mendorong "
                           "penempatan", "4/4"]} for _ in range(16)]
        head = [br._cards_raw([{"tone": "ib", "label": "FORMULA", "title": "Indeks", "body": "x" * 300}])]
        tail = [{"type": "grid", "cols": "g4", "children": [[br._cards_raw([{"title": "a", "body": "y" * 150}])]] * 4},
                {"type": "note", "text": "catatan"}]
        pages = br._paged({"kicker": "P03D", "title": "T"}, head, [("Indeks", "", cols, [1, 1, 1, 1, 3, 1], rows)], tail)
        self.assertEqual(len(pages), 1)
        many = br._paged({"kicker": "P03D", "title": "T"}, head, [("Indeks", "", cols, [1, 1, 1, 1, 3, 1], rows * 4)], tail)
        self.assertGreater(len(many), 1)
        for p in many:
            self.assertLessEqual(sum(br._est(b) for b in p["blocks"]), br.BODY_PT)
        self.assertEqual(sum(len(b["rows"]) for p in many for b in p["blocks"] if b.get("type") == "table"), 64)

    def test_fallback_grounded(self):
        _, dropped = br.clean_narrative(br.fallback_narrative(self.ds), bd.dataset_numbers(self.ds), br.CARD_KEYS)
        self.assertEqual(dropped, 0)

    def test_render_all_formats(self):
        from pptx import Presentation

        html = ptpl_design.render_html(self.pages, "Uji").decode()
        n = len(self.pages)
        self.assertEqual(html.count('<section class="page'), n)
        # Tema V7 (warna, cover terang, tanpa logo) + label footer permintaan klien.
        self.assertIn('id="tema-v7"', html)
        self.assertIn("cover-page", html)
        self.assertIn("GE MIR-PTPL Analysis", html)
        self.assertNotIn("RETAIL × PLANOGRAM", html)
        self.assertEqual(ptpl_design.NAVY, "#0C1E3C")  # tema dikembalikan setelah render
        self.assertTrue(ptpl_design.render_pdf(self.pages, "Uji").startswith(b"%PDF"))
        self.assertEqual(len(Presentation(io.BytesIO(ptpl_design.render_pptx(self.pages, "Uji"))).slides), n)

    def test_footer_label(self):
        self.assertEqual(br.footer_text("Q3 2026"),
                         "Marketing Intelligence & Research — PTPL 2026   |   GE MIR-PTPL Analysis")
        self.assertTrue(all(p.get("theme") == "v7" and "GE MIR-PTPL Analysis" in p["footer"] for p in self.pages))

    def test_other_reports_keep_ptpl_theme(self):
        pages = [{"type": "cover", "title": "Uji"}, {"type": "content", "title": "Isi", "blocks": []}]
        html = ptpl_design.render_html(pages, "Uji").decode()
        self.assertNotIn('id="tema-v7"', html)
        self.assertIn(ptpl_design.COMPANY_FOOTER, html)

    def test_custom_input_block(self):
        block = cr.battlefield_block(self.ds)
        self.assertIn("Analisis silang Retail × Planogram (dihitung kode)", block)
        self.assertIn("Keunggulan harga %", block)
        pool = cr.number_pool(block)
        p = self.ds["pairs"][0]
        self.assertTrue(any(abs(n - p["out_ptpl"]) < 0.01 for n in pool))


class V7DimensionsTest(unittest.TestCase):
    """P03D: KLine CAGR (statis) + SO Mix (sell-out) + 3 risiko survei; bukti x/5; tanpa proksi."""

    @classmethod
    def setUpClass(cls):
        from library_agent import battlefield_dims as bdim

        cls.bdim = bdim
        prep, _ = de.prepare(sample_planogram.rows(), "planogram")
        rprep, _ = de.prepare(sample_retail.rows(), "retail")
        cls.plan = pdm.to_rows(prep, PA, PB)
        cls.price = bd.retail_rows_from_frame(rprep, PA, PB)
        cls.so = bd.sample_so_mix(cls.plan)
        cls.ds = bd.build_dataset(cls.plan, cls.price, PA, PB, so_mix=cls.so)
        cls.ds_noso = bd.build_dataset(cls.plan, cls.price, PA, PB)

    def test_kline_table_matches_mir_excel(self):
        k = self.bdim.KLINE_CAGR
        self.assertEqual(len(k), 17)
        self.assertEqual(k[("PCO", "GASOLINE", "0W-20")], 23.3)
        self.assertEqual(k[("PCO", "GASOLINE", "40")], -18.7)
        self.assertEqual(k[("MCO", "MANUAL", "5W-30")], 15.3)
        self.assertIsNone(k[("MCO", "MANUAL", "2T")])
        # Indeks Dinamika Excel: |CAGR| / 23,3 x 100
        for (key, cagr), want in zip([(("MCO", "MANUAL", "5W-30"), 15.3), (("PCO", "GASOLINE", "40"), -18.7),
                                      (("MCO", "AUTOMATIC", "20W-40"), -2.0)], (66, 80, 9)):
            self.assertEqual(round(abs(cagr) / self.bdim.kline_max_abs() * 100), want)
        self.assertEqual(self.bdim.kline("MCO", "Manual", "2T")["gap"], "KLine 4T tidak relevan untuk 2T")
        self.assertEqual(self.bdim.kline("MCO", "MATIC", "10w30")["cagr"], 3.0)
        self.assertEqual(self.bdim.kline("PCO", "GASOLINE", "SAE 40")["horizon"], "KLine 2025–2030")

    def test_norm_and_shares(self):
        nv = self.bdim.norm_visc
        self.assertEqual([nv("10W40"), nv("sae 40"), nv("40.0"), nv("2-T"), nv("0w-20")],
                         ["10W-40", "40", "40", "2T", "0W-20"])
        sh = self.bdim.shares_from_rows([
            {"segment": "PCO", "usage": "Gasoline", "viscosity": "10W40", "kl": 30},
            {"segment": "PCO", "usage": "GASOLINE", "viscosity": "SAE 40", "kl": 70},
            {"segment": "MCO", "usage": "MATIC", "viscosity": "10W-30", "kl": 5},
            {"segment": "MCO", "usage": "MATIC", "viscosity": "", "kl": 9},
            {"segment": "MCO", "usage": "MATIC", "viscosity": "10W-40", "kl": -1}])
        self.assertAlmostEqual(sh[("PCO", "GASOLINE", "10W-40")], 30.0)
        self.assertAlmostEqual(sh[("PCO", "GASOLINE", "40")], 70.0)
        self.assertAlmostEqual(sh[("MCO", "AUTOMATIC", "10W-30")], 100.0)

    def test_priorities_five_dimensions(self):
        pr = self.ds["priorities"]
        self.assertTrue(pr)
        self.assertTrue(self.ds["so_mix"]["available"])
        for r in pr:
            self.assertEqual(r["coverage_max"], 5)
            dims = [r[f"idx_{d}"] for d in bd.DIMS]
            self.assertEqual(r["coverage"], sum(v is not None for v in dims))
            if r["kline_cagr"] is not None:
                self.assertEqual(r["idx_dyn"], round(abs(r["kline_cagr"]) / self.bdim.kline_max_abs() * 100))
            else:
                self.assertIsNone(r["idx_dyn"])  # tanpa proksi
                self.assertIn("KLine", r["evidence_gap"])
            self.assertTrue(0 <= r["priority"] <= 100)
        strong = [r for r in pr if r["coverage"] >= 4]
        if strong:
            self.assertEqual(max(r["priority"] for r in strong), 100)
        so_rows = [r for r in pr if r["so_mix"] is not None]
        self.assertTrue(so_rows)
        self.assertEqual(max(r["idx_so"] for r in so_rows), 100)

    def test_without_so_no_error_and_lower_evidence(self):
        pr = self.ds_noso["priorities"]
        self.assertFalse(self.ds_noso["so_mix"]["available"])
        for r in pr:
            self.assertIsNone(r["so_mix"])
            self.assertIsNone(r["idx_so"])
            self.assertLessEqual(r["coverage"], 4)
            self.assertIn("SO Mix tidak tersedia", r["evidence_gap"])

    def test_p03d_page_columns_and_values(self):
        pages = br.build_pages(self.ds, br.fallback_narrative(self.ds))
        p = next(pg for pg in pages if "P03D" in pg.get("kicker", ""))
        txt = str(p)
        for col in ("KLine CAGR (nilai / horizon)", "SO Mix (dalam segmen)", "Indeks dinamika", "Indeks kepentingan SO",
                    "Kelengkapan bukti"):
            self.assertIn(col, txt)
        self.assertIn("/5", txt)
        self.assertNotIn("tidak termasuk (bukan bagian sumber data survei)", txt)
        r = next(r for r in self.ds["priorities"] if r["so_mix"] is not None)
        self.assertIn(br.so_pct(r["so_mix"]), txt)
        e = next(pg for pg in pages if "P03E" in pg.get("kicker", ""))
        self.assertIn("50% skor CAGR", str(e))

    def test_so_mix_never_raises(self):
        from unittest import mock

        b = self.bdim
        b._MEM.clear()
        with mock.patch.object(b, "_cache_blob", side_effect=RuntimeError("bucket")), \
                mock.patch.object(b, "_via_sql", side_effect=RuntimeError("403")), \
                mock.patch.object(b, "_via_data_agent", side_effect=RuntimeError("timeout")):
            self.assertEqual(b.so_mix("2026-09-30", timeout_s=5), {})
        rows = [{"segment": "PCO", "usage": "GASOLINE", "viscosity": "0W-20", "kl": 2, "month": "2026-09-01"},
                {"segment": "PCO", "usage": "GASOLINE", "viscosity": "40", "kl": 6, "month": "2026-09-01"}]
        b._MEM.clear()
        with mock.patch.object(b, "_cache_blob", side_effect=RuntimeError("bucket")), \
                mock.patch.object(b, "_via_sql", side_effect=RuntimeError("kolom")), \
                mock.patch.object(b, "_via_data_agent", return_value={"rows": rows, "month": "2026-09-01",
                                                                         "source": "Data Agent sell-out"}):
            out = b.so_mix("2026-09-30", timeout_s=5)
        self.assertEqual(out["month"], "2026-09")
        self.assertAlmostEqual(out["shares"][("PCO", "GASOLINE", "40")], 75.0)
        b._MEM.clear()

    def test_sql_and_data_agent_parsing(self):
        b = self.bdim
        # skema SALES_OUT_DAILY sebenarnya (Cloud Shell 25 Des): tanpa kolom usage & viskositas
        cols = b.resolve_columns({"DT_PR", "PRODUCT_SEG_GRP", "PRODUCT_SEGMENT", "PRODUCT_NAME",
                                  "TOTAL_VOL_KL_APPROVED", "TOTAL_VOL_KL_DELIVERED"})
        self.assertEqual((cols["segment"], cols["usage"], cols["viscosity"], cols["volume"], cols["series"],
                          cols["group"]),
                         (None, None, None, "TOTAL_VOL_KL_APPROVED", "PRODUCT_SEGMENT", "PRODUCT_SEG_GRP"))
        sql = b.build_sql("ptpl-curated-prd.DATAMART.SALES_OUT_DAILY", cols)
        self.assertIn("AS product", sql)
        # alias tidak boleh kata kunci BigQuery (insiden 25 Des: "AS group" -> Syntax error)
        reserved = {"GROUP", "ORDER", "BY", "SELECT", "FROM", "WHERE", "JOIN", "LIMIT", "PARTITION", "RANGE", "ROWS",
                    "HASH", "LOOKUP", "WINDOW", "CAST", "DEFAULT", "END", "TO", "AT", "OF", "NEW", "SET"}
        import re as _re
        aliases = {a.upper() for a in _re.findall(r"\bAS\s+([A-Za-z_]+)", sql)} - {"STRING", "FLOAT64"}
        self.assertFalse(aliases & reserved, aliases & reserved)
        rows, _ = b.map_rows([{"segment": None, "seg_grp": "NHT SERIES", "series": "PRIMA XP SERIES",
                               "product": "PRIMA XP 20W-50 API SL, 6X4L", "kl": 3.0}])
        self.assertEqual((rows[0]["segment"], rows[0]["viscosity"]), ("PCO", "20W-50"))
        self.assertIn("@end", sql)
        direct = b.build_sql("t", {"segment": "SEG", "usage": "USED_FOR", "viscosity": "VISC", "volume": "KL",
                                   "date": "DT_PR"})
        self.assertIn("AS viscosity", direct)
        ov = b.resolve_columns({"DT_PR", "SEG_X", "USED_FOR", "VISCO", "KL"},
                               b.parse_columns("segment=SEG_X, volume=KL, bogus=Z"))
        self.assertEqual((ov["segment"], ov["volume"], ov["viscosity"]), ("SEG_X", "KL", "VISCO"))
        with self.assertRaises(ValueError):
            b.build_sql("t", {"segment": None, "usage": "U", "volume": "V", "date": "D"})
        t = {"columns": ["month", "PRODUCT_SEG_GRP", "PRODUCT_SEGMENT", "PRODUCT_NAME", "volume_kl"],
             "rows": [["2026-09", "NHT SERIES", "ENDURO", "ENDURO 4T 10W-30 0.8L", 4.5],
                      ["2026-09", "NHT SERIES", "MESRAN", "MESRAN SUPER 2T 0.8 L", 5.5],
                      ["2026-09", "NHT SERIES", "RORED", "RORED 80W-90", 9.0]]}
        r = b.rows_from_table(t)
        self.assertEqual(r["month"], "2026-09")
        self.assertAlmostEqual(b.shares_from_rows(r["rows"])[("MCO", "MANUAL", "2T")], 55.0)
        self.assertEqual(r["audit"]["kl_skipped"], 9.0)  # oli gardan tidak masuk penyebut

    def test_derive_usage_viscosity_from_product(self):
        b = self.bdim
        ev = b.engine_visc
        self.assertEqual([ev("ENDURO MATIC 10W-30 0.8L"), ev("ENDURO 4T 20W50"), ev("MESRAN SUPER 2T"),
                          ev("MESRAN B 40 SAE 40"), ev("RORED HDA 80W-90"), ev("GREASE"), ev("ENDURO 4T 0.8L")],
                         ["10W-30", "20W-50", "2T", "40", "", "", ""])
        self.assertEqual(b.derive("MCO", "ENDURO MATIC", "ENDURO MATIC-G 10W-30"), ("MCO", "AUTOMATIC", "10W-30"))
        self.assertEqual(b.derive("MCO", "ENDURO", "ENDURO RACING 10W-40"), ("MCO", "MANUAL", "10W-40"))
        self.assertEqual(b.derive("PCO", "FASTRON", "FASTRON TECHNO 10W40 4L"), ("PCO", "GASOLINE", "10W-40"))
        self.assertEqual(b.derive("PCO", "FASTRON", "FASTRON DIESEL 5W-30"), ("PCO", "DIESEL", "5W-30"))
        self.assertEqual(b.derive("HDDEO", "MEDITRAN", "MEDITRAN SC 15W-40"), ("COMMERCIAL", "DIESEL", "15W-40"))
        self.assertIsNone(b.derive("INDUSTRI", "TURALIK", "TURALIK 46"))
        # nama produk asli SALES_OUT_DAILY (output check_v38 Cloud Shell 25 Des); kolom segmen tidak ada
        real = [("MEDITRAN S SERIES", "MEDITRAN S MIN 40 CF-2/SF DRUM 209 LTR", ("COMMERCIAL", "DIESEL", "40")),
                ("MESRAN SERIES", "MESRAN MIN 40 SE/CC PL1 SCRTY, 20X1L", ("PCO", "GASOLINE", "40")),
                ("TURALIK SERIES", "TURALIK 52 MIN 68 DRUM 209L", None),
                ("MEDITRAN SX CH4 SERIES", "MEDITRAN SX MIN 15W-40 CH4 DR 209L", ("COMMERCIAL", "DIESEL", "15W-40")),
                ("MEDITRAN S SERIES", "MEDITRAN S MIN 10W CF-2/SF,DR 209 L", ("COMMERCIAL", "DIESEL", "10W")),
                ("PRIMA XP SERIES", "PRIMA XP 20W-50 API SL, 6X4L", ("PCO", "GASOLINE", "20W-50")),
                ("MESRAN SUPER SERIES", "MESRAN SPR MIN 20W-50 SG/CD SCRTY 20X1L", ("PCO", "GASOLINE", "20W-50")),
                ("MEDITRAN SC SERIES", "MEDITRAN SC MIN 15W-40 CF4 PL1 2X10L", ("COMMERCIAL", "DIESEL", "15W-40")),
                ("MESRAN SUPER SERIES", "MESRAN SPR MTR 20W-50 SG/MA,24X0,8L RED", ("MCO", "MANUAL", "20W-50")),
                ("ENDURO MATIC", "ENDURO MATIC 10W-30 SL/MB 0,8L", ("MCO", "AUTOMATIC", "10W-30")),
                # dilewati di uji Cloud Shell ke-3 (koma setelah grade, 'S.30'), kini terbaca
                ("ENDURO MATIC S SERIES", "ENDURO MATIC S 10W-30, 6X0,8L", ("MCO", "AUTOMATIC", "10W-30")),
                ("MEDITRAN SXV SERIES", "MEDITRAN SXV 15W-40,DR 200L", ("COMMERCIAL", "DIESEL", "15W-40")),
                ("MEDITRAN S SERIES", "MEDITRAN S.30 DR 209 L", ("COMMERCIAL", "DIESEL", "30")),
                ("ENDURO MATIC SERIES", "ENDURO MATIC, 6 X 0.8 LTR", None),          # tanpa grade di nama
                ("TRANSLIK HD SERIES", "TRANSLIK HD 30 MIN 30 DRUM 209L", None),
                ("RORED HDA SERIES", "RORED HDA MIN 90 GL-5 DR 209L", None),
                ("MASRI RG SERIES", "MASRI RG 320 MIN 320 DRUM 209L", None),
                # uji Cloud Shell ke-4: oli 2-tak dengan '2T' menempel di merek -> 2T, bukan monograde 20/30
                ("MESRANIA 2T SERIES", "MESRANIA2T SPR MIN 20 TC-W PL1 20X1L", ("MCO", "MANUAL", "2T")),
                ("MESRANIA 2T SERIES", "MESRANIA2T OB MIN 30 JASO FB PL1 20X1L", ("MCO", "MANUAL", "2T")),
                ("ENVIRO 2T SERIES", "ENVIRO 2T MIN 20 JASO FC 6 X 0.8L", ("MCO", "MANUAL", "2T")),
                ("MEDRIPAL SERIES", "MEDRIPAL 412 MIN 40 DRUM 209L", None),
                ("FASTRON GOLD SERIES", "FASTRON GOLD SAE 5W-40 SN/CF ACEA, 6X1L", ("PCO", "GASOLINE", "5W-40")),
                ("ENDURO 4T SERIES", "ENDURO 4T 20W-50 API SL JASO MA, 6X0,8L", ("MCO", "MANUAL", "20W-50"))]
        for se, pr, want in real:
            self.assertEqual(b.derive(None, se, pr, group="NHT SERIES"), want, pr)
        rows, audit = b.map_rows([{"segment": "PCO", "series": "FASTRON", "product": "FASTRON 0W-20", "kl": 2},
                                  {"segment": "PCO", "series": "PRIMA XP", "product": "PRIMA XP 10W-40", "kl": -0.5},
                                  {"segment": "PCO", "series": "PRIMA XP", "product": "PRIMA XP 10W-40", "kl": 3.5},
                                  {"segment": "PCO", "series": "X", "product": "COOLANT", "kl": 7}])
        sh = b.shares_from_rows(rows)
        self.assertAlmostEqual(sh[("PCO", "GASOLINE", "10W-40")], 60.0)  # retur dikurangkan sebelum porsi
        self.assertEqual(audit["kl_skipped"], 7)


if __name__ == "__main__":
    unittest.main()
