"""Kalkulator bisnis deterministik untuk skill analisis bisnis (angka dihitung kode, bukan model).

Setiap rumus: fungsi murni + daftar parameter + satuan hasil. Input persentase ditulis dalam PERSEN (25 = 25%).
Hasil TIDAK dibulatkan (hanya dibersihkan dari sisa floating point di 10 desimal). `hitung()` dipakai tool
`kalkulator_bisnis`; `variasi` menghasilkan tabel sensitivitas (satu parameter diubah-ubah).
"""
from __future__ import annotations

import math
import re
from typing import Any, Callable


class CalcError(ValueError):
    """Input tidak sah (pesan ramah, tanpa istilah teknis)."""


def _div(a: float, b: float, what: str = "pembagi") -> float:
    if b == 0:
        raise CalcError(f"{what} tidak boleh nol")
    return a / b


def _pct(x: float) -> float:
    return x / 100.0


# ------------------------------------------------------------------------------------------------ marketing
def ctr(clicks, impressions):
    return {"ctr_pct": _div(clicks, impressions, "impresi") * 100}


def cvr(conversions, clicks):
    return {"cvr_pct": _div(conversions, clicks, "klik") * 100}


def cpc(spend, clicks):
    return {"cpc": _div(spend, clicks, "klik")}


def cpl(spend, leads):
    return {"cpl": _div(spend, leads, "lead")}


def cac(spend, new_customers):
    return {"cac": _div(spend, new_customers, "pelanggan baru")}


def roas(revenue, ad_spend):
    return {"roas_x": _div(revenue, ad_spend, "biaya iklan")}


def marketing_roi(incremental_margin, spend):
    return {"roi_pct": _div(incremental_margin - spend, spend, "biaya") * 100,
            "laba_bersih_marketing": incremental_margin - spend}


def funnel(impressions, clicks, leads, orders):
    """Konversi tiap tahap funnel + kebocoran terbesar."""
    steps = [("impresi→klik", impressions, clicks), ("klik→lead", clicks, leads), ("lead→order", leads, orders)]
    out = {f"konversi_{n}_pct": _div(b, a, n) * 100 for n, a, b in steps}
    worst = min(steps, key=lambda s: _div(s[2], s[1]))
    out["konversi_total_pct"] = _div(orders, impressions, "impresi") * 100
    out["tahap_terlemah"] = worst[0]
    return out


def ltv_cac(clv_value, cac_value):
    return {"rasio_ltv_cac_x": _div(clv_value, cac_value, "CAC")}


# ---------------------------------------------------------------------------------------- intelligence
def market_size(buyers, purchases_per_year, price):
    return {"nilai_pasar": buyers * purchases_per_year * price, "jumlah_transaksi": buyers * purchases_per_year}


def market_size_lubricant(vehicles, services_per_year, liters_per_service, price_per_liter=0):
    """Bottom-up pelumas: populasi kendaraan × frekuensi ganti oli × liter per ganti (× harga/L)."""
    vol = vehicles * services_per_year * liters_per_service
    out = {"volume_liter": vol, "volume_kl": vol / 1000}
    if price_per_liter:
        out["nilai_pasar"] = vol * price_per_liter
    return out


def tam_sam_som(tam, sam_pct, som_pct):
    sam = tam * _pct(sam_pct)
    return {"tam": tam, "sam": sam, "som": sam * _pct(som_pct)}


def cagr(start_value, end_value, years):
    if start_value <= 0 or end_value < 0 or years <= 0:
        raise CalcError("nilai awal harus > 0 dan jumlah tahun > 0")
    return {"cagr_pct": ((end_value / start_value) ** (1 / years) - 1) * 100}


def growth(previous, current):
    return {"pertumbuhan_pct": _div(current - previous, previous, "nilai periode lalu") * 100,
            "selisih": current - previous}


def share(part, total):
    return {"porsi_pct": _div(part, total, "total") * 100}


def sample_size(population, margin_error_pct=5, confidence_pct=95, proportion_pct=50):
    """Ukuran sampel proporsi (Cochran + koreksi populasi terbatas)."""
    z = {90: 1.6449, 95: 1.96, 99: 2.5758}.get(int(confidence_pct))
    if z is None:
        raise CalcError("tingkat kepercayaan yang didukung: 90, 95, atau 99")
    p, e = _pct(proportion_pct), _pct(margin_error_pct)
    n0 = z * z * p * (1 - p) / (e * e)
    n = n0 / (1 + (n0 - 1) / population) if population else n0
    return {"sampel_tanpa_koreksi": n0, "sampel_minimum": math.ceil(n)}


# ------------------------------------------------------------------------------------------------- sales
def win_rate(won, closed):
    return {"win_rate_pct": _div(won, closed, "deal tertutup") * 100}


def sales_velocity(opportunities, avg_deal_value, win_rate_pct, cycle_days):
    return {"velocity_per_hari": _div(opportunities * avg_deal_value * _pct(win_rate_pct), cycle_days, "siklus")}


def pipeline_coverage(pipeline_value, target):
    return {"coverage_x": _div(pipeline_value, target, "target")}


def weighted_pipeline(value, probability_pct):
    return {"nilai_tertimbang": value * _pct(probability_pct)}


def sell_through(sell_out, opening_stock, sell_in):
    return {"sell_through_pct": _div(sell_out, opening_stock + sell_in, "stok awal + sell-in") * 100,
            "stok_akhir": opening_stock + sell_in - sell_out}


def stock_cover(stock, avg_sell_out_per_period):
    return {"stock_cover_periode": _div(stock, avg_sell_out_per_period, "rata-rata sell-out")}


def coverage(active_outlets, universe_outlets):
    return {"coverage_pct": _div(active_outlets, universe_outlets, "universe outlet") * 100}


def outlet_productivity(volume, active_outlets):
    return {"volume_per_outlet": _div(volume, active_outlets, "outlet aktif")}


def achievement(actual, target):
    return {"pencapaian_pct": _div(actual, target, "target") * 100, "gap": actual - target}


def forecast_error(actual, forecast):
    return {"error": forecast - actual, "ape_pct": abs(_div(forecast - actual, actual, "aktual")) * 100}


# ------------------------------------------------------------------------------------- strategi & finansial
def contribution_margin(price, variable_cost):
    cm = price - variable_cost
    return {"margin_kontribusi": cm, "margin_kontribusi_pct": _div(cm, price, "harga") * 100}


def break_even(fixed_cost, price, variable_cost):
    if price <= variable_cost:
        raise CalcError("harga harus di atas biaya variabel")
    units = fixed_cost / (price - variable_cost)
    return {"bep_unit": units, "bep_nilai": units * price}


def profit(volume, price, variable_cost, fixed_cost=0):
    rev = volume * price
    cm = volume * (price - variable_cost)
    return {"pendapatan": rev, "margin_kontribusi": cm, "laba": cm - fixed_cost,
            "margin_laba_pct": _div(cm - fixed_cost, rev, "pendapatan") * 100}


def payback(investment, cash_flow_per_period):
    return {"payback_periode": _div(investment, cash_flow_per_period, "arus kas per periode")}


def npv(rate_pct, initial_investment, cf1=0, cf2=0, cf3=0, cf4=0, cf5=0):
    r = _pct(rate_pct)
    flows = [cf1, cf2, cf3, cf4, cf5]
    return {"npv": -initial_investment + sum(c / (1 + r) ** (i + 1) for i, c in enumerate(flows))}


# ------------------------------------------------------------------------------------------------ pricing
def elasticity(q1, q2, p1, p2):
    """Elastisitas harga busur (midpoint)."""
    e = _div(_div(q2 - q1, (q1 + q2) / 2), _div(p2 - p1, (p1 + p2) / 2, "perubahan harga"))
    return {"elastisitas": e, "sifat": "elastis" if abs(e) > 1 else "inelastis"}


def price_change(price, volume, unit_cost, price_change_pct, elasticity_value):
    """Dampak perubahan harga ke volume, pendapatan, margin + perubahan volume impas."""
    p2 = price * (1 + _pct(price_change_pct))
    v2 = volume * (1 + elasticity_value * _pct(price_change_pct))
    m1, m2 = (price - unit_cost) * volume, (p2 - unit_cost) * v2
    if p2 <= unit_cost:
        raise CalcError("harga baru di bawah biaya per unit")
    be = -_pct(price_change_pct) * price / (p2 - unit_cost) * 100
    return {"harga_baru": p2, "volume_baru": v2, "pendapatan_awal": price * volume, "pendapatan_baru": p2 * v2,
            "margin_awal": m1, "margin_baru": m2, "perubahan_margin": m2 - m1,
            "perubahan_volume_impas_pct": be}


def cost_plus(unit_cost, markup_pct):
    p = unit_cost * (1 + _pct(markup_pct))
    return {"harga": p, "margin_pct_dari_harga": _div(p - unit_cost, p) * 100}


def margin_to_price(unit_cost, target_margin_pct):
    if target_margin_pct >= 100:
        raise CalcError("target margin harus di bawah 100%")
    return {"harga": unit_cost / (1 - _pct(target_margin_pct))}


def price_per_liter(price, pack_liter):
    return {"harga_per_liter": _div(price, pack_liter, "isi kemasan")}


def price_index(own_price, competitor_price):
    """Indeks harga (100 = setara) + gap % (negatif = kita lebih murah)."""
    return {"indeks_harga": _div(own_price, competitor_price, "harga kompetitor") * 100,
            "gap_pct": _div(own_price - competitor_price, competitor_price) * 100}


def promo_uplift(base_units, promo_units):
    return {"uplift_unit": promo_units - base_units, "uplift_pct": _div(promo_units - base_units, base_units, "baseline") * 100}


def promo_profit(base_units, promo_units, base_margin, promo_margin, cannibalised_margin=0, promo_cost=0):
    inc = promo_units * promo_margin - base_units * base_margin - cannibalised_margin - promo_cost
    return {"laba_inkremental": inc, "untung": inc > 0}


def promo_breakeven_uplift(discount_pct, margin_pct):
    """Uplift volume minimum agar diskon tidak menurunkan margin (margin dalam % dari harga)."""
    if discount_pct >= margin_pct:
        raise CalcError("diskon ≥ margin: promo selalu rugi per unit")
    return {"uplift_minimum_pct": _div(discount_pct, margin_pct - discount_pct) * 100}


# ----------------------------------------------------------------------------------------------- consumer
def clv(margin_per_period, retention_pct, discount_pct=0):
    """Nilai arus margin mulai periode berikutnya (retensi & diskonto konstan)."""
    r, d = _pct(retention_pct), _pct(discount_pct)
    return {"clv": margin_per_period * _div(r, 1 + d - r, "1 + diskonto − retensi")}


def churn(lost_customers, customers_start):
    c = _div(lost_customers, customers_start, "pelanggan awal") * 100
    return {"churn_pct": c, "retensi_pct": 100 - c}


def nps(promoters, passives, detractors):
    t = promoters + passives + detractors
    return {"nps": _div(promoters - detractors, t, "jumlah responden") * 100}


FORMULAS: dict[str, tuple[Callable[..., dict], str]] = {
    "ctr": (ctr, "CTR = klik ÷ impresi"), "cvr": (cvr, "Conversion rate = konversi ÷ klik"),
    "cpc": (cpc, "Biaya per klik"), "cpl": (cpl, "Biaya per lead"), "cac": (cac, "Customer acquisition cost"),
    "roas": (roas, "ROAS = revenue ÷ biaya iklan"), "marketing_roi": (marketing_roi, "ROI = (margin inkremental − biaya) ÷ biaya"),
    "funnel": (funnel, "Konversi tiap tahap funnel + tahap terlemah"), "ltv_cac": (ltv_cac, "Rasio CLV ÷ CAC"),
    "market_size": (market_size, "Nilai pasar = pembeli × frekuensi × harga"),
    "market_size_lubricant": (market_size_lubricant, "Pasar pelumas bottom-up: kendaraan × ganti oli/tahun × liter"),
    "tam_sam_som": (tam_sam_som, "SAM = TAM × %; SOM = SAM × %"), "cagr": (cagr, "Compound annual growth rate"),
    "growth": (growth, "Pertumbuhan periode ke periode"), "share": (share, "Porsi/kontribusi %"),
    "sample_size": (sample_size, "Ukuran sampel survei (proporsi)"),
    "win_rate": (win_rate, "Win rate = menang ÷ deal tertutup"), "sales_velocity": (sales_velocity, "Sales velocity per hari"),
    "pipeline_coverage": (pipeline_coverage, "Pipeline ÷ target"), "weighted_pipeline": (weighted_pipeline, "Nilai × probabilitas"),
    "sell_through": (sell_through, "Sell-out ÷ (stok awal + sell-in)"), "stock_cover": (stock_cover, "Stok ÷ sell-out rata-rata"),
    "coverage": (coverage, "Outlet aktif ÷ universe outlet"), "outlet_productivity": (outlet_productivity, "Volume per outlet aktif"),
    "achievement": (achievement, "Aktual ÷ target"), "forecast_error": (forecast_error, "Error & APE forecast"),
    "contribution_margin": (contribution_margin, "Harga − biaya variabel"), "break_even": (break_even, "Titik impas unit & nilai"),
    "profit": (profit, "P&L sederhana"), "payback": (payback, "Periode pengembalian"), "npv": (npv, "NPV hingga 5 periode"),
    "elasticity": (elasticity, "Elastisitas harga busur"), "price_change": (price_change, "Simulasi perubahan harga"),
    "cost_plus": (cost_plus, "Harga cost-plus"), "margin_to_price": (margin_to_price, "Harga dari target margin"),
    "price_per_liter": (price_per_liter, "Harga per liter"), "price_index": (price_index, "Indeks & gap harga vs kompetitor"),
    "promo_uplift": (promo_uplift, "Uplift promo"), "promo_profit": (promo_profit, "Laba inkremental promo"),
    "promo_breakeven_uplift": (promo_breakeven_uplift, "Uplift minimum agar diskon impas"),
    "clv": (clv, "Customer lifetime value"), "churn": (churn, "Churn & retensi"), "nps": (nps, "Net Promoter Score"),
}


def params_of(name: str) -> list[str]:
    import inspect

    fn = FORMULAS[name][0]
    return [p.name + ("" if p.default is inspect.Parameter.empty else f"={p.default}")
            for p in inspect.signature(fn).parameters.values()]


def catalog() -> list[dict[str, Any]]:
    return [{"rumus": k, "keterangan": d, "parameter": params_of(k)} for k, (_, d) in FORMULAS.items()]


def to_num(v: Any) -> float:
    """'150.000.000' / '1,5' / '25%' / 'Rp 65.129' / '1e6' -> float."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    s = str(v).strip().lower().replace("rp", "").replace("%", "").replace(" ", "").replace("−", "-")
    mult = 1.0
    for suf, m in (("miliar", 1e9), ("triliun", 1e12), ("juta", 1e6), ("jt", 1e6), ("rb", 1e3), ("ribu", 1e3)):
        if s.endswith(suf):
            s, mult = s[: -len(suf)], m
            break
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", s):
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", s):
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s) * mult
    except ValueError:
        raise CalcError(f"'{v}' bukan angka") from None


def parse_values(text: str) -> dict[str, float]:
    """'revenue=150.000.000; ad_spend=30 juta' -> {'revenue': 150000000.0, 'ad_spend': 30000000.0}."""
    out = {}
    for part in re.split(r"[;\n]+|,(?=\s*[A-Za-z_]+\s*[=:])", text or ""):
        if not part.strip():
            continue
        k, sep, v = part.partition("=") if "=" in part else part.partition(":")
        if not sep:
            raise CalcError(f"tulis sebagai nama=angka (bagian '{part.strip()}')")
        out[k.strip().lower().replace(" ", "_")] = to_num(v)
    return out


def _clean(v: Any) -> Any:
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            return None
        r = round(v, 10)
        return int(r) if r.is_integer() and abs(r) < 1e15 else r
    return v


def hitung(rumus: str, nilai: dict[str, float], variasi: str = "") -> dict[str, Any]:
    """Jalankan rumus. variasi 'param=a,b,c' -> tabel sensitivitas."""
    import inspect

    key = rumus.strip().lower().replace(" ", "_").replace("-", "_")
    if key not in FORMULAS:
        close = [k for k in FORMULAS if key[:3] in k]
        raise CalcError(f"rumus '{rumus}' tidak ada" + (f"; mungkin: {', '.join(close[:5])}" if close else ""))
    fn = FORMULAS[key][0]
    sig = inspect.signature(fn).parameters
    unknown = [k for k in nilai if k not in sig]
    missing = [n for n, p in sig.items() if p.default is inspect.Parameter.empty and n not in nilai]
    if unknown or missing:
        raise CalcError("parameter " + "; ".join(x for x in (
            f"belum diisi: {', '.join(missing)}" if missing else "",
            f"tidak dikenal: {', '.join(unknown)}" if unknown else "") if x)
            + f". Parameter rumus {key}: {', '.join(params_of(key))}")
    base = {k: _clean(v) for k, v in fn(**nilai).items()}
    out: dict[str, Any] = {"rumus": key, "keterangan": FORMULAS[key][1], "input": {k: _clean(v) for k, v in nilai.items()},
                           "hasil": base}
    if variasi.strip():
        name, _, vals = variasi.partition("=")
        name = name.strip().lower()
        if name not in sig:
            raise CalcError(f"parameter variasi '{name}' tidak ada di rumus {key}")
        rows = []
        for raw in [x for x in re.split(r"[;|]", vals) if x.strip()] if ";" in vals or "|" in vals else vals.split(","):
            v = to_num(raw)
            try:
                res = {k: _clean(x) for k, x in fn(**{**nilai, name: v}).items()}
            except CalcError as exc:
                res = {"catatan": str(exc)}
            rows.append({name: _clean(v), **res})
        out["sensitivitas"] = rows[:25]
    return out
