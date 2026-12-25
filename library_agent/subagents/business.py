"""Business sub-agent: analisis bisnis & strategi dengan 25 skill (marketing, intelligence, sales, strategi, pricing,
konsumen, kompetitor, laporan). Model berat (Claude, cadangan Argon) karena butuh penalaran kerangka; angka dari
alat Data Agent / kalkulator_bisnis / riset_web (diperiksa verify_numbers)."""
from google.adk.agents import LlmAgent

from ..callbacks import capture_uploads, data_after_agent, sanitize_request, verify_numbers
from ..llm import make_heavy_model
from ..prompts import BUSINESS_INSTRUCTION, with_agent_name
from ..tools.business_tools import BUSINESS_TOOLS, WEB_TOOLS
from ..tools.chart_insight_tools import CHART_INSIGHT_TOOLS
from ..tools.data_tools import DATA_TOOLS
from ..tools.doc_tools import DOC_TOOLS
from ..tools.file_tools import periksa_angka
from ..tools.insight_tools import list_insights
from ..tools.strategy_tools import STRATEGY_TOOLS
from ..tools.visual_report_tools import VISUAL_TOOLS
from ..usage import budget_guard, budget_notice, chain, chain_before, record_model_usage

business_agent = LlmAgent(
    name="business_agent",
    model=make_heavy_model(),
    description=(
        "Analisis bisnis & strategi: STP, performa campaign, marketing mix, budget & ROI, market sizing, riset tren dari "
        "web, desain riset, sales pipeline & forecasting, channel/distributor, negosiasi, SWOT/Five Forces/PESTEL/"
        "Ansoff/BCG, model finansial, root cause, GTM, elastisitas & penetapan harga, promo, persona/journey, "
        "cohort/churn/CLV, suara konsumen, benchmark kompetitor, battlecard; perhitungan bisnis dihitung kode."
    ),
    instruction=with_agent_name(BUSINESS_INSTRUCTION, uploads=True, skills=False),
    tools=[*BUSINESS_TOOLS, *WEB_TOOLS, *DATA_TOOLS, *CHART_INSIGHT_TOOLS, *STRATEGY_TOOLS, *DOC_TOOLS,
           *VISUAL_TOOLS, list_insights, periksa_angka],
    before_agent_callback=capture_uploads,
    before_model_callback=chain_before(budget_guard, sanitize_request),
    after_model_callback=chain(record_model_usage, verify_numbers, budget_notice),
    after_agent_callback=data_after_agent,
    disallow_transfer_to_parent=True,
)
