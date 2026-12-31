"""Uji battlefield dari CONTOH HTML user (cetakan): pecah halaman, grafik kode, pemeriksa angka, cadangan, alur tool."""
import os
import re
import sys
import unittest
from types import SimpleNamespace as NS
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import _stubs  # noqa: E402

_stubs.install()

from library_agent import battlefield_report as br  # noqa: E402
from library_agent import battlefield_template as bt  # noqa: E402
from library_agent.planogram_report import num  # noqa: E402
from test_template_mod import sample_ds  # noqa: E402

TEMPLATE = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>Battlefield Q3 2026</title>
<style>.page{width:1280px}.kicker{color:#1d6fa5}</style></head><body>
<section class="cover page"><div class="cover-eyebrow">PTPL Competitive Battlefield</div><h1>Review Q3 2026</h1>
<div class="footer">Chat GPT Analytics</div></section>
<section class="page"><div class="kicker">P03C · PERGESERAN & WHITE SPACE</div><h1>Pergeseran produk</h1>
<svg viewBox="0 0 10 10"><text>97.389</text></svg><img src="https://shopee.co.id/x.jpg">
<a href="https://tokopedia.com/p">Harga Rp 77.120</a><p>Narasi lama 37.742 outlet.</p>
<div class="footer">Chat GPT Analytics</div></section>
<section class="page"><div class="kicker">P11 · SALES REGION</div><h1>Region</h1><table><tr><td>85.513</td></tr></table>
</section>
<section class="closing page"><div class="closing-eyebrow">Penutup</div><h1>Terima kasih</h1></section>
<script>console.log(1)</script></body></html>"""


def fake_gen(ds, bad_kicker=""):
    """Model palsu: mengembalikan section dengan angka dari DATA halaman (atau angka karangan untuk bad_kicker)."""
    def gen(prompt, *a, **k):
        kicker = re.search(r"HALAMAN: (.*)", prompt).group(1).strip()
        if bad_kicker and kicker.startswith(bad_kicker):
            return "```html\n<section class=\"page\"><h1>x</h1><p>999.999 outlet</p></section>\n```"
        if not re.match(r"P\d{2}", kicker):                              # cover/penutup: tanpa angka
            return f"```html\n<section class=\"page\"><h1>{kicker}</h1><p>{ds['period']['a']}</p></section>\n```"
        data = re.search(r"DATA HALAMAN \(JSON, dihitung kode\):\n(.*)\n", prompt).group(1)
        m = re.search(r": (\d+)[,}]", data)                              # angka asli dari DATA halaman ini
        n = int(m.group(1)) if m else 0
        chart = "[[GRAFIK:pergeseran_existing]]" if kicker.startswith("P03C") else ""
        if "[[FOTO:produk1]]" in prompt:                                   # halaman berfoto: model menulis penanda
            chart += "<div class=\"competitor-proof-card\">[[FOTO:produk1]]</div>"
        return (f"```html\n<section class=\"page\"><div class=\"kicker\">{kicker}</div>{chart}"
                f"<p>{num(n)} outlet · {ds['period']['a']}</p>"
                "<div class=\"footer\">Chat GPT Analytics</div></section>\n```")
    return gen


class SplitTest(unittest.TestCase):
    def test_split_keeps_head_styles_scripts_and_meta(self):
        parts = bt.split_template(TEMPLATE)
        self.assertIn("<style>", parts["head"])
        self.assertIn("console.log", parts["scripts"])
        self.assertEqual([p["layout"] for p in parts["pages"]], ["cover", "content", "content", "closing"])
        self.assertEqual([p["key"] for p in parts["pages"]], ["", "P03C", "P11", ""])
        self.assertEqual(parts["pages"][1]["title"], "Pergeseran produk")
        self.assertIsNone(bt.split_template("<p>bukan laporan</p>"))
        self.assertIsNone(bt.split_template("<html><body><div>tanpa section</div></body></html>"))

    def test_mask_and_strip_web(self):
        sec = bt.split_template(TEMPLATE)["pages"][1]["html"]
        masked, n = bt.mask_page(bt.strip_web(sec))
        self.assertEqual(n, 1)
        self.assertIn("[[GRAFIK_ASAL_1]]", masked)
        self.assertNotIn("97.389", masked)
        self.assertNotIn("shopee", masked)
        self.assertNotIn("tokopedia", masked)


class DataChartTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = sample_ds()

    def test_page_data_slices(self):
        d = bt.page_data(self.ds, "P08")
        self.assertTrue(d["produk_head_to_head"])
        self.assertTrue(all(p["segmen"] == "PCO" for p in d["produk_head_to_head"]))
        cover = bt.page_data(self.ds, "", "cover")
        self.assertEqual(cover["periode_utama"], self.ds["period"]["a"])
        self.assertNotIn("produk_head_to_head", cover)
        self.assertIn("regional", bt.page_data(self.ds, "P11"))
        self.assertIn("nasional", bt.page_data(self.ds, "P99"))         # halaman tak dikenal -> ringkasan lengkap

    def test_charts_drawn_by_code(self):
        ch = bt.page_charts(self.ds, "P03C")
        self.assertIn("pergeseran_existing", ch)
        self.assertIn("white_space", ch)
        self.assertTrue(ch["pergeseran_existing"]["svg"].startswith("<svg"))
        self.assertIn("matriks_pco", bt.page_charts(self.ds, "P08B"))
        empty = bt.svg_scatter([], "x", "y")
        self.assertIn("tidak tersedia", empty)


class FillTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = sample_ds()

    def test_fill_follows_example_with_new_numbers(self):
        got = bt.fill(TEMPLATE, self.ds, title="Battlefield Q3 vs Q2", budget_s=60, gen=fake_gen(self.ds))
        html = got["html"]
        self.assertEqual(got["fallback_pages"], 0)
        self.assertIn("<title>Battlefield Q3 vs Q2</title>", html)
        self.assertIn(".kicker{color:#1d6fa5}", html)                   # CSS contoh dipertahankan
        self.assertIn("console.log", html)
        self.assertNotIn("97.389", html)                                # angka lama tidak terbawa
        self.assertNotIn("Chat GPT Analytics", html)
        self.assertIn(br.FOOTER_LABEL, html)
        self.assertNotIn("[[GRAFIK", html)
        self.assertGreaterEqual(html.count("<svg"), 1)                  # grafik digambar kode
        self.assertEqual(html.count("<section"), 4)

    def test_unverified_numbers_get_safe_fallback_page(self):
        got = bt.fill(TEMPLATE, self.ds, budget_s=60, gen=fake_gen(self.ds, bad_kicker="P11"))
        self.assertEqual(got["fallback_pages"], 1)
        self.assertNotIn("999.999", got["html"])
        self.assertIn("P11 · SALES REGION", got["html"])                # struktur halaman tetap

    def test_insert_photos_fills_slots_and_drops_missing(self):
        png = b"\x89PNG\r\n\x1a\n" + b"1" * 10
        slots = bt.photo_slots([{"brand": "Shell", "series": "AX7", "data": png},
                                {"brand": "Castrol", "series": "Go", "data": None}])
        masked, n = bt.mask_images('<div><img src="https://x/a.jpg"><img src="https://x/b.jpg"></div>')
        self.assertEqual(n, 2)
        out = bt.insert_photos(masked.replace("[[FOTO_ASAL_1]]", "[[FOTO:produk2]]"), slots)
        self.assertEqual(out.count("data:image/png"), 1)                 # produk2 tanpa foto -> slot kosong
        self.assertNotIn("[[", out)
        self.assertIn('alt="Shell AX7"', out)

    def test_layout_guard_and_business_language_rules(self):
        got = bt.fill(TEMPLATE, self.ds, gen=fake_gen(self.ds))
        self.assertIn('id="ge-layout-guard"', got["html"])
        self.assertLess(got["html"].index("ge-layout-guard"), got["html"].index("<section"))
        prompt = bt.page_prompt("<section></section>", {}, {}, {}, {"a": "2026-Q4", "b": "2026-Q1"}, "", "", "")
        self.assertIn("idx_dyn", prompt)          # disebut sebagai contoh yang DILARANG
        self.assertIn("TIDAK BOLEH melebihi contoh", prompt)
        self.assertIn("body section h2 {", bt.LAYOUT_GUARD)                 # 1 Jan: judul subbagian terlalu besar
        self.assertIn("Jangan menulis font-size", prompt)

    def test_too_many_failures_returns_none(self):
        def broken(prompt, *a, **k):
            raise RuntimeError("model down")
        self.assertIsNone(bt.fill(TEMPLATE, self.ds, budget_s=30, gen=broken))

    def test_modification_plan_reaches_page_and_new_page(self):
        plan = {"catatan": [{"halaman": "P11", "catatan": "Tambahkan kolom TOV per SR"}],
                "halaman_baru": [{"setelah": "P11", "kicker": "TAMBAHAN", "judul": "Heatmap TOV", "isi": "heatmap"}]}
        prompts = []
        gen = fake_gen(self.ds)

        def spy(prompt, *a, **k):
            prompts.append(prompt)
            return gen(prompt)
        with mock.patch("library_agent.report_engine._generate_json", return_value=plan):
            got = bt.fill(TEMPLATE, self.ds, request="tambah kolom TOV di region + heatmap TOV",
                          master="Gunakan ambang 70%", budget_s=60, gen=spy)
        self.assertEqual(got["new_pages"], 1)
        self.assertEqual(got["html"].count("<section"), 5)
        p11 = next(p for p in prompts if "HALAMAN: P11" in p)
        self.assertIn("Tambahkan kolom TOV per SR", p11)
        self.assertIn("Gunakan ambang 70%", p11)                        # master prompt ikut ke setiap halaman


class ToolFlowTest(unittest.TestCase):
    def setUp(self):
        from library_agent.tools import rfm_tools
        rfm_tools._HEAVY.clear()
        self.ds = sample_ds()
        self.saved = {}

        def save(user, rid, title, data, fmt, mime, record=None):
            self.saved.update(data=data, record=record)
            return {"url": "https://x/r.html", "gcs_uri": "gs://b/r.html"}
        self.patches = [
            mock.patch("library_agent.usage.heavy_allowed", return_value=(True, "")),
            mock.patch("library_agent.tools.report_tools.battlefield_dataset", return_value=(self.ds, "")),
            mock.patch("library_agent.battlefield_report.generate_narrative",
                       side_effect=lambda ds, *a, **k: br.fallback_narrative(ds)),
            mock.patch("library_agent.report_engine.save_output", side_effect=save),
            mock.patch("library_agent.tools.report_tools._gcs_text", return_value=TEMPLATE),
            mock.patch("library_agent.report_engine.generate_text", side_effect=fake_gen(self.ds)),
            # foto SKU: jangan sentuh bucket/BigQuery asli (di Cloud Shell mengganggu uji lain, mis. test_product_images)
            mock.patch("library_agent.product_images.lookup", return_value=(None, "")),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def _ctx(self, inv, docs=None):
        return NS(state={"documents": docs or []}, invocation_id=inv, user_id="u@x.co")

    def test_uploaded_html_example_is_followed(self):
        from library_agent.tools.report_tools import generate_battlefield_report
        docs = [{"doc_id": "d1", "filename": "PTPL_Competitive_Battlefield_V7.html", "jenis": "HTML",
                 "uri": "gs://b/d1.html"}]
        res = generate_battlefield_report(tool_context=self._ctx("c1", docs), period="2026-Q4",
                                          compare_period="2026-Q1", output_format="html", contoh_html="d1")
        self.assertEqual(res["status"], "ok")
        self.assertIn("mengikuti contoh", res["message"])
        # 31 Des: agent sempat klaim foto dari sistem padahal tidak ada -> pesan jujur, kotak foto dikosongkan
        self.assertIn("BELUM tersedia", res["message"])
        self.assertIn("JANGAN mengatakan foto diambil dari sistem", res["message"])
        self.assertNotIn(b"<img", self.saved["data"])
        self.assertNotIn(b"FOTO", self.saved["data"])                      # tidak ada penanda tersisa
        self.assertEqual(self.saved["record"]["contoh"], "PTPL_Competitive_Battlefield_V7.html")
        self.assertIn(b".kicker{color:#1d6fa5}", self.saved["data"])

    def test_example_gets_sku_photos_from_system(self):
        from library_agent.tools.report_tools import generate_battlefield_report
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 20
        docs = [{"doc_id": "d1", "filename": "V7.html", "jenis": "HTML", "uri": "gs://b/d1.html"}]
        with mock.patch("library_agent.product_images.lookup", return_value=(png, "pustaka foto")):
            res = generate_battlefield_report(tool_context=self._ctx("c8", docs), period="2026-Q4",
                                              compare_period="2026-Q1", output_format="html", contoh_html="d1")
        self.assertEqual(res["status"], "ok")
        self.assertIn(b'<img src="data:image/png;base64,', self.saved["data"])
        self.assertNotIn(b"shopee", self.saved["data"])                    # foto web contoh tetap dibuang
        self.assertIn("dipasang", res["message"])
        self.assertTrue(any(i["foto"] == "pustaka foto" for i in res["produk_sorotan"]))

    def test_example_without_photos_when_user_says_no_photo(self):
        from library_agent.tools.report_tools import generate_battlefield_report
        docs = [{"doc_id": "d1", "filename": "V7.html", "jenis": "HTML", "uri": "gs://b/d1.html"}]
        with mock.patch("library_agent.product_images.lookup", return_value=(b"\xff\xd8x", "pustaka foto")) as lk:
            res = generate_battlefield_report(tool_context=self._ctx("c9", docs), output_format="html",
                                              contoh_html="d1", sumber_foto="tanpa")
        self.assertEqual(res["status"], "ok")
        lk.assert_not_called()
        self.assertNotIn(b"<img", self.saved["data"])

    def test_html_in_chat_is_not_used_automatically_but_offered(self):
        # 31 Des: HTML lama di chat sempat membuat "template battlefield" biasa ikut meniru contoh -> sekarang ditanya
        from library_agent.tools.report_tools import generate_battlefield_report
        docs = [{"doc_id": "d7", "filename": "laporan.html", "jenis": "HTML", "uri": "gs://b/d7.html"}]
        res = generate_battlefield_report(tool_context=self._ctx("c2", docs), output_format="html")
        self.assertEqual(res["status"], "needs_input")
        self.assertIn("laporan.html", res["message"])
        self.assertIn("d7", res["message"])
        self.assertNotIn("data", self.saved)

    def test_standard_request_ignores_html_in_chat(self):
        from library_agent.tools.report_tools import generate_battlefield_report
        docs = [{"doc_id": "d7", "filename": "laporan.html", "jenis": "HTML", "uri": "gs://b/d7.html"}]
        res = generate_battlefield_report(tool_context=self._ctx("c6", docs), output_format="html",
                                          sumber_foto="otomatis", harga_marketplace="survei")
        self.assertEqual(res["status"], "ok")
        self.assertNotIn("mengikuti contoh", res["message"])
        self.assertNotIn(b".kicker{color:#1d6fa5}", self.saved["data"])

    def test_no_example_asks_once_together_with_photo_and_market(self):
        from library_agent.tools.report_tools import generate_battlefield_report
        res = generate_battlefield_report(tool_context=self._ctx("c3"), output_format="html")
        self.assertEqual(res["status"], "needs_input")
        self.assertIn("CONTOH LAPORAN", res["message"])
        self.assertIn("contoh_html", res["message"])

    def test_no_example_answer_uses_standard_template(self):
        from library_agent.tools.report_tools import generate_battlefield_report
        res = generate_battlefield_report(tool_context=self._ctx("c4"), output_format="html", contoh_html="tidak",
                                          sumber_foto="otomatis", harga_marketplace="survei")
        self.assertEqual(res["status"], "ok")
        self.assertIn("struktur V7", res["message"])

    def test_example_failure_falls_back_to_standard_politely(self):
        from library_agent.tools.report_tools import generate_battlefield_report
        docs = [{"doc_id": "d1", "filename": "contoh.html", "jenis": "HTML", "uri": "gs://b/d1.html"}]
        with mock.patch("library_agent.battlefield_template.fill", return_value=None):
            res = generate_battlefield_report(tool_context=self._ctx("c5", docs), output_format="html",
                                              contoh_html="d1")
        self.assertEqual(res["status"], "ok")
        self.assertIn("template battlefield standar", res["message"])
        self.assertNotIn("error", res["message"].lower().replace("jangan menyebut error", ""))


if __name__ == "__main__":
    unittest.main()
