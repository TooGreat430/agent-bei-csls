"""Uji Battlefield: bagian Analisis Tambahan (berdiri sendiri) + harga marketplace dari data user."""
import json
import os
import sys
import unittest
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import _stubs  # noqa: E402

_stubs.install()

import pandas as pd  # noqa: E402

from library_agent import battlefield_extra as bx  # noqa: E402
from library_agent import battlefield_report as br  # noqa: E402
from library_agent import marketplace as mpl  # noqa: E402
from test_template_mod import sample_ds  # noqa: E402

DATA = "## DATA\n| kimap | hj |\n|---|---|\n| MCO 10W-40 | 52345.67 |\n| PCO 5W-30 | 98765.5 |"
COMMON = {"right": "Q3", "source": "uji", "draft": False}


class ExtraSectionTest(unittest.TestCase):
    def plan(self, value):
        return {"halaman": [{"judul": "Harga MCO", "sub": "", "blok": [
            {"type": "kpis", "items": [{"label": "HJ/L", "value": value, "desc": ""}]},
            {"type": "chart", "kind": "bar", "judul": "HJ/L", "labels": ["MCO", "PCO"],
             "series": [{"name": "PTPL", "data": [52345.67, 98765.5]}], "unit": "Rp"}]}]}

    def test_valid_numbers_kept(self):
        pages, dropped = bx.to_pages(self.plan("Rp 52.345,67"), DATA, COMMON)
        self.assertEqual((len(pages), dropped), (1, 0))
        types = [b["type"] for b in pages[0]["blocks"]]
        self.assertEqual(types, ["kpis", "sub", "chart"])
        self.assertEqual(pages[0]["kicker"], bx.KICKER)

    def test_invented_number_block_dropped(self):
        pages, dropped = bx.to_pages(self.plan("Rp 77.777"), DATA, COMMON)
        self.assertEqual(dropped, 1)
        self.assertEqual([b["type"] for b in pages[0]["blocks"]], ["sub", "chart"])

    def test_bad_shapes_ignored(self):
        plan = {"halaman": [{"judul": "x", "blok": [{"type": "chart", "kind": "pie", "labels": ["a"],
                                                    "series": [{"data": [1]}]},
                                                   {"type": "chart", "kind": "bar", "labels": ["a", "b"],
                                                    "series": [{"data": [1]}]}, "teks", {"type": "html"}]}]}
        self.assertEqual(bx.to_pages(plan, DATA, COMMON), ([], 0))

    def test_make_section_none_on_model_failure(self):
        with mock.patch("library_agent.visual_report.planner._call_model", return_value="bukan json"):
            self.assertEqual(bx.make_section("x", DATA, COMMON, "f", 60), ([], ""))

    def test_make_section_has_divider_and_missing(self):
        plan = self.plan("Rp 52.345,67")
        plan["belum_tersedia"] = ["SO mix butuh data sell-out"]
        with mock.patch("library_agent.visual_report.planner._call_model", return_value=json.dumps(plan)):
            pages, missing = bx.make_section("tambah SO mix", DATA, COMMON, "f", 60)
        self.assertEqual(pages[0]["layout"], "divider")
        self.assertIn("SO mix", missing)
        self.assertIn("belum tersedia", pages[-1]["blocks"][-1]["text"])


class MarketplaceTest(unittest.TestCase):
    def test_parse_mode(self):
        self.assertEqual(mpl.parse_mode(""), ("", ""))
        self.assertEqual(mpl.parse_mode("survei"), ("survei", ""))
        self.assertEqual(mpl.parse_mode("tidak ada"), ("survei", ""))
        self.assertEqual(mpl.parse_mode("file"), ("file", ""))
        self.assertEqual(mpl.parse_mode("file:f12"), ("file", "f12"))
        self.assertEqual(mpl.parse_mode("bq:p.d.t"), ("bq", "p.d.t"))
        self.assertEqual(mpl.parse_mode("proj-1.ds.harga_mp"), ("bq", "proj-1.ds.harga_mp"))

    def test_liters(self):
        self.assertEqual(mpl.liters_of("Shell Helix 1L"), 1.0)
        self.assertEqual(mpl.liters_of("800 ml"), 0.8)
        self.assertEqual(mpl.liters_of("4 Liter"), 4.0)
        self.assertEqual(mpl.liters_of(800), 0.8)
        self.assertIsNone(mpl.liters_of("tanpa ukuran"))

    def test_rows_and_median_per_product(self):
        h = br.highlight_products(sample_ds())[0]
        name = f"{h['brand']} {h['series']}"
        df = pd.DataFrame({"Nama Produk": [f"{name} 1L", f"{name} 800 ml", f"{name} 4 Liter", "Lain X 1L"],
                           "Harga": ["Rp 60.000", 50000, 220000, 10000],
                           "Marketplace": ["Tokopedia", "Shopee", "Shopee", "Tokopedia"]})
        rows, why = mpl.rows_from_frame(df)
        self.assertEqual((len(rows), why), (4, ""))
        got = mpl.for_products(rows, [h])
        from library_agent.product_images import key
        v = got[key(h["brand"], h["series"])]
        self.assertEqual(v["n"], 3)
        self.assertEqual(v["harga_l"], 60000.0)            # median dari 60.000, 62.500, 55.000
        self.assertEqual(v["platform"], "Shopee, Tokopedia")

    def test_missing_columns(self):
        rows, why = mpl.rows_from_frame(pd.DataFrame({"a": [1]}))
        self.assertEqual(rows, [])
        self.assertTrue(why)

    def test_card_shows_marketplace_price(self):
        ds = sample_ds()
        h = br.highlight_products(ds)[0]
        from library_agent.product_images import key
        market = {key(h["brand"], h["series"]): {"harga_l": 60000.0, "n": 3, "platform": "Shopee", "sumber": "file mp.xlsx"}}
        cards = br._product_cards(ds, {}, ds["period"]["a"], market)
        self.assertEqual(cards[0]["kpis"][-1], ["Rp 60.000", "Harga/L marketplace"])
        self.assertIn("file mp.xlsx", cards[0]["source"])
        self.assertEqual(len(br._product_cards(ds, {}, ds["period"]["a"])[0]["kpis"]), 3)

    def test_tool_marketplace_failure_is_polite(self):
        from library_agent.tools import report_tools as RT
        c = NS(state={}, invocation_id="m", user_id="u@x.co")
        with mock.patch.object(mpl, "fetch_table", side_effect=PermissionError("403 Access Denied")):
            market, note = RT._marketplace_prices(c, sample_ds(), "bq", "p.d.t")
        self.assertEqual(market, {})
        self.assertIn("harga survei", note)
        self.assertNotIn("403", note)
        _, note2 = RT._marketplace_prices(c, sample_ds(), "file", "")
        self.assertIn("Belum ada file", note2)

    def test_ask_only_missing_question(self):
        from library_agent.tools import report_tools as RT
        ask = RT._ask_inputs(sample_ds(), "html", ask_photo=False, ask_market=True)
        self.assertIn("HARGA MARKETPLACE", ask["message"])
        self.assertNotIn("(1) FOTO", ask["message"])


if __name__ == "__main__":
    unittest.main()
