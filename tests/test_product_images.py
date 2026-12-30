"""Uji foto SKU produk sorotan: unggahan user -> pustaka -> Visual Merchandiser -> tanpa foto (tidak pernah error)."""
import io
import os
import sys
import unittest
from types import SimpleNamespace as NS
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import _stubs  # noqa: E402

_stubs.install()

from PIL import Image  # noqa: E402

from library_agent import product_images as pi  # noqa: E402


def img(w=80, h=120, fmt="PNG"):
    b = io.BytesIO()
    Image.new("RGB", (w, h), (200, 60, 60)).save(b, fmt)
    return b.getvalue()


PNG, JPG, TINY = img(), img(fmt="JPEG"), img(10, 10)


class _Blob:
    def __init__(self, store, name):
        self.store, self.name = store, name

    def exists(self):
        return self.name in self.store

    def download_as_bytes(self):
        if self.name not in self.store:
            raise FileNotFoundError(self.name)
        return self.store[self.name]


def storage(stores):
    """stores: {bucket: {path: bytes}}"""
    return NS(bucket=lambda b: NS(blob=lambda p: _Blob(stores.setdefault(b, {}), p)))


class BasicsTest(unittest.TestCase):
    def setUp(self):
        pi._cache.clear()

    def test_key_slug_mime(self):
        self.assertEqual(pi.key("SHELL", "Helix HX7 Plus"), "shell__helix_hx7_plus")
        self.assertEqual(pi.key(" Pertamina ", "Enduro Matic-G"), "pertamina__enduro_matic_g")
        self.assertEqual(pi.mime(PNG), "image/png")
        self.assertEqual(pi.mime(JPG), "image/jpeg")
        self.assertEqual(pi.lookup("", ""), (None, ""))

    def test_usable(self):
        self.assertTrue(pi.usable(PNG))
        self.assertFalse(pi.usable(TINY))
        self.assertFalse(pi.usable(b"bukan gambar"))
        self.assertFalse(pi.usable(None))

    def test_parse_and_match(self):
        got = pi.parse_assignments("SHELL Rimula R4 Plus=d3; Castrol GTX : d4\nasal")
        self.assertEqual(got, [("SHELL Rimula R4 Plus", "d3"), ("Castrol GTX", "d4")])
        items = [{"brand": "SHELL", "series": "Rimula R4"}, {"brand": "SHELL", "series": "Rimula R4 Plus"},
                 {"brand": "CASTROL", "series": "Gtx"}]
        self.assertEqual(pi.match("shell rimula r4 plus", items)["series"], "Rimula R4 Plus")
        self.assertEqual(pi.match("Castrol GTX 20W-50", items)["brand"], "CASTROL")
        self.assertIsNone(pi.match("Yamalube Silver", items))


class LookupOrderTest(unittest.TestCase):
    def setUp(self):
        pi._cache.clear()

    def test_library_wins(self):
        stores = {"lib": {f"{pi.folder()}/shell__rimula_r4_plus.png": PNG}}
        with mock.patch("library_agent.clients.storage_client", return_value=storage(stores)), \
                mock.patch("library_agent.config.settings", NS(bucket="lib")), \
                mock.patch.object(pi, "vm_candidates") as vm:
            self.assertEqual(pi.lookup("SHELL", "Rimula R4 Plus"), (PNG, pi.SRC_LIBRARY))
            vm.assert_not_called()

    def test_vm_fallback_skips_missing_and_tiny(self):
        stores = {"vm": {"a/1.jpg": TINY, "b/2.jpg": JPG}}
        cands = [{"bucket": "vm", "path": "x/0.jpg"}, {"bucket": "vm", "path": "a/1.jpg"},
                 {"bucket": "vm", "path": "b/2.jpg"}]
        with mock.patch("library_agent.clients.storage_client", return_value=storage(stores)), \
                mock.patch("library_agent.config.settings", NS(bucket="lib")), \
                mock.patch("library_agent.config.live", return_value=True), \
                mock.patch.object(pi, "vm_candidates", return_value=cands):
            self.assertEqual(pi.lookup("SHELL", "Rimula R4 Plus", "15W-40"), (JPG, pi.SRC_VM))
        with mock.patch.object(pi, "vm_candidates", side_effect=AssertionError("cache")):
            self.assertEqual(pi.find("SHELL", "Rimula R4 Plus", "15W-40"), JPG)  # dari cache

    def test_vm_disabled_and_errors_never_raise(self):
        with mock.patch("library_agent.clients.storage_client", side_effect=RuntimeError("izin")):
            self.assertEqual(pi.lookup("X", "Y"), (None, ""))
        pi._cache.clear()
        with mock.patch("library_agent.clients.storage_client", return_value=storage({})), \
                mock.patch("library_agent.config.settings", NS(bucket="lib")), \
                mock.patch("library_agent.config.live", side_effect=lambda n: n != "vm_image_enabled"), \
                mock.patch.object(pi, "vm_candidates") as vm:
            self.assertEqual(pi.lookup("X", "Z"), (None, ""))
            vm.assert_not_called()


class VmCandidatesTest(unittest.TestCase):
    def test_paths_and_query(self):
        seen = {}
        rows = [{"img_id": "u1", "sku_name": "RIMULA R4 PLUS#15W-40#5.0", "conf": 0.7, "status": "SALAH",
                 "dst_object": "gs://other/shelves/processed_image/RIMULA R4 PLUS#15W-40#5.0/u1.jpg"},
                {"img_id": "u2", "sku_name": "RIMULA R4 PLUS#15W-40#5.0", "conf": 0.99, "status": "BENAR",
                 "dst_object": "shelves/processed_image/RIMULA R4 PLUS#15W-40#5.0/u2.jpg"},
                {"img_id": "u3", "sku_name": "RIMULA R4 PLUS#15W-40#1.0", "conf": 0.95, "status": None,
                 "dst_object": None}]

        class Job:
            def result(self):
                return [NS(items=lambda r=r: r.items()) for r in rows]

        def query(sql, job_config=None):
            seen["sql"], seen["params"] = sql, job_config["query_parameters"]
            return Job()

        live = {"vm_image_min_confidence": 0.9, "vm_image_dataset": "vm-p.ptpl_result",
                "vm_image_bucket": "vmb", "vm_image_prefix": "shelves/processed_image"}
        fake_bq = NS(ScalarQueryParameter=lambda *a: a, QueryJobConfig=lambda **k: k)
        import contextlib
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.dict(sys.modules, {"google.cloud.bigquery": fake_bq}))
            gc = sys.modules.get("google.cloud")
            if gc is not None:   # Cloud Shell: bigquery asli sudah terimpor uji lain -> atribut paket ikut diganti
                stack.enter_context(mock.patch.object(gc, "bigquery", fake_bq, create=True))
            stack.enter_context(mock.patch("library_agent.clients.bigquery_client", return_value=NS(query=query)))
            stack.enter_context(mock.patch("library_agent.config.live", side_effect=live.get))
            out = pi.vm_candidates("shell", "Rimula R4 Plus", "15w-40")
        self.assertIn("`vm-p.ptpl_result.planogram_validation_log`", seen["sql"])
        self.assertIn("l.status = 'SALAH' AND c.sku_name = l.corrected_sku", seen["sql"])
        self.assertNotIn("TIDAK_DAPAT", seen["sql"])
        self.assertIn(("series", "STRING", "RIMULA R4 PLUS"), seen["params"])
        self.assertIn(("visc", "STRING", "15W-40"), seen["params"])
        self.assertEqual([(c["bucket"], c["path"]) for c in out], [
            ("other", "shelves/processed_image/RIMULA R4 PLUS#15W-40#5.0/u1.jpg"),
            ("vmb", "shelves/processed_image/RIMULA R4 PLUS#15W-40#5.0/u2.jpg"),
            ("vmb", "shelves/processed_image/RIMULA R4 PLUS#15W-40#1.0/u3.jpg")])
        self.assertEqual([c["validated"] for c in out], [True, True, False])


if __name__ == "__main__":
    unittest.main()
