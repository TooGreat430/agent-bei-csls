"""Analisis silang RETAIL (harga) × PLANOGRAM (rak) — "Competitive Battlefield".

Hanya kombinasi Retail × Planogram yang didukung (Industri tidak punya kunci produk yang sama).
Kunci gabung: KIMAP (retail) = PAIR_KIMAP (planogram). Semua angka dihitung di sini dengan pandas.

Per KIMAP (head-to-head PTPL vs kompetitor utama = brand kompetitor dengan carry terbesar di KIMAP itu):
- HARGA (sudut pandang customer): keunggulan harga jual = (HJ/L kompetitor − HJ/L PTPL) / HJ/L kompetitor × 100.
  Pembanding = brand head-to-head bila sampel harganya cukup, selain itu rata-rata kompetitor di KIMAP yang sama.
  ✓ jika PTPL lebih murah.
- EKONOMI OUTLET: gap margin/L = margin PTPL − margin kompetitor. ✓ jika ≥ 0.
- TOV/L (Total Outlet Value, komersial) = (margin survei + trade promo + loyalty) / liter; ditampilkan per KIMAP
  (PTPL, kompetitor, gap) sebagai informasi — tidak mengubah status.
- PLANOGRAM: rasio carry PTPL/kompetitor ≥ ambang (default 70%) DAN gap AV ≥ 0 -> ✓.
- Status: Pemenang Kompetitif · Gap Eksekusi · Gap Ekonomi · Gap Ekonomi + Eksekusi · Gap Harga ·
  Double Jeopardy (harga ✕ dan planogram ✕) · Data harga belum tersedia.
Kategori (Segmen × Usage × Viskositas): exposure semua brand, AV, leader; tanpa PTPL = WHITE SPACE.
Momentum kompetitor (kuartal pembanding → berjalan): TRUE THREAT (outlet ↑, AV ↑), DISTRIBUTION THREAT (outlet ↑,
AV tidak naik), CONVERSION WINDOW (outlet ↓, AV ↓), selain itu MONITOR.
Carry outlet = exposure, BUKAN market share. Data survei = asosiasi, bukan sebab-akibat.
"""
from __future__ import annotations

import logging
import math
import re
from typing import Any

import pandas as pd

from .planogram_data import SR_ORDER, _r

logger = logging.getLogger(__name__)

SOURCE_LABEL = "Survey Response Report Retail × Planogram Marketing Intelligence (VM_PLANOGRAM)"
STATUSES = ["Pemenang Kompetitif", "Gap Eksekusi", "Gap Ekonomi", "Gap Ekonomi + Eksekusi", "Gap Harga",
            "Double Jeopardy", "Data harga belum tersedia"]
STATUS_CLS = {"Pemenang Kompetitif": "h2c", "Gap Eksekusi": "h3c", "Gap Ekonomi": "h3c",
              "Gap Ekonomi + Eksekusi": "h4c", "Gap Harga": "h4c", "Double Jeopardy": "h5c"}
SEG_ORDER = ["MCO", "PCO", "COMMERCIAL"]

RETAIL_SQL = """
WITH base AS (
  SELECT
    SUBSTR(CAST(DT_PR AS STRING), 1, 10) AS D,
    CONCAT('SR', REGEXP_REPLACE(CAST(SALES_REGION_CUSTOMER AS STRING), r'\\.0$', '')) AS SR,
    UPPER(TRIM(CAST(SEGMENT AS STRING))) AS SEGMENT, UPPER(TRIM(CAST(USED_FOR AS STRING))) AS USAGE,
    UPPER(TRIM(CAST(VISCOSITY AS STRING))) AS VISCOSITY, TRIM(CAST(KIMAP AS STRING)) AS KIMAP,
    UPPER(TRIM(BRAND)) AS BRAND, UPPER(TRIM(QNR)) AS QNR,
    SAFE_DIVIDE(CAST(HARGA_JUAL AS FLOAT64), {content}) AS HJ_L,
    SAFE_DIVIDE(CAST(HTO AS FLOAT64), {content}) AS HTO_L,
    SAFE_DIVIDE(CAST(MARGIN_SURVEY AS FLOAT64), {content}) AS MARG_L,
    {tov} AS TOV_L,
    SAFE_DIVIDE(SAFE_CAST(HET AS FLOAT64), {content}) AS HET_L,
    SAFE_DIVIDE(SAFE_CAST(HARGA_TEBUS AS FLOAT64), {content}) AS HT_L
  FROM `{table}`
  WHERE AVAILABILITY = '1' AND OUTLIER_HTO = 'DATA USE' AND OUTLIER_HET = 'DATA USE'
    AND KIMAP IS NOT NULL AND {content} > 0
    AND (SUBSTR(CAST(DT_PR AS STRING), 1, 10) BETWEEN @a_start AND @a_end
         OR SUBSTR(CAST(DT_PR AS STRING), 1, 10) BETWEEN @b_start AND @b_end)
)
SELECT IF(D BETWEEN @a_start AND @a_end, 'A', 'B') AS PERIOD, SR, SEGMENT, USAGE, VISCOSITY, KIMAP, BRAND, QNR,
  SUM(HJ_L) AS S_HJ, COUNT(HJ_L) AS N_HJ, SUM(HTO_L) AS S_HTO, COUNT(HTO_L) AS N_HTO,
  SUM(MARG_L) AS S_MARG, COUNT(MARG_L) AS N_MARG, SUM(TOV_L) AS S_TOV, COUNT(TOV_L) AS N_TOV,
  SUM(HET_L) AS S_HET, COUNT(HET_L) AS N_HET, SUM(HT_L) AS S_HT, COUNT(HT_L) AS N_HT
FROM base
GROUP BY PERIOD, SR, SEGMENT, USAGE, VISCOSITY, KIMAP, BRAND, QNR
"""
PRICE_COLS = ["PERIOD", "SR", "SEGMENT", "USAGE", "VISCOSITY", "KIMAP", "BRAND", "QNR",
              "S_HJ", "N_HJ", "S_HTO", "N_HTO", "S_MARG", "N_MARG", "S_TOV", "N_TOV",
              "S_HET", "N_HET", "S_HT", "N_HT"]   # 1 Jan: HET & Harga Tebus per liter (kolom saja, tanpa bagian baru)
TOV_SQL = ("SAFE_DIVIDE(SAFE_CAST(MARGIN_SURVEY AS FLOAT64) + IFNULL(SAFE_CAST(TRADE_PROMO AS FLOAT64), 0) "
           "+ IFNULL(SAFE_CAST(LOYALTY AS FLOAT64), 0), {content})")


# ==========================================================================
# Ambil data
# ==========================================================================
def fetch_retail(period_a: dict, period_b: dict | None, table: str) -> pd.DataFrame:
    from google.cloud import bigquery

    from .clients import bigquery_client
    from .price_data import VALID_CONTENT_SQL, normalize_rows

    if not re.fullmatch(r"[A-Za-z0-9_.\-]+", table):
        raise ValueError("Nama tabel tidak valid.")
    pb = period_b or {"start": "0000-00-00", "end": "0000-00-00"}
    params = [bigquery.ScalarQueryParameter(n, "STRING", v) for n, v in (
        ("a_start", period_a["start"]), ("a_end", period_a["end"]), ("b_start", pb["start"]), ("b_end", pb["end"]))]
    def run(tov: str):
        sql = RETAIL_SQL.format(table=table, content=VALID_CONTENT_SQL, tov=tov)
        job = bigquery_client().query(sql, job_config=bigquery.QueryJobConfig(query_parameters=params))
        return pd.DataFrame(normalize_rows([dict(r.items()) for r in job.result()]), columns=PRICE_COLS)

    try:
        return run(TOV_SQL.format(content=VALID_CONTENT_SQL))
    except Exception as exc:  # noqa: BLE001  (kolom TRADE_PROMO/LOYALTY tidak ada -> tanpa TOV)
        if "Unrecognized name" not in str(exc):
            raise
        logger.warning("Kolom TOV tidak tersedia di %s; battlefield tanpa TOV: %s", table, str(exc)[:160])
        return run("CAST(NULL AS FLOAT64)")


def retail_rows_from_frame(prepared: pd.DataFrame, period_a: dict, period_b: dict | None) -> pd.DataFrame:
    """Frame retail (sudah di-prepare data_engine) -> baris agregat seperti fetch_retail()."""
    from .data_engine import PlanError, _col, region_number

    c = lambda n: _col(prepared, n)  # noqa: E731
    need = ["DT_PR", "SALES_REGION_CUSTOMER", "SEGMENT", "VISCOSITY", "KIMAP", "BRAND"]
    missing = [n for n in need if not c(n)] + [n for n in ("HJ_L",) if n not in prepared.columns]
    if missing:
        raise PlanError(f"File retail tidak lengkap untuk analisis silang (kolom hilang: {', '.join(missing)}).")
    d = prepared.copy()
    day = d[c("DT_PR")].astype(str).str.slice(0, 10)
    in_a = day.between(period_a["start"], period_a["end"])
    in_b = day.between(period_b["start"], period_b["end"]) if period_b else pd.Series(False, index=d.index)
    d = d[in_a | in_b].copy()
    out = pd.DataFrame({
        "PERIOD": in_a[d.index].map({True: "A", False: "B"}),
        "SR": "SR" + region_number(d[c("SALES_REGION_CUSTOMER")]),
        "SEGMENT": d[c("SEGMENT")].astype(str).str.strip().str.upper(),
        "USAGE": d[c("USED_FOR")].astype(str).str.strip().str.upper() if c("USED_FOR") else "",
        "VISCOSITY": d[c("VISCOSITY")].astype(str).str.strip().str.upper(),
        "KIMAP": d[c("KIMAP")].astype(str).str.strip().str.replace(r"\.0$", "", regex=True),
        "BRAND": d[c("BRAND")].astype(str).str.strip().str.upper(),
        "QNR": d[c("QNR")].astype(str).str.strip().str.upper() if c("QNR") else "",
        "HJ": d["HJ_L"], "HTO": d["HTO_L"] if "HTO_L" in d else float("nan"),
        "MARG": d["MARG_L"] if "MARG_L" in d else float("nan"),
        "TOV": (d["TOV"] / d["CONTENT_VALID"]) if "TOV" in d and "CONTENT_VALID" in d else float("nan"),
        "HET": d["HET_L"] if "HET_L" in d else float("nan"), "HT": d["HT_L"] if "HT_L" in d else float("nan")})
    g = out.groupby(PRICE_COLS[:8], dropna=False)
    agg = g.agg(S_HJ=("HJ", "sum"), N_HJ=("HJ", "count"), S_HTO=("HTO", "sum"), N_HTO=("HTO", "count"),
                S_MARG=("MARG", "sum"), N_MARG=("MARG", "count"), S_TOV=("TOV", "sum"),
                N_TOV=("TOV", "count"), S_HET=("HET", "sum"), N_HET=("HET", "count"),
                S_HT=("HT", "sum"), N_HT=("HT", "count")).reset_index()
    return agg[PRICE_COLS]


# ==========================================================================
# Helper perhitungan
# ==========================================================================
def _mean(df: pd.DataFrame, metric: str) -> tuple[float | None, int]:
    if f"N_{metric}" not in df:
        return None, 0
    n = int(df[f"N_{metric}"].sum()) if not df.empty else 0
    return (_r(df[f"S_{metric}"].sum() / n, 0) if n else None), n


def _seg_label(seg: str, usage: str = "", visc: str = "") -> str:
    s = {"COMMERCIAL": "Commercial"}.get(str(seg).upper(), str(seg).upper())
    u = str(usage or "").title()
    return " ".join(x for x in (s, u, str(visc or "")) if x and x != "Nan")


def _threat(d_carry: int | None, d_av: float | None) -> str:
    if d_carry is None:
        return "n/a"
    if d_carry > 0 and (d_av or 0) > 0:
        return "TRUE THREAT"
    if d_carry > 0:
        return "DISTRIBUTION THREAT"
    if d_carry < 0 and (d_av or 0) < 0:
        return "CONVERSION WINDOW"
    return "MONITOR"


def classify(price_ok: bool | None, eco_ok: bool | None, plan_ok: bool) -> str:
    if price_ok is None:
        return "Data harga belum tersedia"
    if price_ok and plan_ok:
        return "Gap Ekonomi" if eco_ok is False else "Pemenang Kompetitif"
    if price_ok:
        return "Gap Ekonomi + Eksekusi" if eco_ok is False else "Gap Eksekusi"
    return "Gap Harga" if plan_ok else "Double Jeopardy"


def _momentum(A: pd.DataFrame, B: pd.DataFrame, min_base: int) -> list[dict]:
    """Momentum kompetitor per brand × series × KIMAP (outlet unik & AV)."""
    out = []
    ca, cb = A[~A["IS_PTPL"] & A["PAIR_KIMAP"].notna()], B[~B["IS_PTPL"] & B["PAIR_KIMAP"].notna()]
    if ca.empty or cb.empty:
        return out
    ga = ca.groupby(["BRAND", "SERIES", "PAIR_KIMAP"]).agg(out_a=("OUTLET_ID", "nunique"), av_a=("AV", "mean"))
    gb = cb.groupby(["BRAND", "SERIES", "PAIR_KIMAP"]).agg(out_b=("OUTLET_ID", "nunique"), av_b=("AV", "mean"))
    m = ga.join(gb, how="inner").reset_index()
    m = m[m["out_b"] >= min_base]
    ptpl = A[A["IS_PTPL"] & A["PAIR_KIMAP"].notna()].groupby("PAIR_KIMAP")["SERIES"].agg(
        lambda s: s.value_counts().index[0])
    seg = A[A["PAIR_KIMAP"].notna()].groupby("PAIR_KIMAP")["SEGMENT"].agg(lambda s: s.value_counts().index[0])
    for r in m.itertuples(index=False):
        d = int(r.out_a - r.out_b)
        dav = _r(r.av_a - r.av_b, 2)
        out.append({"brand": r.BRAND, "series": r.SERIES, "kimap": r.PAIR_KIMAP, "segmen": seg.get(r.PAIR_KIMAP, ""),
                    "ptpl_h2h": str(ptpl.get(r.PAIR_KIMAP)).title() if r.PAIR_KIMAP in ptpl.index else None,
                    "out_b": int(r.out_b), "out_a": int(r.out_a), "delta": d, "growth_pct": _r(d / r.out_b * 100),
                    "delta_av": dav, "type": _threat(d, dav)})
    return out


# ==========================================================================
# Dataset
# ==========================================================================
def build_dataset(plan_rows: pd.DataFrame, price_rows: pd.DataFrame, period_a: dict, period_b: dict | None,
                  ratio_line: float = 70, min_price_n: int = 10, min_carry: int = 30,
                  notes: dict | None = None, so_mix: dict | None = None) -> dict[str, Any]:  # noqa: C901
    eng = plan_rows[plan_rows["IS_OLI_MESIN"].fillna(False).astype(bool)].copy() if not plan_rows.empty else plan_rows
    for col in ("SERIES", "BRAND"):
        if col in eng:
            eng[col] = eng[col].astype(str)
    A = eng[eng["PERIOD"] == "A"]
    B = eng[eng["PERIOD"] == "B"]
    PA = price_rows[price_rows["PERIOD"] == "A"] if not price_rows.empty else price_rows
    PB = price_rows[price_rows["PERIOD"] == "B"] if not price_rows.empty else price_rows
    has_b = period_b is not None and not B.empty
    ds: dict[str, Any] = {"period": {"a": period_a["label"], "b": period_b["label"] if period_b else None},
                          "has_b": has_b, "has_plan": not A.empty, "has_price": not PA.empty,
                          "source_label": SOURCE_LABEL, "ratio_line": ratio_line, "min_price_n": min_price_n,
                          "notes": dict(notes or {})}
    if A.empty:
        return ds

    # --- kategori (planogram) ---
    cats = []
    for (seg, usage, visc), g in A.groupby(["SEGMENT", "USAGE", "VISCOSITY"]):
        gb = B[(B["SEGMENT"] == seg) & (B["USAGE"] == usage) & (B["VISCOSITY"] == visc)] if has_b else B.iloc[0:0]
        expo_a, expo_b = int(g["OUTLET_ID"].nunique()), (int(gb["OUTLET_ID"].nunique()) if not gb.empty else None)
        brands = g.groupby("BRAND")["OUTLET_ID"].nunique().sort_values(ascending=False)
        ptpl = int(g[g["IS_PTPL"]]["OUTLET_ID"].nunique())
        av_a = _r(g["AV"].mean(), 2)
        av_b = _r(gb["AV"].mean(), 2) if not gb.empty else None
        cats.append({"segmen": seg, "usage": usage, "viscosity": str(visc), "label": _seg_label(seg, usage, visc),
                     "exposure": expo_a, "exposure_b": expo_b,
                     "delta_pct": _r((expo_a - expo_b) / expo_b * 100) if expo_b else None,
                     "av": av_a, "delta_av": _r(av_a - av_b, 2) if av_a is not None and av_b is not None else None,
                     "leader": brands.index[0] if len(brands) else None, "leader_carry": int(brands.iloc[0]) if len(brands) else 0,
                     "second": brands.index[1] if len(brands) > 1 else None,
                     "second_carry": int(brands.iloc[1]) if len(brands) > 1 else None,
                     "ptpl_carry": ptpl, "white_space": ptpl == 0, "small": expo_a < min_carry})
    cats.sort(key=lambda c: -c["exposure"])
    ds["categories"] = cats
    ds["white_space"] = [c for c in cats if c["white_space"] and not c["small"]]

    # --- harga nasional per KIMAP × brand ---
    def price_for(P: pd.DataFrame, kimap: str, brand: str | None, comp_avg: bool = False) -> dict:
        if P.empty:
            return {}
        k = P[P["KIMAP"] == kimap]
        k = k[k["BRAND"] != "PERTAMINA"] if comp_avg else k[k["BRAND"] == brand]
        hj, n = _mean(k, "HJ")
        marg, nm = _mean(k, "MARG")
        hto, _ = _mean(k, "HTO")
        tov, nt = _mean(k, "TOV")
        het, _ = _mean(k, "HET")
        ht, _ = _mean(k, "HT")
        return {"hj": hj, "n": n, "marg": marg, "n_marg": nm, "hto": hto, "tov": tov, "n_tov": nt,
                "het": het, "harga_tebus": ht}

    def ptpl_name(kimap: str) -> str | None:
        k = PA[(PA["KIMAP"] == kimap) & (PA["BRAND"] == "PERTAMINA")] if not PA.empty else PA
        if k.empty:
            return None
        name = str(k.groupby("QNR")["N_HJ"].sum().sort_values(ascending=False).index[0])
        return re.sub(r"^PERTAMINA\s+", "", name.upper()).title()

    # --- pasangan head-to-head per KIMAP ---
    pairs = []
    ka = A[A["PAIR_KIMAP"].notna()]
    for kimap, g in ka.groupby("PAIR_KIMAP"):
        p, q = g[g["IS_PTPL"]], g[~g["IS_PTPL"]]
        if p.empty or q.empty:
            continue
        carry = q.groupby("BRAND")["OUTLET_ID"].nunique().sort_values(ascending=False)
        h2h = carry.index[0]
        hq = q[q["BRAND"] == h2h]
        cp, cc = int(p["OUTLET_ID"].nunique()), int(carry.iloc[0])
        av_p, av_c = _r(p["AV"].mean(), 2), _r(hq["AV"].mean(), 2)
        ratio = _r(cp / cc * 100) if cc else None
        av_gap = _r(av_p - av_c, 2) if av_p is not None and av_c is not None else None
        plan_ok = bool(ratio is not None and ratio >= ratio_line and av_gap is not None and av_gap >= 0)
        pp_, pc = price_for(PA, kimap, "PERTAMINA"), price_for(PA, kimap, h2h)
        basis = h2h
        if (pc.get("n") or 0) < min_price_n:
            pc, basis = price_for(PA, kimap, None, comp_avg=True), "rata-rata kompetitor KIMAP"
        price_ok = adv = None
        if pp_.get("hj") and pc.get("hj") and (pp_.get("n") or 0) >= min_price_n and (pc.get("n") or 0) >= min_price_n:
            adv = _r((pc["hj"] - pp_["hj"]) / pc["hj"] * 100)
            price_ok = adv > 0
        eco_gap = eco_ok = None
        if pp_.get("marg") is not None and pc.get("marg") is not None and pp_.get("n_marg") and pc.get("n_marg"):
            eco_gap = _r(pp_["marg"] - pc["marg"], 0)
            eco_ok = eco_gap >= 0
        # periode pembanding (momentum posisi)
        adv_b = av_gap_b = out_c_b = av_c_b = None
        if has_b:
            gb = B[B["PAIR_KIMAP"] == kimap]
            pb_, qb = gb[gb["IS_PTPL"]], gb[gb["BRAND"] == h2h]
            if not pb_.empty and not qb.empty:
                av_gap_b = _r(_r(pb_["AV"].mean(), 2) - _r(qb["AV"].mean(), 2), 2)
            if not qb.empty:
                out_c_b, av_c_b = int(qb["OUTLET_ID"].nunique()), _r(qb["AV"].mean(), 2)
            ppb = price_for(PB, kimap, "PERTAMINA")
            pcb = price_for(PB, kimap, h2h) if basis == h2h else price_for(PB, kimap, None, comp_avg=True)
            if ppb.get("hj") and pcb.get("hj") and (ppb.get("n") or 0) >= min_price_n and (pcb.get("n") or 0) >= min_price_n:
                adv_b = _r((pcb["hj"] - ppb["hj"]) / pcb["hj"] * 100)
        # sinyal regional: SR dengan carry & AV sama-sama lemah
        weak_sr = []
        for sr, gs in g.groupby("SR"):
            ps, qs = gs[gs["IS_PTPL"]], gs[gs["BRAND"] == h2h]
            if ps.empty or qs.empty:
                continue
            r_ = ps["OUTLET_ID"].nunique() / max(qs["OUTLET_ID"].nunique(), 1) * 100
            if r_ < ratio_line and ps["AV"].mean() < qs["AV"].mean():
                weak_sr.append(sr)
        d_out = (cc - out_c_b) if out_c_b is not None else None
        d_av = _r(av_c - av_c_b, 2) if av_c is not None and av_c_b is not None else None
        pairs.append({
            "kimap": str(kimap), "segmen": str(g["SEGMENT"].mode().iloc[0]), "usage": str(g["USAGE"].mode().iloc[0]),
            "viscosity": str(g["VISCOSITY"].mode().iloc[0]),
            "ptpl": ptpl_name(kimap) or str(p["SERIES"].mode().iloc[0]).title(),
            "h2h": h2h, "h2h_series": str(hq["SERIES"].mode().iloc[0]).title(), "price_basis": basis,
            "out_ptpl": cp, "out_comp": cc, "ratio": ratio, "av_ptpl": av_p, "av_comp": av_c, "av_gap": av_gap,
            "hj_ptpl": pp_.get("hj"), "hj_comp": pc.get("hj"), "n_price_ptpl": pp_.get("n", 0),
            "n_price_comp": pc.get("n", 0), "price_adv": adv, "price_ok": price_ok,
            "marg_ptpl": pp_.get("marg"), "marg_comp": pc.get("marg"), "eco_gap": eco_gap, "eco_ok": eco_ok,
            "tov_ptpl": pp_.get("tov"), "tov_comp": pc.get("tov"),
            "tov_gap": _r(pp_["tov"] - pc["tov"], 0) if pp_.get("tov") is not None and pc.get("tov") is not None
            else None,
            "plan_ok": plan_ok, "status": classify(price_ok, eco_ok, plan_ok),
            "price_adv_b": adv_b, "av_gap_b": av_gap_b,
            "price_adv_delta": _r(adv - adv_b) if adv is not None and adv_b is not None else None,
            "av_gap_delta": _r(av_gap - av_gap_b, 2) if av_gap is not None and av_gap_b is not None else None,
            "comp_delta_out": d_out, "comp_delta_av": d_av, "comp_threat": _threat(d_out, d_av),
            "weak_sr": weak_sr, "small": cp + cc < min_carry})
    pairs.sort(key=lambda x: -x["out_ptpl"])
    ds["pairs"] = pairs
    counts = {s: sum(1 for p in pairs if p["status"] == s) for s in STATUSES}
    ds["status_counts"] = counts
    ds["status_by_segment"] = {seg: {s: sum(1 for p in pairs if p["segmen"] == seg and p["status"] == s)
                                     for s in STATUSES} for seg in SEG_ORDER if any(p["segmen"] == seg for p in pairs)}

    # --- momentum kompetitor ---
    mom = _momentum(A, B, 30) if has_b else []
    ds["threats"] = sorted([m for m in mom if m["delta"] > 0], key=lambda m: -m["delta"])[:12]
    ds["conversion"] = sorted([m for m in mom if m["type"] == "CONVERSION WINDOW"], key=lambda m: m["delta"])[:6]

    # --- regional ---
    regions = []
    for sr in SR_ORDER:
        gs = ka[ka["SR"] == sr]
        if gs.empty:
            continue
        dw = {seg: 0 for seg in SEG_ORDER}
        for kimap, gk in gs.groupby("PAIR_KIMAP"):
            p, q = gk[gk["IS_PTPL"]], gk[~gk["IS_PTPL"]]
            if p.empty or q.empty:
                continue
            top = q.groupby("BRAND")["OUTLET_ID"].nunique().sort_values(ascending=False)
            hq = q[q["BRAND"] == top.index[0]]
            ratio = p["OUTLET_ID"].nunique() / max(int(top.iloc[0]), 1) * 100
            if ratio < ratio_line and p["AV"].mean() < hq["AV"].mean():
                seg = str(gk["SEGMENT"].mode().iloc[0])
                dw[seg] = dw.get(seg, 0) + 1
        top_threat = None
        if has_b:
            ms = _momentum(A[A["SR"] == sr], B[B["SR"] == sr], 10)
            ups = sorted([m for m in ms if m["delta"] > 0], key=lambda m: -m["delta"])
            top_threat = ups[0] if ups else None
            top_threats = ups[:2]
        else:
            top_threats = []
        regions.append({"sr": sr, "double_weakness": dw, "dw_total": sum(dw.values()), "top_threat": top_threat,
                        "top_threats": top_threats})
    ds["regions"] = regions

    # --- tambahan struktur laporan V7 (semua dihitung kode) ---
    ds["cat_leaders"] = _category_leaders(A, B, PA, cats, has_b, min_price_n)
    ds["so_mix"] = {"month": (so_mix or {}).get("month"), "source": (so_mix or {}).get("source"),
                    "available": bool((so_mix or {}).get("shares"))}
    ds["priorities"] = priorities(cats, pairs, ratio_line, so_mix)
    ds["second_tier"] = _second_tier(A, B, PA, pairs, has_b, min_price_n)
    ds["regional_priorities"] = _regional_priorities(ka, ratio_line)
    ds["national"] = {"pairs": len(pairs), "with_price": sum(1 for p in pairs if p["price_ok"] is not None),
                      "outlets": int(A["OUTLET_ID"].nunique()), "white_space": len(ds["white_space"]),
                      "categories": len(cats)}
    return ds


# ==========================================================================
# Tambahan struktur laporan V7
# ==========================================================================
def _price_cat(P: pd.DataFrame, seg: str, usage: str, visc: str, brand: str, min_n: int) -> dict:
    """Harga/L survei satu brand di satu kategori (Segmen × Usage × Viskositas); {} bila sampel kurang."""
    if P is None or P.empty:
        return {}
    k = P[(P["SEGMENT"] == seg) & (P["VISCOSITY"] == visc) & (P["BRAND"] == brand)]
    ku = k[k["USAGE"] == usage]
    if not ku.empty:
        k = ku
    hj, n = _mean(k, "HJ")
    if not hj or n < min_n:
        return {}
    hto, _ = _mean(k, "HTO")
    marg, _ = _mean(k, "MARG")
    tov, _ = _mean(k, "TOV")
    het, _ = _mean(k, "HET")
    ht, _ = _mean(k, "HT")
    return {"hj": hj, "hto": hto, "marg": marg, "tov": tov, "n": n, "het": het, "harga_tebus": ht}


def _category_leaders(A: pd.DataFrame, B: pd.DataFrame, PA: pd.DataFrame, cats: list[dict], has_b: bool,
                      min_n: int) -> list[dict]:
    """Per kategori: exposure kompetitor + 2 series kompetitor dengan carry terbesar + harga/L survei leader."""
    out = []
    for c in cats:
        if c["small"]:
            continue
        g = A[(A["SEGMENT"] == c["segmen"]) & (A["USAGE"] == c["usage"]) & (A["VISCOSITY"].astype(str) == c["viscosity"])]
        q = g[~g["IS_PTPL"]]
        if q.empty:
            continue
        sc = q.groupby(["BRAND", "SERIES"])["OUTLET_ID"].nunique().sort_values(ascending=False)
        (b1, s1), carry1 = sc.index[0], int(sc.iloc[0])
        top = q[(q["BRAND"] == b1) & (q["SERIES"] == s1)]
        d_pct = None
        if has_b:
            gb = B[(B["SEGMENT"] == c["segmen"]) & (B["USAGE"] == c["usage"]) & (B["VISCOSITY"].astype(str) == c["viscosity"])
                   & (B["BRAND"] == b1) & (B["SERIES"] == s1)]
            nb = int(gb["OUTLET_ID"].nunique()) if not gb.empty else 0
            d_pct = _r((carry1 - nb) / nb * 100) if nb else None
        second = None
        if len(sc) > 1:
            (b2, s2), carry2 = sc.index[1], int(sc.iloc[1])
            second = {"brand": b2, "series": str(s2).title(), "carry": carry2}
        out.append({"label": c["label"], "segmen": c["segmen"], "usage": c["usage"], "viscosity": c["viscosity"],
                    "white_space": c["white_space"], "comp_exposure": int(q["OUTLET_ID"].nunique()),
                    "brand": b1, "series": str(s1).title(), "carry": carry1, "av": _r(top["AV"].mean(), 2),
                    "delta_pct": d_pct, "second": second,
                    "price": _price_cat(PA, c["segmen"], c["usage"], c["viscosity"], b1, min_n)})
    return out


def _band(v: float | None) -> str:
    if v is None:
        return "—"
    return "P1" if v >= 75 else "P2" if v >= 55 else "P3" if v >= 35 else "P4"


def _norm(vals: list[float | None]) -> list[float | None]:
    top = max([v for v in vals if v is not None] or [0])
    return [None if v is None else (_r(v / top * 100, 0) if top > 0 else 0.0) for v in vals]


READING = {
    "price": "Tinjau koridor harga jual customer pada KIMAP head-to-head",
    "eco": "Perbaiki margin/program outlet sebelum mendorong penempatan",
    "plan": "Perbaiki coverage dan kualitas rak (distribusi + AV)",
    "imp": "Pertahankan basis bisnis; pantau eksekusi",
}
DIMS = ("dyn", "so", "price", "eco", "plan")  # 5 dimensi V7: KLine, SO Mix, risiko harga/ekonomi/planogram


def _pct(v: float | None) -> str:
    """KLine bersumber 1 desimal -> ditampilkan 1 desimal (tanpa kehilangan presisi)."""
    return "—" if v is None else f"{v:+.1f}%".replace(".", ",").replace("-", "−")


def _reading(r: dict) -> str:
    """Bacaan strategis dari angka (SO Mix, arah KLine, risiko terbesar) — disusun kode."""
    risk = {d_: r[f"idx_{d_}"] or 0 for d_ in ("price", "eco", "plan")}
    worst = max(risk, key=risk.get)
    act = READING[worst] if risk[worst] > 0 else READING["imp"]
    so, cg = r.get("so_mix"), r.get("kline_cagr")
    parts = []
    if so is not None:
        parts.append(f"SO Mix {f'{so:g}'.replace('.', ',')}% dalam {r['segmen'] if r['segmen'] in ('MCO', 'PCO') else r['segmen'].title()} {r['usage'].title()}")
    if cg is not None:
        parts.append(f"KLine {_pct(cg)} ({'pasar tumbuh' if cg > 0 else 'pasar menurun' if cg < 0 else 'pasar datar'})")
    if so is not None and cg is not None:
        if so >= 30 and cg < 0:
            act = "Lindungi basis bisnis dan cegah erosi; " + act[0].lower() + act[1:]
        elif cg >= 10 and so < 15:
            act = "Bangun posisi di kategori bertumbuh; " + act[0].lower() + act[1:]
    r["action"] = act
    return (" · ".join(parts) + ". Aksi: " + act) if parts else act


def priorities(cats: list[dict], pairs: list[dict], ratio_line: float, so: dict | None = None) -> list[dict]:
    """Indeks prioritas V7 per kategori existing dari 5 dimensi (semua relatif, 0–100):
    1 Dinamika pasar = |KLine CAGR| ÷ |CAGR| terbesar di tabel KLine (arah dibaca terpisah);
    2 Kepentingan SO = SO Mix ÷ SO Mix tertinggi di dataset (SO Mix = porsi kiloliter dalam Segmen × Usage);
    3–5 risiko harga customer, ekonomi outlet, planogram (survei).
    Indeks = rata-rata dimensi yang tersedia, dinormalisasi ke nilai tertinggi pada kategori dengan bukti ≥ 4/5.
    Dimensi yang tidak tersedia TIDAK diberi proksi (bukti berkurang)."""
    from . import battlefield_dims as bdim

    shares = (so or {}).get("shares") or {}
    rows = []
    for c in cats:
        if c["white_space"] or c["small"]:
            continue
        ps = [p for p in pairs if p["segmen"] == c["segmen"] and p["usage"] == c["usage"]
              and str(p["viscosity"]) == c["viscosity"]]
        if not ps:
            continue

        def wavg(fn):
            got = [(p["out_ptpl"] or 0, fn(p)) for p in ps]
            got = [(w, v) for w, v in got if v is not None]
            tw = sum(w for w, _ in got)
            return (sum(w * v for w, v in got) / tw) if tw else None

        kl = bdim.kline(c["segmen"], c["usage"], c["viscosity"])
        so_v = _r(shares.get(bdim.key(c["segmen"], c["usage"], c["viscosity"])), 2)
        rows.append({"segmen": c["segmen"], "usage": c["usage"], "viscosity": c["viscosity"], "label": c["label"],
                     "exposure": c["exposure"], "ptpl_carry": c["ptpl_carry"], "delta_pct": c["delta_pct"],
                     "n_pairs": len(ps), "kline_cagr": kl["cagr"], "kline_horizon": kl["horizon"],
                     "kline_gap": kl["gap"], "so_mix": so_v,
                     "raw": {"so": so_v,
                             "price": wavg(lambda p: None if p["price_adv"] is None else max(0.0, -p["price_adv"])),
                             "eco": wavg(lambda p: None if p["eco_gap"] is None else max(0.0, -p["eco_gap"])),
                             "plan": wavg(lambda p: None if p["ratio"] is None or p["av_gap"] is None else
                                          max(0.0, 1 - p["ratio"] / ratio_line) + max(0.0, -p["av_gap"]))}})
    if not rows:
        return []
    top_abs = bdim.kline_max_abs()
    lo_k, hi_k = bdim.kline_range()
    for r in rows:
        cg = r["kline_cagr"]
        r["idx_dyn"] = None if cg is None else _r(abs(cg) / top_abs * 100, 0)
    for dim in ("so", "price", "eco", "plan"):
        for r, v in zip(rows, _norm([r["raw"][dim] for r in rows])):
            r[f"idx_{dim}"] = v
    for r in rows:
        dims = [r[f"idx_{d}"] for d in DIMS if r[f"idx_{d}"] is not None]
        r["coverage"] = len(dims)
        r["coverage_max"] = len(DIMS)
        gaps = []
        if r["kline_cagr"] is None:
            gaps.append(r["kline_gap"] or "KLine tidak tersedia")
        if r["so_mix"] is None:
            gaps.append("SO Mix tidak tersedia")
        for d_, nm in (("price", "harga"), ("eco", "ekonomi"), ("plan", "planogram")):
            if r[f"idx_{d_}"] is None:
                gaps.append(f"bukti {nm} kurang")
        r["evidence_gap"] = "; ".join(gaps)
        r["raw_index"] = sum(dims) / len(dims) if dims else None
        risks = [r[f"idx_{d}"] for d in ("price", "eco", "plan") if r[f"idx_{d}"] is not None]
        r["position"] = _r(100 - sum(risks) / len(risks), 0) if risks else None
    strong = [r["raw_index"] for r in rows if r["raw_index"] is not None and r["coverage"] >= 4]
    ref = max(strong or [r["raw_index"] for r in rows if r["raw_index"] is not None] or [0])
    for r in rows:
        v = r["raw_index"]
        r["priority"] = None if v is None else (_r(min(100.0, v / ref * 100), 0) if ref > 0 else 0.0)
        r["band"] = _band(r["priority"])
    # daya tarik (sumbu Y P03E) = 50% skor CAGR bertanda + 50% skor SO Mix; sumbu X = posisi kompetitif
    for r in rows:
        cg = r["kline_cagr"]
        s_cagr = None if cg is None else (_r((cg - lo_k) / (hi_k - lo_k) * 100, 0) if hi_k > lo_k else 50.0)
        r["score_cagr"] = s_cagr
        got = [v for v in (s_cagr, r["idx_so"]) if v is not None]
        r["attr_proxy"] = not got
        r["attractiveness"] = _r(sum(got) / len(got), 0) if got else None
    if any(r["attr_proxy"] for r in rows):
        # tanpa KLine & SO: proksi planogram (50% ukuran exposure + 50% pertumbuhan exposure), ditandai
        expo = _norm([float(r["exposure"]) for r in rows])
        known = [r["delta_pct"] for r in rows if r["delta_pct"] is not None]
        lo, hi = (min(known), max(known)) if known else (0, 0)
        for r, e in zip(rows, expo):
            if r["attr_proxy"]:
                d = r["delta_pct"]
                grow = None if d is None else (_r((d - lo) / (hi - lo) * 100, 0) if hi > lo else 50.0)
                r["attractiveness"] = _r(e if grow is None else 0.5 * e + 0.5 * grow, 0)
    for r in rows:
        r["reading"] = _reading(r)
        del r["raw"], r["raw_index"]
    rows.sort(key=lambda r: -(r["priority"] or 0))
    return rows


def _second_tier(A: pd.DataFrame, B: pd.DataFrame, PA: pd.DataFrame, pairs: list[dict], has_b: bool, min_n: int,
                 first_n: int = 5, per_seg: int = 20) -> dict[str, list[dict]]:
    """Brand di luar First Tier (5 brand kompetitor dengan carry terbesar per segmen) yang head-to-head dengan KIMAP PTPL."""
    out: dict[str, list[dict]] = {}
    q = A[~A["IS_PTPL"] & A["PAIR_KIMAP"].notna()]
    names = {p["kimap"]: p["ptpl"] for p in pairs}
    for seg in SEG_ORDER:
        qs = q[q["SEGMENT"] == seg]
        if qs.empty:
            continue
        first = list(qs.groupby("BRAND")["OUTLET_ID"].nunique().sort_values(ascending=False).index[:first_n])
        rest = qs[~qs["BRAND"].isin(first)]
        if rest.empty:
            out[seg] = []
            continue
        ga = rest.groupby(["VISCOSITY", "BRAND", "SERIES", "PAIR_KIMAP"]).agg(out_a=("OUTLET_ID", "nunique"),
                                                                              av_a=("AV", "mean")).reset_index()
        rows = []
        for r in ga.sort_values("out_a", ascending=False).head(per_seg).itertuples(index=False):
            d_out = d_av = None
            if has_b:
                gb = B[~B["IS_PTPL"] & (B["BRAND"] == r.BRAND) & (B["SERIES"] == r.SERIES) & (B["PAIR_KIMAP"] == r.PAIR_KIMAP)]
                if not gb.empty:
                    nb = int(gb["OUTLET_ID"].nunique())
                    d_out = _r((r.out_a - nb) / nb * 100) if nb else None
                    d_av = _r(r.av_a - gb["AV"].mean(), 2)
            pk = PA[(PA["KIMAP"] == r.PAIR_KIMAP) & (PA["BRAND"] == r.BRAND)] if not PA.empty else PA
            hj, n = _mean(pk, "HJ") if not pk.empty else (None, 0)
            hto, _ = _mean(pk, "HTO") if not pk.empty else (None, 0)
            het, _ = _mean(pk, "HET") if not pk.empty else (None, 0)
            ht, _ = _mean(pk, "HT") if not pk.empty else (None, 0)
            rows.append({"viscosity": str(r.VISCOSITY), "brand": r.BRAND, "series": str(r.SERIES).title(),
                         "kimap": str(r.PAIR_KIMAP), "ptpl_h2h": names.get(str(r.PAIR_KIMAP)), "carry": int(r.out_a),
                         "delta_pct": d_out, "av": _r(r.av_a, 2), "delta_av": d_av,
                         "hj": hj if n >= min_n else None, "hto": hto if n >= min_n else None,
                         "het": het if n >= min_n else None, "harga_tebus": ht if n >= min_n else None})
        out[seg] = rows
    return out


def _regional_priorities(ka: pd.DataFrame, ratio_line: float, top_n: int = 3) -> list[dict]:
    """Per SR: 3 KIMAP PTPL dengan selisih carry terbesar vs kompetitor terkuat + aksi (ATTACK/FIX/DEFEND)."""
    out = []
    for sr in SR_ORDER:
        gs = ka[ka["SR"] == sr]
        items = []
        for kimap, gk in gs.groupby("PAIR_KIMAP"):
            p, q = gk[gk["IS_PTPL"]], gk[~gk["IS_PTPL"]]
            if p.empty or q.empty:
                continue
            top = q.groupby("BRAND")["OUTLET_ID"].nunique().sort_values(ascending=False)
            hq = q[q["BRAND"] == top.index[0]]
            cp, cl = int(p["OUTLET_ID"].nunique()), int(top.iloc[0])
            av_gap = _r(p["AV"].mean() - hq["AV"].mean(), 2)
            weak_d, weak_a = cp / max(cl, 1) * 100 < ratio_line, (av_gap or 0) < 0
            action = ("ATTACK / CONVERT" if weak_d and weak_a else "FIX / BUILD" if weak_d or weak_a
                      else "DEFEND / MONITOR")
            items.append({"kimap": str(kimap), "segmen": str(gk["SEGMENT"].mode().iloc[0]),
                          "label": _seg_label(gk["SEGMENT"].mode().iloc[0], gk["USAGE"].mode().iloc[0],
                                              gk["VISCOSITY"].mode().iloc[0]),
                          "ptpl": str(p["SERIES"].mode().iloc[0]).title(), "ptpl_carry": cp, "leader": top.index[0],
                          "leader_carry": cl, "av_gap": av_gap, "action": action, "_gap": cl - cp})
        order = {"ATTACK / CONVERT": 0, "FIX / BUILD": 1, "DEFEND / MONITOR": 2}
        items.sort(key=lambda i: (order[i["action"]], -i["_gap"]))
        for i, it in enumerate(items[:top_n], start=1):
            it["rank"] = i
            del it["_gap"]
        if items:
            out.append({"sr": sr, "items": items[:top_n]})
    return out


def sample_so_mix(plan_rows: pd.DataFrame) -> dict[str, Any]:
    """SO Mix ILUSTRASI untuk contoh tampilan: porsi outlet PTPL per viskositas dalam Segmen × Usage (bukan sell-out)."""
    from . import battlefield_dims as bdim

    if plan_rows is None or plan_rows.empty:
        return {}
    p = plan_rows[(plan_rows["PERIOD"] == "A") & plan_rows["IS_PTPL"].fillna(False).astype(bool)]
    g = p.groupby(["SEGMENT", "USAGE", "VISCOSITY"])["OUTLET_ID"].nunique().reset_index()
    rows = [{"segment": r.SEGMENT, "usage": r.USAGE, "viscosity": r.VISCOSITY, "kl": float(r.OUTLET_ID)}
            for r in g.itertuples(index=False)]
    shares = bdim.shares_from_rows(rows)
    return {"shares": shares, "month": "ilustrasi", "source": "contoh"} if shares else {}


def dataset_numbers(ds: dict[str, Any]) -> list[float]:
    from .planogram_data import dataset_numbers as dn

    return dn(ds)


def compact(ds: dict[str, Any], n_pairs: int = 15) -> dict[str, Any]:
    """Ringkasan dataset untuk Gemini (narasi/insight) — angka apa adanya."""
    keep = ("kimap", "segmen", "usage", "viscosity", "ptpl", "h2h", "h2h_series", "price_basis", "out_ptpl", "out_comp",
            "ratio", "av_ptpl", "av_comp", "av_gap", "hj_ptpl", "hj_comp", "price_adv", "marg_ptpl", "marg_comp",
            "eco_gap", "tov_ptpl", "tov_comp", "tov_gap", "status",
            "price_adv_delta", "av_gap_delta", "comp_delta_out", "comp_threat", "weak_sr")
    return {"periode": ds["period"], "nasional": ds.get("national"), "jumlah_status": ds.get("status_counts"),
            "status_per_segmen": ds.get("status_by_segment"),
            "kategori_teratas": ds.get("categories", [])[:12], "white_space": ds.get("white_space", [])[:8],
            "pasangan_head_to_head": [{k: p.get(k) for k in keep} for p in ds.get("pairs", [])[:n_pairs]],
            "ancaman_kompetitor": ds.get("threats", [])[:10], "conversion_window": ds.get("conversion", [])[:5],
            "regional": ds.get("regions", []), "prioritas_kategori": ds.get("priorities", [])[:12],
            "catatan_data": ds.get("notes", {})}


def _nan_safe(v):
    return None if isinstance(v, float) and math.isnan(v) else v
