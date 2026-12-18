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
        self.assertEqual(len(pages), 3)
        self.assertIn("LANJUTAN", pages[1]["kicker"])
        n = sum(len(b["rows"]) for p in pages for b in p["blocks"] if b.get("type") == "table")
        self.assertEqual(n, 60)  # tidak ada baris yang hilang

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


if __name__ == "__main__":
    unittest.main()
