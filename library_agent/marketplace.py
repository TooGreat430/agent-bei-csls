"""Harga MARKETPLACE untuk produk sorotan Battlefield (opsional, dari data yang diberikan user).

Default kartu produk = harga jual/L SURVEI. Sebelum laporan dibuat, agent menanyakan ke user apakah ada data harga
marketplace: file Excel/CSV yang diunggah di chat, atau tabel BigQuery ("project.dataset.table"). Tidak pernah dari
web. Kolom dikenali otomatis (nama produk / brand / seri, harga, isi kemasan liter/ml, platform). Harga per liter =
harga ÷ liter (liter dari kolom isi kemasan, atau dibaca dari nama produk mis. "1L", "800 ml"). Nilai per produk =
median harga/L semua listing yang cocok. Semua dihitung kode; gagal -> kartu tetap harga survei (tanpa error ke user).
"""
from __future__ import annotations

import logging
import re
import statistics
from typing import Any

logger = logging.getLogger(__name__)
MAX_ROWS = 20_000
_TABLE = re.compile(r"^[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-$]+$")

NAME_COLS = ("nama_produk", "product_name", "produk", "product", "nama", "name", "title", "judul", "item", "sku",
             "listing")
BRAND_COLS = ("brand", "merek", "merk")
SERIES_COLS = ("series", "seri", "varian", "variant", "tipe", "type")
PRICE_COLS = ("harga_per_liter", "price_per_liter", "harga_l", "harga", "price", "harga_jual", "hj", "selling_price")
LITER_COLS = ("liter", "isi", "volume", "ukuran", "kemasan", "pack", "size", "isi_kemasan", "pack_size")
PLATFORM_COLS = ("marketplace", "platform", "channel", "toko", "store", "situs", "e_commerce", "ecommerce")


def parse_mode(value: str) -> tuple[str, str]:
    """'' (belum ditanyakan) / ('survei','') / ('file', file_id|'') / ('bq', 'project.dataset.table')."""
    s = (value or "").strip()
    low = s.lower()
    if not s:
        return "", ""
    if low.startswith("bq:") or low.startswith("bigquery:"):
        return "bq", s.split(":", 1)[1].strip().strip("`")
    if _TABLE.match(s.strip("`")):
        return "bq", s.strip("`")
    if low.startswith("file"):
        return "file", s.split(":", 1)[1].strip() if ":" in s else ""
    if low in ("survei", "survey", "tidak", "tidak_ada", "tidak ada", "tanpa", "pakai survei", "harga survei") or \
            low.startswith(("survei", "tidak", "pakai survei", "gunakan survei")):
        return "survei", ""
    return "file", s                                             # selain itu dianggap ID file unggahan


def _norm(c: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(c).strip().lower()).strip("_")


def _pick(cols: dict[str, str], names: tuple[str, ...]) -> str | None:
    for n in names:
        if n in cols:
            return cols[n]
    for n in names:                                             # cocok sebagian (mis. "harga_marketplace")
        for k, orig in cols.items():
            if n in k.split("_") or k.startswith(n + "_") or k.endswith("_" + n):
                return orig
    return None


def _num(v: Any) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return None if v != v else float(v)                      # NaN
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if not s:
        return None
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", s):          # 125.000 / 125.000,50
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", s):        # 125,000.50
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


_LITER = re.compile(r"(\d+(?:[.,]\d+)?)\s*(ml|l|lt|ltr|liter|litre)\b", re.I)


def liters_of(v: Any) -> float | None:
    """'1L' -> 1; '800 ml' -> 0,8; '4 Liter' -> 4; angka polos: ≥ 50 dianggap ml, selain itu liter."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        if v != v or v <= 0:
            return None
        return v / 1000 if v >= 50 else float(v)
    m = _LITER.search(str(v))
    if m:
        x = float(m.group(1).replace(",", "."))
        return x / 1000 if m.group(2).lower() == "ml" else x
    n = _num(v)
    return liters_of(n) if n else None


def rows_from_frame(df) -> tuple[list[dict], str]:
    """DataFrame -> [{'nama','harga','liter','harga_l','platform'}], catatan. Baris tanpa harga/L dilewati."""
    cols = {_norm(c): c for c in df.columns}
    name_c, brand_c, ser_c = _pick(cols, NAME_COLS), _pick(cols, BRAND_COLS), _pick(cols, SERIES_COLS)
    price_c, lit_c, plat_c = _pick(cols, PRICE_COLS), _pick(cols, LITER_COLS), _pick(cols, PLATFORM_COLS)
    if not price_c or not (name_c or ser_c):
        return [], "kolom nama produk / harga tidak ditemukan"
    per_l = _norm(price_c) in ("harga_per_liter", "price_per_liter", "harga_l")
    out = []
    for rec in df.head(MAX_ROWS).to_dict("records"):
        nama = " ".join(str(rec.get(c) or "") for c in (brand_c, ser_c, name_c) if c).strip()
        harga = _num(rec.get(price_c))
        if not nama or not harga or harga <= 0:
            continue
        liter = 1.0 if per_l else (liters_of(rec.get(lit_c)) if lit_c else None) or liters_of(nama)
        if not liter:
            continue
        out.append({"nama": nama, "harga": harga, "liter": liter, "harga_l": harga / liter,
                    "platform": str(rec.get(plat_c) or "").strip() if plat_c else ""})
    return out, "" if out else "tidak ada baris dengan harga dan isi kemasan yang terbaca"


def fetch_table(table: str):
    """Baca tabel BigQuery (maks MAX_ROWS baris). Melempar bila nama tabel tidak sah / tidak ada izin."""
    table = table.strip().strip("`")
    if not _TABLE.match(table):
        raise ValueError("nama tabel harus project.dataset.table")
    import pandas as pd

    from .clients import bigquery_client

    job = bigquery_client().query(f"SELECT * FROM `{table}` LIMIT {MAX_ROWS}")
    return pd.DataFrame([dict(r.items()) for r in job.result()])


def for_products(rows: list[dict], products: list[dict]) -> dict[str, dict]:
    """{key produk sorotan: {'harga_l' (median), 'n', 'platform'}} untuk listing yang namanya memuat seri (+ brand)."""
    from .product_images import key, slug

    out = {}
    for h in products:
        ser, br = f"_{slug(h['series'])}_", f"_{slug(h['brand'])}_"
        hits = [r for r in rows if ser in f"_{slug(r['nama'])}_"]
        hits = [r for r in hits if br in f"_{slug(r['nama'])}_"] or hits
        if not hits:
            continue
        plats = sorted({r["platform"] for r in hits if r["platform"]})
        out[key(h["brand"], h["series"])] = {"harga_l": statistics.median(r["harga_l"] for r in hits), "n": len(hits),
                                             "platform": ", ".join(plats[:4])}
    return out
