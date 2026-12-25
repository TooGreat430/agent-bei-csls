"""Cek SO Mix Battlefield P03D (jalankan di Cloud Shell, folder repo, .venv aktif).

    python scripts/check_so_mix.py                # akhir periode default 2026-09-30
    python scripts/check_so_mix.py --end 2026-12-31 --data-agent   # juga uji jalur cadangan Data Agent

Mencetak: kolom tabel sell-out yang dikenali (segment/usage/viscosity/volume/date), bulan yang dipakai, SO Mix per
Segmen × Usage × Viskositas, dan kecocokan dengan tabel KLine. Tidak menulis cache ke bucket.
Bila kolom salah dikenali, timpa lewat settings.json: "so_mix_columns": "usage=USED_FOR,viscosity=VISCO,volume=..."
"""
import argparse
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv  # noqa: E402

load_dotenv()
from library_agent import battlefield_dims as bdim  # noqa: E402
from library_agent.clients import bigquery_client  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--end", default="2026-09-30")
    ap.add_argument("--data-agent", action="store_true")
    a = ap.parse_args()
    end = date.fromisoformat(a.end)
    cfg = bdim._cfg()
    print("Tabel:", cfg["table"], "| override kolom:", cfg["columns"] or "-")
    cols = {f.name.upper() for f in bigquery_client().get_table(cfg["table"]).schema}
    picked = bdim.resolve_columns(cols, cfg["columns"])
    print("Kolom dikenali:", picked)
    print("Kolom tabel (mengandung SEG/USE/VISC/VOL/KL):",
          sorted(c for c in cols if any(k in c for k in ("SEG", "USE", "USAGE", "VISC", "SAE", "VOL", "KL"))))
    raw = bdim._via_sql(cfg, end)
    report(raw, "SQL")
    if a.data_agent:
        report(bdim._via_data_agent(end), "Data Agent")


def report(raw, name):
    shares = bdim.shares_from_rows(raw.get("rows") or [])
    au = raw.get("audit") or {}
    if au:
        print(f"[{name}] KL terpetakan {au.get('kl_mapped')} · dilewati {au.get('kl_skipped')}")
        for nm, kl in au.get("top_skipped", []):
            print(f"    dilewati {kl:>12.4f} KL  {nm}")
    print(f"\n=== {name}: {len(raw.get('rows') or [])} baris · bulan {raw.get('month')} · {len(shares)} kategori ===")
    for k in sorted(shares):
        kl = bdim.KLINE_CAGR.get(k, "tidak ada di KLine")
        print(f"  {k[0]:<11}{k[1]:<11}{k[2]:<8} SO Mix {shares[k]:>9.4f}%   KLine {kl}")
    miss = [k for k in bdim.KLINE_CAGR if k not in shares]
    print("Kategori KLine tanpa SO:", miss or "-")


if __name__ == "__main__":
    main()
