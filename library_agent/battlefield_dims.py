"""Dimensi V7 P03D di luar survei Retail × Planogram: KLine CAGR (statis) dan SO Mix (sell-out BigQuery).

KLine CAGR (sumber: KLine2026_CAGRbySegment-Visco.xlsx dari tim MIR, 25 Des 2026; data statis):
- MCO memakai CAGR ML 2024–2029, PCO & COMMERCIAL memakai KLine 2025–2030 (persen per tahun).
- Kategori tanpa KLine relevan (mis. MCO 2T, PCO 15W-50) = None — TIDAK diberi proksi; bukti berkurang 1 dimensi.

SO Mix = porsi kiloliter sell-out PTPL satu viskositas di dalam Segmen × Usage-nya (bulan terakhir yang tersedia,
≤ akhir periode laporan). Diambil dari tabel sell-out Data Agent (SALES_OUT_DAILY) dengan agregasi di BigQuery;
nama kolom dikenali dari skema tabel (bisa ditimpa settings `so_mix_columns`, mis. "usage=USED_FOR,viscosity=VISCO"). Bila jalur SQL gagal, Data Agent
sell-out ditanya tabel volume per segment/usage/viscosity; share tetap dihitung kode. Bila semuanya gagal -> {} dan
laporan menampilkan "—" (tanpa error ke user).
"""
from __future__ import annotations

import gzip
import json
import logging
import re
import time
from datetime import date, timedelta
from typing import Any

logger = logging.getLogger(__name__)

KLINE_SOURCE = "KLine 2026 CAGR by Segment × Viscosity (MIR PTPL)"
KLINE_HORIZON = {"MCO": "CAGR ML 2024–2029", "PCO": "KLine 2025–2030", "COMMERCIAL": "KLine 2025–2030"}
# (segmen, usage, viskositas) -> CAGR % per tahun; None = KLine tidak relevan / tidak tersedia
KLINE_CAGR: dict[tuple[str, str, str], float | None] = {
    ("MCO", "AUTOMATIC", "10W-30"): 3.0,
    ("MCO", "AUTOMATIC", "10W-40"): 2.2,
    ("MCO", "AUTOMATIC", "20W-40"): -2.0,
    ("MCO", "MANUAL", "10W-30"): 3.0,
    ("MCO", "MANUAL", "10W-40"): 2.2,
    ("MCO", "MANUAL", "20W-50"): -1.7,
    ("MCO", "MANUAL", "2T"): None,
    ("MCO", "MANUAL", "5W-30"): 15.3,
    ("PCO", "GASOLINE", "0W-20"): 23.3,
    ("PCO", "GASOLINE", "10W-40"): 1.3,
    ("PCO", "GASOLINE", "15W-40"): -5.3,
    ("PCO", "GASOLINE", "15W-50"): None,
    ("PCO", "GASOLINE", "20W-50"): -11.9,
    ("PCO", "GASOLINE", "40"): -18.7,
    ("PCO", "GASOLINE", "5W-30"): 15.2,
    ("COMMERCIAL", "DIESEL", "15W-40"): 8.9,
    ("COMMERCIAL", "DIESEL", "40"): -4.1,
}
KLINE_GAP_NOTE = {"2T": "KLine 4T tidak relevan untuk 2T"}

SEGMENTS = ("MCO", "PCO", "COMMERCIAL")
DEFAULT_SO_TABLE = "ptpl-curated-prd.DATAMART.SALES_OUT_DAILY"
CACHE_TTL = 24 * 3600
COLUMN_CANDIDATES = {
    # PRODUCT_SEG_GRP di SALES_OUT_DAILY = grup seri ("MEDITRAN SERIES"), BUKAN segmen -> kolom "group"
    "segment": ["SEGMENT", "SEGMENT_PRODUCT", "SEGMENT_NAME", "BUSINESS_SEGMENT", "MARKET_SEGMENT"],
    "usage": ["USED_FOR", "USAGE", "PRODUCT_USAGE", "USED", "APPLICATION", "SUB_SEGMENT"],
    "viscosity": ["VISCOSITY", "VISCO", "SAE", "VISCOSITY_GRADE", "SAE_GRADE"],
    "volume": ["TOTAL_VOL_KL_APPROVED", "VOL_KL_APPROVED", "KILOLITER_APPROVED", "KL_APPROVED",
               "TOTAL_VOL_KL_DELIVERED", "VOL_KL_DELIVERED", "TOTAL_VOL_KL", "VOLUME_KL"],
    "date": ["DT_PR", "DATE", "TRANSACTION_DATE"],
    "product": ["PRODUCT_NAME", "MATERIAL_NAME", "PRODUCT"],
    "series": ["PRODUCT_SEGMENT", "SERIES", "PRODUCT_SERIES", "BRAND_SERIES"],
    "group": ["PRODUCT_SEG_GRP", "PRODUCT_GROUP", "SERIES_GROUP"],
}
_MEM: dict[str, tuple[float, dict]] = {}


# --------------------------------------------------------------------------
# Normalisasi kunci
# --------------------------------------------------------------------------
def norm_visc(v: Any) -> str:
    """'10W40' / '10w-40' / 'SAE 40' / '40.0' -> '10W-40' / '40'; '2T'/'2-T' -> '2T'."""
    s = re.sub(r"\s+", "", str(v or "").upper()).replace("SAE", "")
    if not s or s in ("NONE", "NAN", "-", "—"):
        return ""
    if re.fullmatch(r"2-?T", s):
        return "2T"
    m = re.fullmatch(r"(\d{1,2})W-?(\d{2})", s)
    if m:
        return f"{int(m.group(1))}W-{m.group(2)}"
    m = re.fullmatch(r"(\d{2})(\.0+)?", s)
    if m:
        return m.group(1)
    return s


def norm_seg(v: Any) -> str:
    s = str(v or "").upper().strip()
    if "MCO" in s or "MOTOR" in s:
        return "MCO"
    if "PCO" in s or "PASSENGER" in s:
        return "PCO"
    if "COMMERCIAL" in s or "CVO" in s or "DEO" in s or "COMM" in s or "HEAVY" in s:
        return "COMMERCIAL"
    return s


def norm_usage(v: Any) -> str:
    s = str(v or "").upper().strip()
    if "MATIC" in s or "AUTO" in s or "SCOOTER" in s:
        return "AUTOMATIC"
    if "MANUAL" in s or "BEBEK" in s or "SPORT" in s:
        return "MANUAL"
    if "GASOLINE" in s or "BENSIN" in s:
        return "GASOLINE"
    if "DIESEL" in s:
        return "DIESEL"
    return s


def key(seg: Any, usage: Any, visc: Any) -> tuple[str, str, str]:
    return norm_seg(seg), norm_usage(usage), norm_visc(visc)


# --------------------------------------------------------------------------
# KLine
# --------------------------------------------------------------------------
def kline(seg: Any, usage: Any, visc: Any) -> dict[str, Any]:
    """{'cagr': % | None, 'horizon': str, 'known': bool, 'gap': str|None}."""
    k = key(seg, usage, visc)
    known = k in KLINE_CAGR
    cagr = KLINE_CAGR.get(k)
    gap = None
    if cagr is None:
        gap = KLINE_GAP_NOTE.get(k[2]) or ("KLine tidak tersedia untuk kategori ini" if known
                                           else "Kategori tidak ada di tabel KLine")
    return {"cagr": cagr, "horizon": KLINE_HORIZON.get(k[0], "KLine"), "known": known, "gap": gap}


def kline_max_abs() -> float:
    return max(abs(v) for v in KLINE_CAGR.values() if v is not None)


def kline_range() -> tuple[float, float]:
    vals = [v for v in KLINE_CAGR.values() if v is not None]
    return min(vals), max(vals)


# --------------------------------------------------------------------------
# SO Mix
# --------------------------------------------------------------------------
def shares_from_rows(rows: list[dict]) -> dict[tuple[str, str, str], float]:
    """rows: [{segment, usage, viscosity, kl}] -> {(seg, usage, visc): % kiloliter dalam Segmen × Usage}."""
    vol: dict[tuple[str, str, str], float] = {}
    for r in rows:
        try:
            kl = float(r.get("kl") or 0)
        except (TypeError, ValueError):
            continue
        k = key(r.get("segment"), r.get("usage"), r.get("viscosity"))
        if not k[0] or not k[1] or not k[2]:
            continue
        vol[k] = vol.get(k, 0.0) + kl
    vol = {k: v for k, v in vol.items() if v > 0}
    tot: dict[tuple[str, str], float] = {}
    for (s, u, _), v in vol.items():
        tot[(s, u)] = tot.get((s, u), 0.0) + v
    return {k: v / tot[(k[0], k[1])] * 100 for k, v in vol.items() if tot.get((k[0], k[1]))}


def _pick(cols: set[str], kind: str, override: dict) -> str | None:
    want = override.get(kind)
    if want and str(want).upper() in cols:
        return str(want).upper()
    return next((c for c in COLUMN_CANDIDATES[kind] if c in cols), None)


def resolve_columns(cols: set[str], override: dict | None = None) -> dict[str, str | None]:
    override = {k: v for k, v in (override or {}).items() if v}
    got = {k: _pick(cols, k, override) for k in COLUMN_CANDIDATES}
    return got


def _ident(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name or ""):
        raise ValueError("nama kolom tidak valid")
    return name


MULTI_FIRST = {"0", "5", "10", "15", "20", "25"}
MONO = {"10", "20", "30", "40", "50", "60"}


def _grade(t: str) -> tuple[str, int]:
    """(viskositas, posisi akhir grade di teks) atau ('', -1)."""
    # 2-tak: '2T', '2-T', juga menempel pada merek ('MESRANIA2T SPR MIN 20 TC-W') -> 2T (bukan monograde 20)
    m = re.search(r"(?<!\d)2[- ]?T(?![A-Z0-9])", t)
    if m:
        return "2T", m.end()
    # batas angka: bukan bagian desimal ('0,8L') tetapi boleh diikuti koma/titik pemisah ('10W-30, 6X0,8L', 'S.30')
    m = re.search(r"(?<!\d)(?<!\d[,.])(\d{1,2})\s?W\s?-?\s?(\d{2})(?!\d|[,.]\d)", t)
    if m:
        a, b_ = str(int(m.group(1))), int(m.group(2))
        return (f"{a}W-{b_}", m.end()) if a in MULTI_FIRST and 16 <= b_ <= 60 else ("", -1)
    m = re.search(r"(?<!\d)(?<!\d[,.])(\d{1,2})\s?W(?![A-Z\d]|\s?-?\s?\d)", t)     # monograde musim dingin, mis. '10W'
    if m and str(int(m.group(1))) in MULTI_FIRST:
        return f"{int(m.group(1))}W", m.end()
    # monograde: 'SAE 40' atau angka 10–60 berdiri sendiri ('MESRAN MIN 40 SE/CC'); bukan '20X1L', '10W', '209L'
    m = re.search(r"SAE\s?-?\s?(\d{2})(?!\d|[,.]\d|\s?W)", t) or \
        re.search(r"(?<![\dX])(?<!\d[,.])(10|20|30|40|50|60)(?!\d|[,.]\d|\s?W|\s?X|\s?L)", t)
    if m and m.group(1) in MONO:
        return m.group(1), m.end()
    return "", -1


def engine_visc(text: Any) -> str:
    """Viskositas oli mesin dari nama produk ('ENDURO MATIC 10W-30 0,8L' -> '10W-30', 'MESRAN MIN 40 SE/CC' -> '40');
    oli gardan/transmisi (80W-90, SAE 90/140), ISO VG hidrolik (68) dan teks tanpa grade -> ''."""
    return _grade(str(text or "").upper())[0]


MCO_SIGNS = r"ENDURO|(?<![A-Z])MTR(?![A-Z])|JASO|(?<![A-Z])MA2?(?![A-Z])|(?<![A-Z])MB(?![A-Z])|MATIC|SCOOTER|" \
            r"SKUTIK|(?<!\d)[24][- ]?T(?![A-Z0-9])|MOTOR"
MATIC_SIGNS = r"MATIC|SCOOTER|SKUTIK|(?<![A-Z])MB(?![A-Z])"
COMMERCIAL_BRANDS = r"MEDITRAN"
PCO_BRANDS = r"FASTRON|PRIMA XP"
NON_ENGINE = r"TURALIK|RORED|TRANSLIK|MASRI|GEMUK|GREASE|COOLANT|ATF|TRANSMI|GEAR|HYDRAULIC|HIDROLIK|SAE 90|SAE 140|BRAKE|MARINE|" \
             r"INDUSTRI|COMPRESSOR|TURBINE"


def infer_segment(text: str, grade_end: int) -> str:
    """Segmen dari nama produk: tanda motor (Enduro, MTR, JASO MA/MB, 2T/4T, Matic) -> MCO; merek Meditran ->
    COMMERCIAL; Fastron/Prima XP -> PCO; selain itu spesifikasi API pertama SETELAH grade: C* (diesel) ->
    COMMERCIAL, S* (bensin) -> PCO. Tidak dikenali -> ''."""
    if re.search(MCO_SIGNS, text):
        return "MCO"
    if re.search(COMMERCIAL_BRANDS, text):
        return "COMMERCIAL"
    if re.search(PCO_BRANDS, text):
        return "PCO"
    tail = text[grade_end:] if grade_end >= 0 else text
    m = re.search(r"(?<![A-Z])(S[A-P]|C[A-K])(?:-?\d)?(?![A-Z])", tail)
    if m:
        return "COMMERCIAL" if m.group(1).startswith("C") else "PCO"
    return ""


def derive(segment: Any, series: Any, product: Any, usage: Any = None, viscosity: Any = None,
           group: Any = None) -> tuple | None:
    """(segmen, usage, viskositas) untuk satu produk sell-out; None bila bukan oli mesin / segmen tak dikenal.
    Segmen dari kolom segmen bila ada, selain itu diturunkan dari nama (infer_segment). Usage bila tidak ada kolomnya:
    MCO -> AUTOMATIC bila MATIC/SCOOTER/JASO MB, selain itu MANUAL; PCO -> DIESEL bila ada kata DIESEL, selain itu
    GASOLINE; COMMERCIAL -> DIESEL."""
    text = f"{group or ''} | {series or ''} | {product or ''}".upper()
    if re.search(NON_ENGINE, text):
        return None
    name = str(product or series or "").upper()
    if viscosity not in (None, ""):
        visc, end = norm_visc(viscosity), -1
    else:
        visc, end = _grade(name)
    if not visc:
        return None
    seg = norm_seg(segment)
    if seg not in SEGMENTS:
        seg = infer_segment(name, end) or infer_segment(text, -1)
    if seg not in SEGMENTS:
        return None
    if usage not in (None, ""):
        use = norm_usage(usage)
    elif seg == "MCO":
        use = "AUTOMATIC" if re.search(MATIC_SIGNS, text) else "MANUAL"
    elif seg == "PCO":
        use = "DIESEL" if "DIESEL" in text else "GASOLINE"
    else:
        use = "DIESEL"
    return seg, use, visc


def build_sql(table: str, cols: dict[str, str | None]) -> str:
    """Mode langsung (ada kolom usage & viskositas) atau mode produk (agregasi per segmen × seri × nama produk;
    usage/viskositas diturunkan kode di Python)."""
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+", table):
        raise ValueError("nama tabel tidak valid")
    if not (cols.get("volume") and cols.get("date")):
        raise ValueError("kolom wajib tidak ditemukan")
    direct = bool(cols.get("segment") and cols.get("usage") and cols.get("viscosity"))
    if not direct and not (cols.get("product") or cols.get("series")):
        raise ValueError("kolom usage/viskositas/produk tidak ditemukan")

    def s_(k):
        c = cols.get("group" if k == "seg_grp" else k)
        return f"UPPER(TRIM(CAST({_ident(c)} AS STRING)))" if c else "CAST(NULL AS STRING)"

    d = _ident(cols["date"])
    # alias SQL tidak boleh kata kunci BigQuery (GROUP dll.) -> "seg_grp"
    dims = (["usage", "viscosity"] if direct else ["seg_grp", "series", "product"])
    sel = ",\n         ".join(f"{s_(k)} AS {k}" for k in dims)
    return f"""
WITH src AS (
  SELECT DATE_TRUNC(DATE({d}), MONTH) AS m,
         {s_('segment')} AS segment,
         {sel},
         SAFE_CAST({_ident(cols['volume'])} AS FLOAT64) AS kl
  FROM `{table}`
  WHERE DATE({d}) BETWEEN @start AND @end
),
last AS (SELECT MAX(m) AS m FROM src WHERE kl > 0)
SELECT CAST(s.m AS STRING) AS month, s.segment, {", ".join("s." + k for k in dims)}, SUM(s.kl) AS kl
FROM src s JOIN last USING (m)
GROUP BY {", ".join(str(i) for i in range(1, len(dims) + 3))}"""


def map_rows(raw_rows: list[dict]) -> tuple[list[dict], dict]:
    """Baris SQL/Data Agent -> baris standar {segment, usage, viscosity, kl} + ringkasan pemetaan (volume terpetakan,
    volume dilewati per segmen, contoh produk dilewati) untuk audit."""
    out, skipped, mapped, sample, by_seg, per_cat = [], 0.0, 0.0, {}, {}, {}
    for r in raw_rows:
        try:
            kl = float(r.get("kl") or 0)
        except (TypeError, ValueError):
            continue
        grp = r.get("group") or r.get("seg_grp")
        k = derive(r.get("segment"), r.get("series"), r.get("product"), r.get("usage"), r.get("viscosity"), grp)
        if k is None:
            skipped += kl
            nm = f"{r.get('segment') or grp or ''} | {r.get('series') or ''} {r.get('product') or ''}".strip()
            sample[nm] = sample.get(nm, 0.0) + kl
            continue
        mapped += kl
        by_seg[k[0]] = by_seg.get(k[0], 0.0) + kl
        pc = per_cat.setdefault(k, {})
        pnm = str(r.get("product") or r.get("series") or "")
        pc[pnm] = pc.get(pnm, 0.0) + kl
        out.append({"segment": k[0], "usage": k[1], "viscosity": k[2], "kl": kl, "month": r.get("month")})
    top = sorted(sample.items(), key=lambda x: -x[1])[:15]
    examples = {" ".join(k): sorted(v.items(), key=lambda x: -x[1])[:3] for k, v in per_cat.items()}
    return out, {"kl_mapped": mapped, "kl_skipped": skipped, "top_skipped": top, "kl_by_segment": by_seg,
                 "examples": examples}


def _cfg() -> dict[str, Any]:
    from .config import live

    return {"table": (live("so_mix_table") or live("rfm_table") or DEFAULT_SO_TABLE).strip(),
            "columns": parse_columns(live("so_mix_columns"))}


def parse_columns(text: Any) -> dict[str, str]:
    """'segment=SEGMENT, usage=USED_FOR' -> {'segment': 'SEGMENT', 'usage': 'USED_FOR'}."""
    if isinstance(text, dict):
        return {str(k).lower(): str(v).upper() for k, v in text.items() if v}
    out = {}
    for part in str(text or "").split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            if k.strip().lower() in COLUMN_CANDIDATES and v.strip():
                out[k.strip().lower()] = v.strip().upper()
    return out


def _via_sql(cfg: dict, end: date) -> dict[str, Any]:
    from google.cloud import bigquery

    from .clients import bigquery_client

    client = bigquery_client()
    cols = {f.name.upper() for f in client.get_table(cfg["table"]).schema}
    picked = resolve_columns(cols, cfg["columns"])
    sql = build_sql(cfg["table"], picked)
    params = [bigquery.ScalarQueryParameter("start", "DATE", end - timedelta(days=400)),
              bigquery.ScalarQueryParameter("end", "DATE", end)]
    job = client.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=params))
    raw = [dict(r.items()) for r in job.result(page_size=20000)]
    rows, audit = map_rows(raw)
    return {"rows": rows, "month": (raw[0].get("month") if raw else None), "columns": picked, "audit": audit,
            "source": f"BigQuery {cfg['table'].split('.')[-1]}"}


DA_QUESTION = ("Tampilkan total TOTAL_VOL_KL_APPROVED (kiloliter approved) sell-out per PRODUCT_SEG_GRP, "
               "PRODUCT_SEGMENT, dan PRODUCT_NAME untuk bulan terakhir yang datanya tersedia sampai {end}. Kolom hasil: "
               "MONTH, PRODUCT_SEG_GRP, PRODUCT_SEGMENT, PRODUCT_NAME, VOLUME_KL. Semua baris, tanpa pembulatan.")


def _via_data_agent(end: date) -> dict[str, Any]:
    from . import data_agent
    from .config import settings

    agent = getattr(settings, "data_agent_sellout", "") or ""
    if not agent:
        raise RuntimeError("Data Agent sell-out belum dikonfigurasi")
    res = data_agent.ask(DA_QUESTION.format(end=end.isoformat()), agent=agent)
    return rows_from_table(next((t for t in res.get("tables", []) if t.get("rows")), None))


def rows_from_table(table: dict | None) -> dict[str, Any]:
    """Tabel Data Agent -> rows standar (kolom dikenali dari nama; usage/viskositas diturunkan bila tidak ada)."""
    empty = {"rows": [], "month": None, "source": "Data Agent sell-out"}
    if not table:
        return empty
    cols = [str(c).upper() for c in table["columns"]]

    def find(*keys, avoid=()):
        return next((i for i, c in enumerate(cols) if any(k in c for k in keys) and not any(x in c for x in avoid)),
                    None)

    i_s = find("SEGMENT", avoid=("PRODUCT_SEGMENT", "SERIES", "SEG_GRP"))
    i_g = find("SEG_GRP", "GROUP")
    i_r, i_p = find("SERIES", "PRODUCT_SEGMENT"), find("PRODUCT_NAME", "PRODUCT", "MATERIAL", avoid=("SEG",))
    i_u, i_v = find("USAGE", "USED"), find("VISC", "SAE")
    i_k, i_m = find("KL", "KILO", "VOLUME", "VOL"), find("MONTH", "BULAN", "PERIOD")
    if i_k is None or (i_v is None and i_p is None and i_r is None):
        return empty

    def get(r, i):
        return r[i] if i is not None and i < len(r) else None

    raw = [{"segment": get(r, i_s), "group": get(r, i_g), "series": get(r, i_r), "product": get(r, i_p), "usage": get(r, i_u),
            "viscosity": get(r, i_v), "kl": get(r, i_k), "month": get(r, i_m)} for r in table["rows"]]
    rows, audit = map_rows(raw)
    return {"rows": rows, "month": next((r["month"] for r in raw if r["month"]), None), "audit": audit,
            "source": "Data Agent sell-out"}


def _cache_blob(cfg: dict, end: date):
    from .clients import storage_client
    from .config import _internal, settings

    tag = re.sub(r"[^A-Za-z0-9]", "_", f"{cfg['table']}_{end.isoformat()}")
    return storage_client().bucket(settings.bucket).blob(_internal(f"so_mix_cache/{tag}.json.gz"))


def so_mix(period_end: Any, timeout_s: float = 45) -> dict[str, Any]:
    """{'shares': {(seg, usage, visc): %}, 'month': 'YYYY-MM-DD', 'source': str} atau {} bila tidak tersedia.

    Tidak pernah melempar error: semua kegagalan dicatat di log dan menghasilkan {}.
    """
    try:
        end = date.fromisoformat(str(period_end)[:10])
    except ValueError:
        end = date.today()
    try:
        cfg = _cfg()
    except Exception:  # noqa: BLE001
        cfg = {"table": DEFAULT_SO_TABLE, "columns": {}}
    mkey = f"{cfg['table']}|{end}"
    hit = _MEM.get(mkey)
    if hit and time.time() - hit[0] < CACHE_TTL:
        return hit[1]
    blob = None
    try:
        blob = _cache_blob(cfg, end)
        if blob.exists():
            blob.reload()
            if time.time() - blob.updated.timestamp() < CACHE_TTL:
                raw = json.loads(gzip.decompress(blob.download_as_bytes()))
                out = _pack(raw)
                _MEM[mkey] = (time.time(), out)
                return out
    except Exception:  # noqa: BLE001
        logger.warning("Cache SO mix tidak terbaca", exc_info=True)
    raw = _fetch_with_timeout(cfg, end, timeout_s)
    out = _pack(raw)
    if out:
        _MEM[mkey] = (time.time(), out)
        try:
            if blob is not None:
                blob.upload_from_string(gzip.compress(json.dumps(raw, default=str).encode()),
                                        content_type="application/gzip")
        except Exception:  # noqa: BLE001
            logger.warning("Cache SO mix gagal disimpan", exc_info=True)
    return out


def _fetch_with_timeout(cfg: dict, end: date, timeout_s: float) -> dict[str, Any]:
    from concurrent.futures import ThreadPoolExecutor

    for name, fn in (("sql", lambda: _via_sql(cfg, end)), ("data_agent", lambda: _via_data_agent(end))):
        pool = ThreadPoolExecutor(max_workers=1)
        try:
            raw = pool.submit(fn).result(timeout=timeout_s)
            sh = shares_from_rows(raw.get("rows") or [])
            if any(k[0] in SEGMENTS for k in sh):  # kolom segmen benar bila nilainya MCO/PCO/COMMERCIAL
                logger.info("SO mix via %s: %d baris, bulan %s", name, len(raw["rows"]), raw.get("month"))
                return raw
            logger.warning("SO mix via %s kosong / kolom tidak cocok: %s", name, raw.get("columns"))
        except Exception:  # noqa: BLE001
            logger.warning("SO mix via %s gagal", name, exc_info=True)
        finally:
            pool.shutdown(wait=False)
    return {}


def _pack(raw: dict) -> dict[str, Any]:
    shares = shares_from_rows(raw.get("rows") or [])
    if not shares:
        return {}
    return {"shares": shares, "month": str(raw.get("month") or "")[:7], "source": raw.get("source") or "sell-out"}
