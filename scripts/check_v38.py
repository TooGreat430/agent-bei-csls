"""Uji v3.8 / v3.8.1 dengan layanan sungguhan (jalankan di Cloud Shell, folder repo, .venv aktif).

    python scripts/check_v38.py                       # semua uji kecuali riset web
    python scripts/check_v38.py --web                 # + 1 panggilan riset web (biaya Google Search grounding)
    python scripts/check_v38.py --period 2026-Q4      # periode battlefield lain (default 2026-Q3)
    python scripts/check_v38.py --only battlefield    # satu bagian saja: skill | kalkulator | web | somix | battlefield

Bagian:
  1 skill       : 25 skill bisnis + _aturan.md terbaca, alias dikenali.
  2 kalkulator  : contoh rumus (ROAS, break even, elastisitas, sensitivitas harga) dihitung kode.
  3 web         : riset_web (Gemini Flash + Google Search) — hanya dengan --web.
  4 somix       : SO Mix sell-out BigQuery (kolom yang dikenali, bulan, porsi) + kecocokan tabel KLine.
  5 battlefield : dataset Retail × Planogram BigQuery + SO Mix -> laporan HTML & PPTX lokal di ./uji_v38/
                  (narasi versi aturan: cepat & gratis, angka sama dengan versi agent). Mencetak tabel P03D
                  dan halaman "LANJUTAN" untuk cek tata letak.
Tidak menulis apa pun ke bucket selain cache SO Mix (so_mix_cache/, 24 jam). Ringkasan LULUS/GAGAL di akhir.
"""
import argparse
import os
import sys
import time
import traceback
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv  # noqa: E402

load_dotenv()

RESULTS: list[tuple[str, bool, str]] = []


def section(title):
    print(f"\n=== {title} " + "=" * max(0, 72 - len(title)))


def record(name, ok, info=""):
    RESULTS.append((name, ok, info))
    print(f"{'LULUS' if ok else 'GAGAL'} · {name}" + (f" — {info}" if info else ""))


def run(name, fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        record(name, False, str(exc)[:300])


# --------------------------------------------------------------------------
def t_skill():
    section("1. Skill bisnis")
    from library_agent.tools import business_tools as bt

    skills = bt._skills()
    print("Jumlah skill:", len(skills))
    for k in sorted(skills):
        print("  -", k)
    ok_alias = all(bt.find(a) for a in ("swot", "market sizing", "elastisitas", "stp", "forecast"))
    record("25 skill terbaca", len(skills) == 25, f"{len(skills)} skill")
    record("aturan PTPL (_aturan.md) terbaca", bool(bt._rules().strip()))
    record("alias skill dikenali (swot, market sizing, elastisitas, stp, forecast)", ok_alias)


def t_calc():
    section("2. Kalkulator bisnis (angka dihitung kode)")
    from library_agent import business_calc as bc

    cases = [("roas", "revenue=150000000; ad_spend=30000000", ""),
             ("break_even", "fixed_cost=50000000; price=65000; variable_cost=40000", ""),
             ("elasticity", "q1=1000; q2=920; p1=60000; p2=64000", ""),
             ("price_change", "price=60000; volume=1000; unit_cost=40000; price_change_pct=5; elasticity_value=-1,2",
              "price_change_pct=-10,-5,0,5,10")]
    for rumus, nilai, var in cases:
        res = bc.hitung(rumus, bc.parse_values(nilai), var)
        print(f"  {rumus}: {res}")
    print("Jumlah rumus:", len(bc.FORMULAS))
    record("kalkulator 4 contoh berjalan", True, f"{len(bc.FORMULAS)} rumus")


def t_web():
    section("3. Riset web (Google Search grounding)")
    from library_agent import web_research
    from library_agent.config import live

    print("web_research_enabled:", live("web_research_enabled"))
    t0 = time.time()
    res = web_research.search("tren pasar pelumas motor Indonesia 2026", "dampak motor listrik")
    print(res["ringkasan"][:800])
    for s in res.get("sumber", [])[:6]:
        print("  sumber:", s.get("judul"), "·", s.get("url"))
    record("riset web mengembalikan ringkasan + sumber", bool(res["ringkasan"]) and bool(res.get("sumber")),
           f"{len(res.get('sumber', []))} sumber, {time.time() - t0:.1f} dtk")


def t_somix(end):
    section("4. SO Mix sell-out (P03D)")
    from library_agent import battlefield_dims as bdim
    from library_agent.clients import bigquery_client

    cfg = bdim._cfg()
    print("Tabel:", cfg["table"], "| override kolom (settings so_mix_columns):", cfg["columns"] or "-")
    cols = {f.name.upper() for f in bigquery_client().get_table(cfg["table"]).schema}
    picked = bdim.resolve_columns(cols, cfg["columns"])
    print("Kolom dikenali:", picked)
    print("Kolom tabel terkait:", sorted(c for c in cols if any(k in c for k in
                                                              ("SEG", "USE", "USAGE", "VISC", "SAE", "VOL", "KL"))))
    raw = bdim._via_sql(cfg, end)
    sh = bdim.shares_from_rows(raw.get("rows") or [])
    print(f"Bulan dipakai: {raw.get('month')} · {len(raw.get('rows') or [])} baris · {len(sh)} kategori")
    for k in sorted(sh):
        print(f"  {k[0]:<11}{k[1]:<11}{k[2]:<8} SO Mix {sh[k]:>10.4f}%   KLine {bdim.KLINE_CAGR.get(k, '-')}")
    au = raw.get("audit") or {}
    tot = (au.get("kl_mapped") or 0) + (au.get("kl_skipped") or 0)
    if tot:
        print(f"Volume terpetakan ke Segmen × Usage × Viskositas oli mesin: {au['kl_mapped']:.4f} KL dari {tot:.4f} KL "
              f"({au['kl_mapped'] / tot * 100:.2f}%)")
        print("KL per segmen hasil pemetaan:", {k: round(v, 4) for k, v in (au.get("kl_by_segment") or {}).items()})
        print("Contoh produk terbesar per kategori (cek pemetaan):")
        for cat, items in sorted((au.get("examples") or {}).items()):
            print(f"  [{cat}]")
            for nm, kl in items:
                print(f"      {kl:>12.4f} KL  {nm}")
        print("Produk dilewati terbesar (bukan oli mesin / segmen tak dikenal / tanpa grade di nama):")
        for nm, kl in au.get("top_skipped", [])[:25]:
            print(f"  {kl:>12.4f} KL  {nm}")
    hit = [k for k in bdim.KLINE_CAGR if k in sh]
    print("Kategori KLine yang punya SO Mix:", len(hit), "dari", len(bdim.KLINE_CAGR))
    record("SO Mix via BigQuery (segmen MCO/PCO/COMMERCIAL terbaca)", any(k[0] in bdim.SEGMENTS for k in sh),
           f"bulan {raw.get('month')}, {len(sh)} kategori")
    record("kategori KLine cocok dengan SO Mix (≥ 10 dari 17)", len(hit) >= 10, f"{len(hit)} cocok")
    out = bdim.so_mix(end)  # jalur lengkap yang dipakai agent (cache + cadangan Data Agent)
    record("so_mix() jalur agent berisi data", bool(out.get("shares")), f"sumber {out.get('source')}")


def t_battlefield(period):
    section("5. Laporan Battlefield (BigQuery + SO Mix) — HTML & PPTX lokal")
    from library_agent import battlefield_report as br
    from library_agent import ptpl_design
    from library_agent.tools import report_tools as rt

    t0 = time.time()
    ds, err = rt.battlefield_dataset(SimpleNamespace(state={}), period=period)
    if ds is None:
        record("dataset battlefield", False, err)
        return
    so = ds.get("so_mix") or {}
    print(f"Dataset {time.time() - t0:.1f} dtk · {len(ds.get('pairs', []))} KIMAP · SO Mix tersedia: "
          f"{so.get('available')} ({so.get('source')} {so.get('month')})")
    print("\nP03D (indeks prioritas 5 dimensi):")
    print(f"  {'Kategori':<28}{'KLine':>7}{'SO Mix':>9}{'Dyn':>5}{'SO':>5}{'Hrg':>5}{'Eko':>5}{'Rak':>5}"
          f"{'Indeks':>8}  Bukti")
    for r in ds.get("priorities", []):
        print(f"  {r['label'][:27]:<28}{str(r['kline_cagr'] if r['kline_cagr'] is not None else '—'):>7}"
              f"{str(r['so_mix'] if r['so_mix'] is not None else '—'):>9}"
              f"{str(r['idx_dyn'] if r['idx_dyn'] is not None else '—'):>5}"
              f"{str(r['idx_so'] if r['idx_so'] is not None else '—'):>5}"
              f"{str(r['idx_price'] if r['idx_price'] is not None else '—'):>5}"
              f"{str(r['idx_eco'] if r['idx_eco'] is not None else '—'):>5}"
              f"{str(r['idx_plan'] if r['idx_plan'] is not None else '—'):>5}"
              f"{r['band'] + ' ' + str(r['priority']):>8}  {r['coverage']}/5 {r['evidence_gap']}")
    pages = br.build_pages(ds, br.fallback_narrative(ds))
    lanjut = [p["kicker"] for p in pages if "LANJUTAN" in p.get("kicker", "")]
    print(f"\nJumlah halaman: {len(pages)} · halaman lanjutan: {len(lanjut)}")
    for k in lanjut:
        print("  -", k)
    os.makedirs("uji_v38", exist_ok=True)
    title = f"UJI Battlefield {period}"
    for fmt, fn in (("html", "render_html"), ("pptx", "render_pptx")):
        path = os.path.join("uji_v38", f"battlefield_{period}.{fmt}")
        with open(path, "wb") as f:
            f.write(getattr(ptpl_design, fn)(pages, title))
        print("Tersimpan:", path)
    p03d = next((p for p in pages if "P03D" in p.get("kicker", "")), None)
    record("dataset battlefield + P03D terisi", bool(ds.get("priorities")) and p03d is not None,
           f"{len(ds.get('priorities', []))} kategori")
    record("P03D memakai SO Mix", any(r["so_mix"] is not None for r in ds.get("priorities", [])))
    record("P03D memakai KLine", any(r["kline_cagr"] is not None for r in ds.get("priorities", [])))
    est = [round(sum(br._est(b) for b in p.get("blocks") or []), 1) for p in pages if not p.get("layout")]
    record("perkiraan tinggi tiap halaman ≤ batas", all(h <= br.BODY_PT + 60 for h in est),
           f"tertinggi {max(est or [0])} pt (batas {br.BODY_PT})")


# --------------------------------------------------------------------------
def main():
    from datetime import date

    from library_agent import planogram_data as pdm

    ap = argparse.ArgumentParser()
    ap.add_argument("--web", action="store_true", help="jalankan juga riset web (berbiaya)")
    ap.add_argument("--period", default="2026-Q3")
    ap.add_argument("--only", default="", help="skill | kalkulator | web | somix | battlefield")
    a = ap.parse_args()
    end = date.fromisoformat(str(pdm.parse_period(a.period)["end"])[:10])
    steps = [("skill", lambda: t_skill()), ("kalkulator", lambda: t_calc()), ("web", lambda: t_web()),
             ("somix", lambda: t_somix(end)), ("battlefield", lambda: t_battlefield(a.period))]
    for name, fn in steps:
        if a.only and a.only != name:
            continue
        if name == "web" and not (a.web or a.only == "web"):
            continue
        run(name, fn)
    section("RINGKASAN")
    for name, ok, info in RESULTS:
        print(f"  {'LULUS' if ok else 'GAGAL'} · {name}" + (f" — {info}" if info else ""))
    bad = sum(1 for _, ok, _ in RESULTS if not ok)
    print(f"\n{len(RESULTS) - bad} lulus, {bad} gagal.")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
