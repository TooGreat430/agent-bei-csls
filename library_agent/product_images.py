"""Foto SKU untuk laporan (kartu "produk sorotan" di template Battlefield).

Foto MENGIKUTI produk yang di-highlight laporan (arahan tim MIR, 16 Des 2026): kode memilih produk sorotan dari data
(leader kompetitor di white space terbesar tiap segmen), lalu mencari fotonya berurutan (fleksibel, 17 Des 2026):

  1. Foto yang DIUNGGAH USER di chat untuk produk itu (parameter `foto_produk` alat laporan) — juga disimpan ke
     pustaka supaya laporan berikutnya ikut memakainya.
  2. Pustaka agent di bucket:  gs://<bucket>/ge-docs-agent/config/product_images/<brand>__<series>.<jpg|png|webp>
     (`python scripts/set_product_image.py upload "SHELL" "RIMULA R4 PLUS" foto.jpg`, tanpa deploy).
  3. Project visual-merchandiser: crop rak hasil deteksi model di
     gs://visual-merchandisers-bucket-prod/shelves/processed_image/<SERIES#VISKOSITAS#KEMASAN>/<img_id>.jpg.
     Dipilih HANYA crop yang benar: sudah divalidasi manual (planogram_validation_log status BENAR, atau SALAH yang
     label koreksinya = SKU ini; file diambil dari dst_object) — diutamakan — atau belum divalidasi tetapi
     confidence model ≥ `vm_image_min_confidence` (default 0,9). TIDAK_DAPAT_DIVALIDASI tidak pernah dipakai.
     Viskositas yang sama dengan kategori sorotan diutamakan.
  4. Tidak ada / gagal -> None; laporan menampilkan kotak "Foto produk belum tersedia" (bukan error).

Harga di kartu TIDAK diambil dari foto/marketplace: selalu harga/L hasil survei (dihitung kode).
Tidak ada pencarian gambar dari web (risiko salah produk/hak cipta).
"""
from __future__ import annotations

import io
import logging
import re
import time

logger = logging.getLogger(__name__)
EXTS = ("jpg", "jpeg", "png", "webp")
MAX_BYTES = 3 * 1024 * 1024
MIN_SIDE = 40          # crop lebih kecil dari ini (px) dianggap tidak layak tampil
MAX_TRIES = 6          # kandidat crop visual-merchandiser yang dicoba diunduh
TTL = 300              # detik; foto pustaka yang baru diunggah terbaca tanpa deploy/restart
VM_TTL = 6 * 3600      # hasil visual-merchandiser jarang berubah; hemat kueri BigQuery
_cache: dict[str, tuple[float, float, bytes | None, str]] = {}

SRC_CHAT, SRC_LIBRARY, SRC_VM = "unggahan user", "pustaka foto", "visual merchandiser"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text or "").lower()).strip("_")


def key(brand: str, series: str) -> str:
    return f"{slug(brand)}__{slug(series)}"


def folder() -> str:
    from .config import _internal

    return _internal("config/product_images")


def mime(data: bytes) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def usable(data: bytes | None) -> bool:
    """Gambar terbaca, ukuran wajar, tidak terlalu kecil."""
    if not data or len(data) > MAX_BYTES:
        return False
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(data))
        img.load()
        return min(img.size) >= MIN_SIDE
    except Exception:  # noqa: BLE001
        return False


# ==========================================================================
# 2. Pustaka agent
# ==========================================================================
def _library(k: str) -> bytes | None:
    from .clients import storage_client
    from .config import settings

    bucket = storage_client().bucket(settings.bucket)
    for ext in EXTS:
        blob = bucket.blob(f"{folder()}/{k}.{ext}")
        if blob.exists():
            raw = blob.download_as_bytes()
            return raw if usable(raw) else None
    return None


def save(brand: str, series: str, data: bytes) -> str:
    """Simpan foto ke pustaka (satu foto per produk; menimpa yang lama). Kembalikan path GCS."""
    from .clients import storage_client
    from .config import settings

    bucket = storage_client().bucket(settings.bucket)
    k = key(brand, series)
    for old in EXTS:
        b = bucket.blob(f"{folder()}/{k}.{old}")
        if b.exists():
            b.delete()
    ext = {"image/png": "png", "image/webp": "webp"}.get(mime(data), "jpg")
    name = f"{folder()}/{k}.{ext}"
    bucket.blob(name).upload_from_string(data, content_type=mime(data))
    _cache.pop(k, None)
    return f"gs://{settings.bucket}/{name}"


# ==========================================================================
# 3. Visual merchandiser (crop rak tervalidasi / confidence tinggi)
# ==========================================================================
VM_SQL = """
WITH cand AS (
  SELECT img_id, sku_name, MAX(sku_confidence) AS conf, MAX(dt_pr) AS dt
  FROM `{ds}.planogram`
  WHERE UPPER(TRIM(BRAND)) = @brand AND UPPER(TRIM(SERIES)) = @series
    AND img_id IS NOT NULL AND sku_name IS NOT NULL
  GROUP BY img_id, sku_name),
log AS (
  SELECT img_id, status, predicted_sku, corrected_sku, dst_object
  FROM `{ds}.planogram_validation_log`
  WHERE img_id IN (SELECT img_id FROM cand)
  QUALIFY ROW_NUMBER() OVER (PARTITION BY img_id ORDER BY validated_at DESC) = 1)
SELECT c.img_id, c.sku_name, c.conf, l.status, l.dst_object
FROM cand c LEFT JOIN log l USING (img_id)
WHERE (l.status = 'BENAR' AND c.sku_name = l.predicted_sku)
   OR (l.status = 'SALAH' AND c.sku_name = l.corrected_sku)
   OR (l.img_id IS NULL AND c.conf >= @min_conf)
ORDER BY IF(l.status IS NULL, 1, 0),
         IF(UPPER(SPLIT(c.sku_name, '#')[SAFE_OFFSET(1)]) = @visc, 0, 1),
         c.conf DESC, c.dt DESC
LIMIT {limit}
"""


def vm_candidates(brand: str, series: str, viscosity: str = "") -> list[dict]:
    """Kandidat crop (terurut: tervalidasi dulu, viskositas sama, confidence, terbaru) -> [{bucket, path, ...}]."""
    from google.cloud import bigquery

    from .clients import bigquery_client
    from .config import live

    up = lambda v: str(v or "").strip().upper()  # noqa: E731
    params = [bigquery.ScalarQueryParameter("brand", "STRING", up(brand)),
              bigquery.ScalarQueryParameter("series", "STRING", up(series)),
              bigquery.ScalarQueryParameter("visc", "STRING", up(viscosity)),
              bigquery.ScalarQueryParameter("min_conf", "FLOAT64", float(live("vm_image_min_confidence")))]
    sql = VM_SQL.format(ds=live("vm_image_dataset"), limit=MAX_TRIES)
    rows = bigquery_client().query(sql, job_config=bigquery.QueryJobConfig(query_parameters=params)).result()
    vm_bucket, prefix = live("vm_image_bucket"), str(live("vm_image_prefix")).strip("/")
    out = []
    for r in rows:
        r = dict(r.items())
        dst = str(r.get("dst_object") or "")
        if r.get("status") and dst:
            if dst.startswith("gs://"):
                b, _, p = dst[5:].partition("/")
            else:
                b, p = vm_bucket, dst.lstrip("/")
        else:
            b, p = vm_bucket, f"{prefix}/{r['sku_name']}/{r['img_id']}.jpg"
        out.append({"bucket": b, "path": p, "img_id": r["img_id"], "sku_name": r["sku_name"],
                    "validated": bool(r.get("status"))})
    return out


def _vm(brand: str, series: str, viscosity: str) -> bytes | None:
    from .clients import storage_client
    from .config import live

    if not live("vm_image_enabled"):
        return None
    client = storage_client()
    for c in vm_candidates(brand, series, viscosity):
        try:
            raw = client.bucket(c["bucket"]).blob(c["path"]).download_as_bytes()
        except Exception:  # noqa: BLE001 - file dipindah/dihapus: coba kandidat berikutnya
            continue
        if usable(raw):
            return raw
    return None


# ==========================================================================
# Pencarian berurutan
# ==========================================================================
def lookup(brand: str, series: str, viscosity: str = "") -> tuple[bytes | None, str]:
    """(foto, sumber) dari pustaka lalu visual-merchandiser. Tidak pernah melempar error."""
    k = key(brand, series)
    if not k.strip("_") or not slug(series):
        return None, ""
    ck = f"{k}#{slug(viscosity)}"
    hit = _cache.get(ck)
    if hit and time.monotonic() - hit[0] < hit[1]:
        return hit[2], hit[3]
    for src, fn, ttl in ((SRC_LIBRARY, lambda: _library(k), TTL),
                         (SRC_VM, lambda: _vm(brand, series, viscosity), VM_TTL)):
        try:
            data = fn()
        except Exception:  # noqa: BLE001 - izin/bucket/BigQuery bermasalah: lanjut ke sumber berikutnya
            logger.warning("Foto produk %s dari %s tidak terbaca", k, src, exc_info=True)
            continue
        if data:
            _cache[ck] = (time.monotonic(), ttl, data, src)
            return data, src
    _cache[ck] = (time.monotonic(), TTL, None, "")
    return None, ""


def find(brand: str, series: str, viscosity: str = "") -> bytes | None:
    return lookup(brand, series, viscosity)[0]


# ==========================================================================
# 1. Unggahan user di chat
# ==========================================================================
def parse_assignments(text: str) -> list[tuple[str, str]]:
    """'SHELL Rimula R4 Plus=d3; Castrol GTX = d5' -> [("SHELL Rimula R4 Plus", "d3"), ...]."""
    out = []
    for part in re.split(r"[;\n]+", str(text or "")):
        name, sep, doc = part.rpartition("=")
        if not sep:
            name, sep, doc = part.rpartition(":")
        if sep and name.strip() and doc.strip():
            out.append((name.strip(), doc.strip()))
    return out


def match(name: str, items: list[dict]) -> dict | None:
    """Produk sorotan yang dimaksud user: series harus tercantum; brand menentukan bila ada beberapa."""
    s = f"_{slug(name)}_"
    hits = [h for h in items if f"_{slug(h['series'])}_" in s]
    if len(hits) > 1:
        hits = [h for h in hits if f"_{slug(h['brand'])}_" in s] or hits
    return max(hits, key=lambda h: len(slug(h["series"]))) if hits else None
