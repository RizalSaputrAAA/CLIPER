"""Uji server: aturan masukan dan kesepakatan file dengan program proses."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import server
from fastapi.testclient import TestClient

ALAMAT = "http://127.0.0.1:8765"


class UjiServer(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.akar = Path(d.name)
        self.folder = self.akar / "video"
        self.folder.mkdir()
        (self.folder / "a.mp4").write_bytes(b"x")
        # main.py tiruan, supaya yang diuji hanya kesepakatan filenya.
        (self.akar / "main.py").write_text(
            "import json,sys,time\nfrom pathlib import Path\n"
            "p=Path(sys.argv[2]); d=json.loads(p.read_text(encoding='utf-8'))\n"
            "k=p.with_name('kemajuan.json')\n"
            "if d.get('jumlah')==20: sys.exit(3)\n"
            "k.write_text(json.dumps({'tahap':'potong','persen':7,'nama':'dari unduhan','hasil':d['video'] or d['tautan']}))\n"
            "time.sleep(30 if d.get('jumlah')==9 else 0)\n", encoding="utf-8")
        (self.akar / "web").mkdir()
        p = mock.patch.object(server, "AKAR", self.akar)
        p.start()
        self.addCleanup(p.stop)
        self.web = TestClient(server.buat_aplikasi(self.folder, 8765), base_url=ALAMAT)

    def tunggu(self):
        for _ in range(100):
            s = self.web.get("/api/proses").json()
            if not s["jalan"]:
                return s
            time.sleep(0.1)
        self.fail("proses tidak selesai")

    def test_proses_selesai(self):
        r = self.web.post("/api/proses", json={"video": "a.mp4"})
        self.assertEqual((r.status_code, r.json()["jalan"], r.json()["nama"]), (200, True, "a"))
        s = self.tunggu()
        self.assertEqual((s["akhir"], s["persen"], s["hasil"], s["nama"]), ("selesai", 7, "../a.mp4", "a"))
        isi = json.loads((self.folder / ".kerja" / "pekerjaan.json").read_text(encoding="utf-8"))
        self.assertEqual((isi["mode"], isi["jumlah"]), ("wajah", 3))

    def test_satu_video_dalam_satu_waktu_dan_batal(self):
        self.web.post("/api/proses", json={"video": "a.mp4", "jumlah": 9})
        self.assertEqual(self.web.post("/api/proses", json={"video": "a.mp4"}).status_code, 409)
        self.assertEqual(self.web.post("/api/proses", json={"tautan": "https://youtu.be/dQw4w9WgXcQ"}).status_code, 409)
        self.web.post("/api/proses/batal")
        self.assertEqual(self.tunggu()["akhir"], "batal")

    def test_program_mati_mendadak(self):
        self.web.post("/api/proses", json={"video": "a.mp4", "jumlah": 20})
        s = self.tunggu()
        self.assertEqual(s["akhir"], "gagal")
        self.assertIn("berhenti mendadak", s["galat"])

    def test_tautan(self):
        r = self.web.post("/api/proses", json={"tautan": "https://jahat.id/x"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("Tautannya salah", r.json()["detail"])
        alamat = " https://youtu.be/dQw4w9WgXcQ?si=x "
        self.assertEqual(self.web.post("/api/proses", json={"tautan": alamat, "jumlah": 5, "mode": "blur"}).status_code, 200)
        s = self.tunggu()
        self.assertEqual((s["hasil"], s["nama"]), (alamat, "dari unduhan"))
        isi = json.loads((self.folder / ".kerja" / "pekerjaan.json").read_text(encoding="utf-8"))
        self.assertEqual((isi["jumlah"], isi["mode"]), (5, "blur"))

    def test_harus_salah_satu_sumber(self):
        for isi in ({}, {"video": "a.mp4", "tautan": "https://youtu.be/dQw4w9WgXcQ"}):
            self.assertEqual(self.web.post("/api/proses", json=isi).status_code, 400)

    def test_masukan_ditolak(self):
        for isi, kode in (({"video": "../a.mp4"}, 404), ({"video": "a.mp4", "mode": "x"}, 422),
                          ({"video": "a.mp4", "jumlah": 21}, 422)):
            self.assertEqual(self.web.post("/api/proses", json=isi).status_code, kode)
        r = self.web.post("/api/proses", json={"video": "a.mp4"}, headers={"Origin": "https://jahat.id"})
        self.assertEqual(r.status_code, 403)

    def test_unduh_klip(self):
        f = self.folder / "hasil_a"
        f.mkdir()
        (f / "daftar_klip.json").write_text("[]")
        (f / "klip_1.mp4").write_bytes(b"klip")
        self.assertNotIn("content-disposition", self.web.get("/hasil/a/klip_1.mp4?v=1").headers)
        r = self.web.get("/hasil/a/klip_1.mp4?v=1&unduh=true")
        self.assertIn("a_klip_1.mp4", r.headers["content-disposition"])
        for jalur in ("/.env", "/hasil/a/daftar_klip.json", "/hasil/..%2f..%2f.env/klip_1.mp4"):
            self.assertEqual(self.web.get(jalur).status_code, 404, jalur)


if __name__ == "__main__":
    unittest.main()
