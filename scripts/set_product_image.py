"""Kelola pustaka foto SKU untuk laporan Battlefield (kartu produk sorotan), tanpa deploy.

    python scripts/set_product_image.py list
    python scripts/set_product_image.py upload "YAMALUBE" "4T SILVER" foto_yamalube.jpg
    python scripts/set_product_image.py hapus "YAMALUBE" "4T SILVER"
    python scripts/set_product_image.py cek "SHELL" "RIMULA R4 PLUS" [15W-40]   # sumber foto yang akan dipakai

Brand & series ditulis seperti di data planogram (BRAND, SERIES). Foto pustaka mengalahkan foto Visual Merchandiser;
dipakai otomatis bila produk tersebut menjadi produk sorotan laporan. Format JPG/PNG/WEBP, maks 3 MB. Berlaku untuk
laporan berikutnya (±5 menit). `cek` menguji urutan sumber (pustaka -> Visual Merchandiser) dan menyimpan contohnya.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv  # noqa: E402

load_dotenv()
from library_agent import product_images as pi  # noqa: E402
from library_agent.clients import storage_client  # noqa: E402
from library_agent.config import settings  # noqa: E402

args = sys.argv[1:] or ["list"]
bucket = storage_client().bucket(settings.bucket)
if args[0] == "list":
    blobs = list(bucket.list_blobs(prefix=pi.folder() + "/"))
    for b in blobs:
        print(f"  {b.name.rsplit('/', 1)[-1]:<50} {b.size:>9} byte")
    print(f"{len(blobs)} foto di gs://{settings.bucket}/{pi.folder()}/")
elif args[0] == "upload" and len(args) == 4:
    data = open(args[3], "rb").read()
    if not pi.usable(data):
        sys.exit("Foto tidak terbaca, lebih dari 3 MB, atau terlalu kecil.")
    print("Tersimpan:", pi.save(args[1], args[2], data))
elif args[0] == "cek" and len(args) in (3, 4):
    visc = args[3] if len(args) == 4 else ""
    for c in pi.vm_candidates(args[1], args[2], visc):
        print(f"  kandidat VM: {'tervalidasi' if c['validated'] else 'confidence tinggi'}  gs://{c['bucket']}/{c['path']}")
    data, src = pi.lookup(args[1], args[2], visc)
    if data:
        out = f"cek_{pi.key(args[1], args[2])}.jpg"
        open(out, "wb").write(data)
        print(f"Dipakai: {src} -> contoh disimpan ke {out}")
    else:
        print("Tidak ada foto; laporan menampilkan kotak 'Foto produk belum tersedia'.")
elif args[0] == "hapus" and len(args) == 3:
    n = 0
    for ext in pi.EXTS:
        b = bucket.blob(f"{pi.folder()}/{pi.key(args[1], args[2])}.{ext}")
        if b.exists():
            b.delete()
            n += 1
    print(f"Dihapus {n} file.")
else:
    sys.exit(__doc__)
