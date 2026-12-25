"""Uji 25 skill analisis bisnis, kalkulator bisnis (angka dihitung kode), riset web, dan pemasangan ke agent."""
import os
import re
import sys
import unittest
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import _stubs  # noqa: E402

_stubs.install()

from library_agent import business_calc as bc  # noqa: E402
from library_agent.tools import business_tools as bt  # noqa: E402

CTX = NS(state={}, invocation_id="b1", user_id="u@x.co")
TOOL_NAMES = {"kalkulator_bisnis", "muat_skill_bisnis", "riset_web", "analisis_rfm", "variasi"}
EXPECTED = {"stp-analysis", "campaign-performance", "marketing-mix", "budget-roi", "market-sizing", "trend-research",
            "data-analysis", "research-design", "pipeline-analysis", "sales-forecasting", "channel-distributor",
            "negotiation-prep", "strategy-frameworks", "financial-modeling", "problem-solving", "gtm-roadmap",
            "price-elasticity", "pricing-methods", "promo-analysis", "customer-journey", "customer-analytics",
            "voice-of-customer", "competitor-benchmark", "competitor-response", "insight-reporting"}


class SkillCatalogTest(unittest.TestCase):
    def test_all_25_skills_present_and_complete(self):
        sk = bt._skills()
        self.assertEqual(set(sk), EXPECTED)
        for name, v in sk.items():
            self.assertTrue(v["bidang"] and v["judul"] and v["pemicu"], name)
            for head in ("## Data & sumber di ADK", "## Langkah", "## Output"):
                self.assertIn(head, v["panduan"], name)

    def test_formulas_named_in_skills_exist(self):
        for name, v in bt._skills().items():
            for f in re.findall(r"`([a-z_]+)`", v["panduan"]):
                self.assertIn(f, set(bc.FORMULAS) | TOOL_NAMES, f"{name}: {f}")

    def test_find_by_keyword(self):
        cases = {"SWOT": "strategy-frameworks", "Porter's Five Forces": "strategy-frameworks",
                 "kuesioner dan panduan FGD": "research-design", "battlecard sales": "competitor-response",
                 "Van Westendorp": "pricing-methods", "elastisitas harga": "price-elasticity",
                 "TAM SAM SOM": "market-sizing", "churn dan CLV": "customer-analytics",
                 "sentimen ulasan": "voice-of-customer", "go-to-market": "gtm-roadmap",
                 "sell in sell out distributor": "channel-distributor", "market-sizing": "market-sizing"}
        for text, want in cases.items():
            self.assertEqual(bt.find(text), want, text)
        self.assertIsNone(bt.find("resep nasi goreng"))

    def test_load_skill_returns_guide_rules_and_formulas(self):
        res = bt.muat_skill_bisnis("elastisitas harga", tool_context=CTX)
        self.assertEqual(res["skill"], "price-elasticity")
        self.assertIn("## Langkah", res["panduan"])
        self.assertIn("PER LITER", res["aturan"])
        names = {r["rumus"] for r in res["rumus_kalkulator"]}
        self.assertTrue({"elasticity", "price_change"} <= names)
        self.assertEqual(bt.muat_skill_bisnis("xyz tidak ada", tool_context=CTX)["status"], "invalid")
        listing = bt.daftar_skill_bisnis(tool_context=CTX)["skill"]
        self.assertEqual(sum(len(v) for v in listing.values()), 25)
        self.assertEqual(len(listing), 8)            # 8 bidang sesuai daftar klien


class CalculatorTest(unittest.TestCase):
    def calc(self, rumus, nilai, variasi=""):
        return bt.kalkulator_bisnis(rumus, nilai, tool_context=CTX, variasi=variasi)

    def test_marketing(self):
        self.assertEqual(self.calc("roas", "revenue=150.000.000; ad_spend=30 juta")["hasil"]["roas_x"], 5)
        f = self.calc("funnel", "impressions=100000; clicks=2000; leads=200; orders=10")["hasil"]
        self.assertEqual((f["konversi_impresi→klik_pct"], f["tahap_terlemah"]), (2, "impresi→klik"))
        self.assertEqual(self.calc("marketing_roi", "incremental_margin=120; spend=100")["hasil"]["roi_pct"], 20)

    def test_finance_and_pricing(self):
        be = self.calc("break_even", "fixed_cost=1.000.000; price=65.000; variable_cost=40.000")["hasil"]
        self.assertEqual(be["bep_unit"], 40)
        e = self.calc("elasticity", "q1=100; q2=90; p1=50000; p2=55000")["hasil"]
        self.assertAlmostEqual(e["elastisitas"], -1.1052631579, places=9)
        pc = self.calc("price_change", "price=100; volume=1000; unit_cost=60; price_change_pct=-10; elasticity_value=-1,5")
        self.assertEqual(pc["hasil"]["volume_baru"], 1150)
        self.assertEqual(pc["hasil"]["perubahan_volume_impas_pct"], 33.3333333333)
        self.assertEqual(self.calc("promo_breakeven_uplift", "discount_pct=10; margin_pct=30")["hasil"]["uplift_minimum_pct"], 50)
        self.assertAlmostEqual(self.calc("cagr", "start_value=100; end_value=121; years=2")["hasil"]["cagr_pct"], 10, places=9)

    def test_research_and_customer(self):
        self.assertEqual(self.calc("sample_size", "population=50980")["hasil"]["sampel_minimum"], 382)
        self.assertEqual(self.calc("clv", "margin_per_period=100; retention_pct=80; discount_pct=10")["hasil"]["clv"],
                         266.6666666667)
        m = self.calc("market_size_lubricant", "vehicles=1000000; services_per_year=4; liters_per_service=0,8; "
                                               "price_per_liter=60.000")["hasil"]
        self.assertEqual((m["volume_liter"], m["volume_kl"], m["nilai_pasar"]), (3200000, 3200, 192000000000))

    def test_sensitivity(self):
        res = self.calc("price_change", "price=100; volume=1000; unit_cost=60; price_change_pct=0; elasticity_value=-1",
                        variasi="price_change_pct=-10,0,10")
        self.assertEqual([r["price_change_pct"] for r in res["sensitivitas"]], [-10, 0, 10])
        self.assertEqual(res["sensitivitas"][1]["perubahan_margin"], 0)

    def test_errors_are_friendly(self):
        for rumus, nilai in (("roas", "revenue=10; ad_spend=0"), ("roas", "revenue=10"), ("tidak_ada", "a=1"),
                             ("roas", "revenue=sepuluh; ad_spend=1"), ("break_even", "fixed_cost=1; price=5; variable_cost=9")):
            res = self.calc(rumus, nilai)
            self.assertEqual(res["status"], "invalid", (rumus, nilai))
            self.assertNotIn("Traceback", res["message"])
        self.assertIn("parameter", self.calc("roas", ""))
        self.assertEqual(len(self.calc("", "")["katalog"]), len(bc.FORMULAS))

    def test_number_parsing(self):
        self.assertEqual(bc.to_num("Rp 65.129"), 65129)
        self.assertEqual(bc.to_num("1,5"), 1.5)
        self.assertEqual(bc.to_num("1.234.567,89"), 1234567.89)
        self.assertEqual(bc.to_num("2,5 miliar"), 2.5e9)
        self.assertEqual(bc.to_num("25%"), 25)
        self.assertEqual(bc.parse_values("a=1, b=2; c=3,5"), {"a": 1, "b": 2, "c": 3.5})


class WebResearchTest(unittest.TestCase):
    def test_disabled(self):
        with mock.patch("library_agent.config.live", return_value=False):
            self.assertEqual(bt.riset_web("tren oli", tool_context=CTX)["status"], "unavailable")

    def test_failure_is_polite(self):
        with mock.patch("library_agent.config.live", return_value=True), \
                mock.patch("library_agent.web_research.search", side_effect=RuntimeError("429 RESOURCE_EXHAUSTED")):
            res = bt.riset_web("tren oli", tool_context=CTX)
        self.assertEqual(res["status"], "error")
        self.assertNotIn("429", res["message"])

    def test_success_extracts_sources(self):
        web = NS(uri="https://gaikindo.or.id/x", title="gaikindo.or.id", domain="gaikindo.or.id")
        resp = NS(text="Penjualan mobil 2026 ...", candidates=[NS(grounding_metadata=NS(
            web_search_queries=["penjualan mobil 2026"], grounding_chunks=[NS(web=web), NS(web=web)]))])
        client = NS(models=NS(generate_content=lambda **k: resp))
        from google.genai import types
        with mock.patch("library_agent.config.live", return_value=True), \
                mock.patch.object(types, "Tool", NS, create=True), \
                mock.patch.object(types, "GoogleSearch", NS, create=True), \
                mock.patch.object(types, "GenerateContentConfig", NS, create=True), \
                mock.patch("library_agent.clients.genai_client", return_value=client), \
                mock.patch("library_agent.report_engine._record_gemini"):
            res = bt.riset_web("penjualan mobil 2026", tool_context=CTX)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["sumber"], [{"judul": "gaikindo.or.id", "url": "https://gaikindo.or.id/x"}])
        self.assertEqual(res["kueri"], ["penjualan mobil 2026"])


class WiringTest(unittest.TestCase):
    def test_tools_on_agents_and_routing(self):
        from library_agent import prompts
        from library_agent.subagents.business import business_agent
        from library_agent.subagents.data import data_agent
        from library_agent.subagents.files import file_agent
        from library_agent.subagents.report import report_agent

        names = lambda a: {t.__name__ for t in a.tools}  # noqa: E731
        core = {"muat_skill_bisnis", "kalkulator_bisnis", "daftar_skill_bisnis"}
        for agent in (business_agent, data_agent, file_agent, report_agent):
            self.assertTrue(core <= names(agent))
        self.assertIn("riset_web", names(business_agent))
        self.assertIn("ask_sellout_intelligence", names(business_agent))
        self.assertIn("business_agent", prompts.ROOT_INSTRUCTION)
        self.assertIn("muat_skill_bisnis", prompts.BUSINESS_INSTRUCTION)
        self.assertIn("kalkulator_bisnis", prompts.with_agent_name(prompts.DATA_INSTRUCTION)())
        self.assertNotIn("kalkulator_bisnis", prompts.with_agent_name(prompts.ROOT_INSTRUCTION, skills=False)())


if __name__ == "__main__":
    unittest.main()
