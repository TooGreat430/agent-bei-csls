"""Uji laporan TEMPLATE + catatan MODIFIKASI user (template disesuaikan, bukan ditolak) dan TOV/L battlefield."""
import json
import os
import sys
import unittest
from types import SimpleNamespace as NS
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import _stubs  # noqa: E402

_stubs.install()

import pandas as pd  # noqa: E402

from library_agent import battlefield_data as bd  # noqa: E402
from library_agent import battlefield_report as br  # noqa: E402
from library_agent import data_engine as de  # noqa: E402
from library_agent import planogram_data as pdm  # noqa: E402
from library_agent import prompts, sample_planogram, sample_retail  # noqa: E402
from library_agent.tools import template_mod as TM  # noqa: E402
from library_agent.visual_report import planner as P  # noqa: E402
from test_battlefield import retail_row  # noqa: E402
from test_planogram import TINY  # noqa: E402
from test_visual_planner import GOOD, HAVE_LIBS  # noqa: E402

PA, PB = pdm.parse_period("2026-Q3"), pdm.parse_period("2026-Q2")
MODS = ("Pisahkan halaman analisa PCO dengan MCO. Tampilkan competitiveness harga dan TOV untuk setiap produk, "
        "pakai bar chart dan heatmap, untuk C-Level, Brand Managers dan Sales Regional Managers.")


def sample_ds():
    prep, _ = de.prepare(sample_planogram.rows(), "planogram")
    rprep, _ = de.prepare(sample_retail.rows(), "retail")
    return bd.build_dataset(pdm.to_rows(prep, PA, PB), bd.retail_rows_from_frame(rprep, PA, PB), PA, PB)


def ctx(inv="t1", state=None):
    return NS(state={} if state is None else state, invocation_id=inv, user_id="u@x.co")


class TovTest(unittest.TestCase):
    def _ds(self, rows):
        prep, _ = de.prepare(TINY, "planogram")
        rprep, _ = de.prepare(pd.DataFrame(rows), "retail")
        return bd.build_dataset(pdm.to_rows(prep, PA, PB), bd.retail_rows_from_frame(rprep, PA, PB), PA, PB, 70,
                                min_price_n=1)

    def test_tov_per_liter_with_promo_and_loyalty(self):
        rows = [dict(retail_row("PERTAMINA", 40000, 6000), TRADE_PROMO=800, LOYALTY=200),
                dict(retail_row("AHM", 44000, 5000), TRADE_PROMO=0, LOYALTY=0)]
        p = self._ds(rows)["pairs"][0]
        self.assertEqual(p["tov_ptpl"], 8750)          # (6.000 + 800 + 200) / 0,8 L
        self.assertEqual(p["tov_comp"], 6250)          # 5.000 / 0,8 L
        self.assertEqual(p["tov_gap"], 2500)
        self.assertEqual(p["status"], "Pemenang Kompetitif")   # TOV hanya informasi, status tidak berubah

    def test_without_promo_columns_tov_equals_margin(self):
        p = self._ds([retail_row("PERTAMINA", 40000, 6000), retail_row("AHM", 44000, 5000)])["pairs"][0]
        self.assertEqual((p["tov_ptpl"], p["tov_comp"]), (7500, 6250))

    def test_old_price_frame_without_tov_columns(self):
        prep, _ = de.prepare(TINY, "planogram")
        rprep, _ = de.prepare(pd.DataFrame([retail_row("PERTAMINA", 40000, 6000), retail_row("AHM", 44000, 5000)]),
                              "retail")
        price = bd.retail_rows_from_frame(rprep, PA, PB).drop(columns=["S_TOV", "N_TOV"])
        p = bd.build_dataset(pdm.to_rows(prep, PA, PB), price, PA, PB, 70, min_price_n=1)["pairs"][0]
        self.assertIsNone(p["tov_ptpl"])
        self.assertEqual(p["hj_ptpl"], 50000)

    def test_compact_includes_tov(self):
        ds = sample_ds()
        self.assertIn("tov_gap", bd.compact(ds)["pasangan_head_to_head"][0])

    def test_bigquery_falls_back_without_tov_columns(self):
        calls = []

        class Job:
            def __init__(self, sql):
                calls.append(sql)
                if "TRADE_PROMO" in sql:
                    raise RuntimeError("400 Unrecognized name: TRADE_PROMO")

            def result(self):
                return []
        client = NS(query=lambda sql, job_config=None: Job(sql))
        fake_bq = NS(ScalarQueryParameter=lambda *a: a, QueryJobConfig=lambda **k: k)
        with mock.patch.dict(sys.modules, {"google.cloud.bigquery": fake_bq}), \
                mock.patch("library_agent.clients.bigquery_client", return_value=client):
            df = bd.fetch_retail(PA, PB, "p.d.SURVEY_PRODUCTS")
        self.assertEqual(len(calls), 2)
        self.assertIn("CAST(NULL AS FLOAT64) AS TOV_L", calls[1])
        self.assertEqual(list(df.columns), bd.PRICE_COLS)
        # 1 Jan: HET & Harga Tebus ikut ditarik (sebelumnya kolom ini selalu "—" di laporan V7)
        self.assertIn("HET AS FLOAT64", calls[0])
        self.assertIn("HARGA_TEBUS AS FLOAT64", calls[0])
        self.assertIn("S_HT", bd.PRICE_COLS)

    def test_price_includes_het_and_harga_tebus(self):
        import pandas as pd
        row = {"PERIOD": "A", "SR": "SR1", "SEGMENT": "MCO", "USAGE": "AUTOMATIC", "VISCOSITY": "10W-30",
               "KIMAP": "1", "BRAND": "SHELL", "QNR": "", "S_HJ": 200000.0, "N_HJ": 2, "S_HTO": 170000.0,
               "N_HTO": 2, "S_MARG": 20000.0, "N_MARG": 2, "S_TOV": 0.0, "N_TOV": 0, "S_HET": 230000.0,
               "N_HET": 2, "S_HT": 175000.0, "N_HT": 2}
        got = bd._price_cat(pd.DataFrame([row], columns=bd.PRICE_COLS), "MCO", "AUTOMATIC", "10W-30", "SHELL", 1)
        self.assertEqual(got["het"], 115000)
        self.assertEqual(got["harga_tebus"], 87500)


class DatasetTextTest(unittest.TestCase):
    def test_lists_become_full_tables_and_nan_is_clean(self):
        ds = sample_ds()
        ds["nan_value"] = float("nan")
        text = TM.dataset_text(ds)
        self.assertIn(f"### pairs ({len(ds['pairs'])} baris)", text)
        self.assertIn("tov_ptpl", text)
        self.assertIn("price_adv", text)
        self.assertNotIn("NaN", text)
        for p in ds["pairs"]:                          # SEMUA produk, bukan 15 teratas
            self.assertIn(p["kimap"], text)


class PromptTest(unittest.TestCase):
    def test_template_block_only_when_mods(self):
        tpl = {"name": "Competitive Battlefield", "outline": "1. Ringkasan", "mods": MODS}
        with_mod = P.build_prompt("x", "Retail × Planogram", "data", [], template=tpl)
        self.assertIn("MODE TEMPLATE + MODIFIKASI", with_mod)
        self.assertIn("Pisahkan halaman analisa PCO", with_mod)
        self.assertNotIn("MODE TEMPLATE", P.build_prompt("x", "-", "data", []))

    def test_agent_prompts_forbid_refusing_modifications(self):
        for text in (prompts.REPORT_INSTRUCTION, prompts.DATA_INSTRUCTION):
            self.assertIn("TEMPLATE + MODIFIKASI", text)
            self.assertIn("modifikasi=", text)

    def test_batch_accepts_modifikasi(self):
        from library_agent.tools.batch_tools import KINDS
        for k in ("harga", "industri", "planogram", "battlefield"):
            self.assertIn("modifikasi", KINDS[k][2])


class ToolRoutingTest(unittest.TestCase):
    def setUp(self):
        from library_agent.tools import rfm_tools
        rfm_tools._HEAVY.clear()
        self.ds = sample_ds()
        self.patches = [
            mock.patch("library_agent.usage.heavy_allowed", return_value=(True, "")),
            mock.patch("library_agent.tools.report_tools.battlefield_dataset", return_value=(self.ds, "")),
            mock.patch("library_agent.battlefield_report.generate_narrative",
                       side_effect=lambda ds, *a, **k: br.fallback_narrative(ds)),
            mock.patch("library_agent.report_engine.save_output",
                       return_value={"url": "https://x/r.html", "gcs_uri": "gs://b/r.html"}),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_modifikasi_keeps_v7_and_adds_standalone_section(self):
        # Jason 18 Des: template V7 tetap utuh; kebutuhan di luar template = bagian terpisah di akhir laporan
        from library_agent.tools.report_tools import generate_battlefield_report
        p0 = next(p for p in self.ds["pairs"] if p.get("hj_ptpl"))
        plan = {"halaman": [{"judul": "Keunggulan harga per KIMAP", "sub": "dari data battlefield", "blok": [
            {"type": "chart", "kind": "hbar", "judul": "Harga/L PTPL", "labels": [p0["kimap"]],
             "series": [{"name": "PTPL", "data": [p0["hj_ptpl"]]}], "unit": "Rp"},
            {"type": "insights", "items": [{"label": "TEMUAN", "title": "Ringkas", "body": "Tanpa angka baru."}]}]}],
            "belum_tersedia": ["KLine CAGR butuh data sell-out per KLine"]}
        html = {}
        real = __import__("library_agent.ptpl_design", fromlist=["x"]).render_html

        def keep(pages, title, *a):
            html["pages"] = pages
            return real(pages, title, *a)
        with mock.patch.object(TM, "render") as r, \
                mock.patch("library_agent.visual_report.planner._call_model", return_value=json.dumps(plan)), \
                mock.patch("library_agent.ptpl_design.render_html", side_effect=keep):
            res = generate_battlefield_report(tool_context=ctx("r1"), period="2026-Q4", compare_period="2026-Q1",
                                              output_format="html", modifikasi=MODS, sumber_foto="otomatis",
                                              harga_marketplace="survei")
        r.assert_not_called()                                  # tidak lagi lewat perencana visual generik
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["halaman_tambahan"], 1)
        self.assertIn("Analisis Tambahan", res["message"])
        self.assertIn("KLine CAGR", res["message"])
        pages = html["pages"]
        self.assertEqual(pages[-1]["layout"], "closing")
        self.assertEqual(pages[-3].get("layout"), "divider")
        self.assertEqual(pages[-2]["kicker"], "04 · ANALISIS TAMBAHAN")
        self.assertTrue(all(p.get("theme") == "v7" for p in pages))
        self.assertTrue(any(p.get("kicker", "").startswith("P03A") for p in pages))   # V7 tetap utuh

    def test_failed_extra_section_falls_back_to_standard_v7_politely(self):
        from library_agent.tools.report_tools import generate_battlefield_report
        with mock.patch("library_agent.visual_report.planner._call_model", return_value=None):
            res = generate_battlefield_report(tool_context=ctx("r2"), output_format="html", modifikasi=MODS,
                                              sumber_foto="otomatis", harga_marketplace="survei")
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["halaman_tambahan"], 0)
        self.assertIn("struktur baku V7", res["message"])
        self.assertNotIn("error", res["message"].lower().replace("jangan menyebut error", ""))

    def test_extra_data_source_is_pulled_and_given_to_model(self):
        from library_agent.tools import report_tools as RT
        seen = []
        with mock.patch.object(RT, "_gather_source", return_value={"status": "ok", "label": "Sell-out",
                                                                   "data_text": "KLine A volume 1234.5"}) as g, \
                mock.patch("library_agent.visual_report.planner._call_model",
                           side_effect=lambda prompt, *a, **k: seen.append(prompt)):
            RT.generate_battlefield_report(tool_context=ctx("r4"), output_format="html", modifikasi="tambahkan KLine CAGR",
                                           sumber_foto="otomatis", harga_marketplace="survei",
                                           data_tambahan="sellout", pertanyaan_tambahan="volume per KLine; mix SO")
        self.assertEqual(g.call_args[0][2], "sellout")
        self.assertEqual(g.call_args[0][3], ["volume per KLine", "mix SO"])
        self.assertIn("KLine A volume 1234.5", seen[0])
        self.assertIn("disajikan berdampingan", seen[0])

    def test_without_modifikasi_standard_template_unchanged(self):
        from library_agent.tools.report_tools import generate_battlefield_report
        with mock.patch.object(TM, "render") as r, \
                mock.patch("library_agent.product_images.lookup", return_value=(None, "")) as lk:
            ask = generate_battlefield_report(tool_context=ctx("r3"), output_format="html")
            lk.assert_not_called()
            res = generate_battlefield_report(tool_context=ctx("r3"), output_format="html", sumber_foto="otomatis",
                                              harga_marketplace="survei")
        r.assert_not_called()
        # panggilan pertama: klarifikasi foto produk sorotan ke user (bukan langsung membuat laporan)
        self.assertEqual(ask["status"], "needs_input")
        self.assertTrue(ask["produk_sorotan"])
        self.assertIn("unggah", ask["message"])
        self.assertIn("HARGA MARKETPLACE", ask["message"])       # ditanyakan sekaligus dengan foto
        self.assertEqual(res["status"], "ok")
        self.assertTrue(lk.called)  # user menyerahkan ke ADK -> dicari otomatis
        self.assertNotIn("modifikasi", res["message"])

    def test_photo_modes(self):
        from library_agent.tools.report_tools import _photo_mode
        self.assertEqual(_photo_mode("", ""), "")
        self.assertEqual(_photo_mode("otomatis", ""), "otomatis")
        self.assertEqual(_photo_mode("pakai data ADK saja", ""), "otomatis")
        self.assertEqual(_photo_mode("tanpa foto", ""), "tanpa")
        self.assertEqual(_photo_mode("", "Shell Rimula=d3"), "unggahan")


@unittest.skipUnless(HAVE_LIBS, "matplotlib/python-pptx/reportlab belum terpasang")
class RenderTest(unittest.TestCase):
    def setUp(self):
        self.patches = [
            mock.patch("library_agent.report_engine.save_output",
                       side_effect=lambda u, t, title, d, ext, ct, record=None:
                       {"url": f"https://x/{ext}", "gcs_uri": f"gs://b/r/1.{ext}"}),
            mock.patch("library_agent.tools.report_tools._gcs_put"),
            mock.patch("library_agent.config.live", return_value=None),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_render_passes_template_and_mods_to_planner(self):
        from library_agent.tools.visual_report_tools import VISUAL_KEY
        prompts_seen = []

        def gen(prompt, *a, **k):
            prompts_seen.append(prompt)
            return json.dumps(GOOD)
        c = ctx("m1")
        with mock.patch("library_agent.report_engine.generate_text", side_effect=gen):
            res = TM.render(c, "battlefield", sample_ds(), MODS, "html", "html", "Battlefield Q4 vs Q1")
        self.assertEqual(res["status"], "ok")
        self.assertIn("SUDAH disesuaikan", res["message"])
        self.assertIn("MODE TEMPLATE + MODIFIKASI", prompts_seen[0])
        self.assertIn("TOV/L", prompts_seen[0])
        rec = c.state[VISUAL_KEY][-1]
        self.assertEqual((rec["template"]["mods"], rec["template_id"]), (MODS, "battlefield"))

    def test_render_returns_none_on_crash(self):
        with mock.patch("library_agent.tools.visual_report_tools._run", side_effect=RuntimeError("x")):
            self.assertIsNone(TM.render(ctx("m2"), "planogram", {"pairs": []}, MODS, "pdf", "pdf"))


class EffectiveModsTest(unittest.TestCase):
    def test_render_falls_back_when_storyboard_is_code_fallback(self):
        # perencana gagal -> deck cadangan berisi tabel/JSON mentah: jangan dikirim, pakai template baku
        with mock.patch("library_agent.tools.visual_report_tools._run",
                        return_value={"status": "ok", "message": "", "sumber_storyboard": "cadangan"}):
            self.assertIsNone(TM.render(ctx("m3"), "battlefield", {"pairs": []}, MODS, "html", "html"))


    def test_follow_template_requests_are_not_modifications(self):
        for t in ("Buat ulang reportnya selengkap mungkin sesuai dengan contoh report html yang saya kirimkan",
                  "ikuti template terlampir", "full format battlefield seperti terlampir", "   "):
            self.assertEqual(TM.effective(t), "", t)

    def test_real_modifications_kept(self):
        self.assertEqual(TM.effective(MODS), MODS)
        self.assertTrue(TM.effective("sesuai template tapi pisahkan halaman PCO dan MCO"))
        self.assertTrue(TM.effective("hanya bagian Sales Region"))

    def test_follow_template_note_uses_standard_v7_and_asks_photos(self):
        from library_agent.tools import report_tools as RT
        ds = sample_ds()
        with mock.patch.object(RT, "battlefield_dataset", return_value=(ds, "")), \
                mock.patch.object(TM, "render") as r:
            res = RT.generate_battlefield_report(tool_context=ctx("e1"), output_format="html",
                                                 modifikasi="buat ulang selengkap mungkin sesuai contoh html saya")
        r.assert_not_called()
        self.assertEqual(res["status"], "needs_input")
        self.assertTrue(res["produk_sorotan"])


if __name__ == "__main__":
    unittest.main()
