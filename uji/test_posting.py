"""Uji posting: Google digantikan server tiruan yang mengikuti aturan unggahan bertahap YouTube."""
import json
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import server
from fastapi.testclient import TestClient
from posting import antrean, youtube


class Google:
    def __init__(self):
        self.sesi, self.jadi, self.permintaan, self.gangguan = {}, [], [], []
        self.izin, self.tolak_token = " ".join(youtube.IZIN), False
        luar = self

        class Penjawab(BaseHTTPRequestHandler):
            def jawab(self, kode, isi=None, **kepala):
                data = json.dumps(isi or {}).encode()
                self.send_response(kode)
                for k, v in kepala.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def semua(self):
                isi = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                jalur = urlsplit(self.path).path
                luar.permintaan.append((self.command, jalur, isi, dict(self.headers)))
                if jalur == "/token":
                    if luar.tolak_token:
                        return self.jawab(400, {"error": "invalid_grant"})
                    return self.jawab(200, {"access_token": "akses", "refresh_token": "segar",
                                            "expires_in": 3600, "scope": luar.izin})
                if jalur == "/api/channels":
                    return self.jawab(200, {"items": [{"id": "UC1", "snippet": {"title": "Kanal Uji"}}]})
                if jalur == "/unggah":
                    if luar.gangguan and luar.gangguan[0] == "kuota":
                        luar.gangguan.pop(0)
                        return self.jawab(403, {"error": {"errors": [{"reason": "quotaExceeded"}]}})
                    n = str(len(luar.sesi) + 1)
                    luar.sesi[n] = {"meta": json.loads(isi), "data": b"", "id": None}
                    return self.jawab(200, Location=f"{luar.alamat}/sesi/{n}")
                if jalur.startswith("/sesi/"):
                    s = luar.sesi.get(jalur.rsplit("/", 1)[1])
                    if not s:
                        return self.jawab(404)
                    rentang, total = self.headers["Content-Range"].split(" ")[1].split("/")
                    if rentang != "*" and not s["id"]:
                        assert int(rentang.split("-")[0]) == len(s["data"])
                        s["data"] += isi
                        if len(s["data"]) == int(total):
                            s["id"] = f"video{len(luar.jadi) + 1}"
                            luar.jadi.append(s)
                        if luar.gangguan and luar.gangguan[0] == "putus":
                            luar.gangguan.pop(0)
                            return self.jawab(503)  # data diterima, tetapi jawabannya hilang
                    if s["id"]:
                        return self.jawab(200, {"id": s["id"]})
                    return self.jawab(308, **({"Range": f"bytes=0-{len(s['data']) - 1}"} if s["data"] else {}))
                self.jawab(200)

            do_GET = do_POST = do_PUT = semua

            def log_message(self, *_):
                pass

        self.http = HTTPServer(("127.0.0.1", 0), Penjawab)
        self.alamat = f"http://127.0.0.1:{self.http.server_port}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()


class UjiPosting(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.akar = Path(d.name)
        (self.akar / "web").mkdir()
        (self.akar / ".env").write_text("YOUTUBE_CLIENT_ID=nomor\nYOUTUBE_CLIENT_SECRET=rahasia\n")
        hasil = self.akar / "video" / "hasil_a"
        hasil.mkdir(parents=True)
        self.isi = bytes(range(256)) * 40
        (hasil / "klip_1.mp4").write_bytes(self.isi)
        (hasil / "daftar_klip.json").write_text(json.dumps([{"file": "klip_1.mp4", "mulai": 24.0, "durasi": 23.4}]))
        self.google = Google()
        self.addCleanup(self.google.http.server_close)
        self.addCleanup(self.google.http.shutdown)
        a = self.google.alamat
        for objek, nama, nilai in ((server, "AKAR", self.akar), (youtube, "TOKEN", a + "/token"),
                                   (youtube, "CABUT", a + "/cabut"), (youtube, "API", a + "/api"),
                                   (youtube, "UNGGAH", a + "/unggah"), (youtube, "POTONGAN", 4096)):
            p = mock.patch.object(objek, nama, nilai)
            p.start()
            self.addCleanup(p.stop)
        self.buka()

    def buka(self):
        self.web = TestClient(server.buat_aplikasi(self.akar / "video", 8765), base_url="http://127.0.0.1:8765",
                              follow_redirects=False)
        self.web.__enter__()
        self.addCleanup(self.web.__exit__, None, None, None)

    def hubungkan(self):
        alamat = self.web.post("/api/youtube/hubungkan").json()["alamat"]
        q = parse_qs(urlsplit(alamat).query)
        return self.web.get("/api/youtube/kembali", params={"state": q["state"][0], "code": "kode"}), q

    def kirim(self, **ubah):
        return self.web.post("/api/posting", json={"klip": "a@24+23.4", "sumber": "a", "berkas": "klip_1.mp4",
                             "kanal": "UC1", "caption": "Judul <klip>", "waktu": "2099-01-01T19:00:00+07:00", **ubah})

    def tunggu(self, *status):
        for _ in range(150):
            d = self.web.get("/api/posting").json()["antrean"][0]
            if d["status"] in status:
                return d
            time.sleep(0.05)
        self.fail(d)

    def test_hubungkan_akun(self):
        r, q = self.hubungkan()
        self.assertEqual((q["redirect_uri"], q["code_challenge_method"], q["access_type"]),
                         (["http://127.0.0.1:8765/api/youtube/kembali"], ["S256"], ["offline"]))
        self.assertIn("terhubung", r.headers["location"])
        p = self.web.get("/api/posting")
        self.assertEqual(p.json()["akun"], [{"id": "UC1", "nama": "Kanal Uji", "putus": False}])
        self.assertNotIn("segar", p.text)
        self.web.delete("/api/youtube/UC1")
        self.assertEqual(self.web.get("/api/posting").json()["akun"], [])
        self.assertIn("/cabut", [x[1] for x in self.google.permintaan])

    def test_sambungan_palsu_ditolak(self):
        self.web.get("/api/youtube/kembali", params={"state": "palsu", "code": "kode"})
        self.google.izin = youtube.IZIN[0]
        r, _ = self.hubungkan()
        self.assertIn("Izinnya", r.headers["location"])
        self.assertEqual(self.web.get("/api/posting").json()["akun"], [])

    def test_tanpa_kunci(self):
        (self.akar / ".env").write_text("YOUTUBE_CLIENT_ID=\n")
        r = self.web.post("/api/youtube/hubungkan")
        self.assertEqual(r.status_code, 400)
        self.assertIn("YOUTUBE_CLIENT_ID", r.json()["detail"])

    def test_dijadwalkan_di_youtube(self):
        self.hubungkan()
        dekat = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 86400))
        self.assertEqual(self.kirim(waktu=dekat).status_code, 200)
        d = self.tunggu("terkirim")
        s = self.google.jadi[0]
        self.assertEqual((s["data"], d["video"]), (self.isi, "video1"))
        self.assertEqual(s["meta"]["snippet"]["title"], "Judul klip")
        self.assertEqual((s["meta"]["status"]["privacyStatus"], s["meta"]["status"]["publishAt"]),
                         ("private", dekat.replace("Z", "+00:00")))
        self.assertEqual(self.kirim(waktu=dekat).status_code, 400)
        self.assertEqual(list((self.akar / "video" / ".posting").glob("*.mp4")), [])

    def test_waktu_lewat_langsung_publik(self):
        self.hubungkan()
        self.kirim(waktu="2020-01-01T00:00:00Z")
        self.tunggu("terkirim")
        self.assertEqual(self.google.jadi[0]["meta"]["status"], {"privacyStatus": "public", "selfDeclaredMadeForKids": False})

    def test_jawaban_hilang_tidak_membuat_video_ganda(self):
        self.google.gangguan = ["putus"] * 3
        self.hubungkan()
        with mock.patch.object(threading.Event, "wait", lambda s, t=None: s.is_set() if t else time.sleep(0.01)):
            self.kirim(waktu="2020-01-01T00:00:00Z")
            self.tunggu("terkirim")
        self.assertEqual((len(self.google.jadi), len(self.google.sesi)), (1, 1))
        self.assertEqual(self.google.jadi[0]["data"], self.isi)

    def test_dilanjutkan_setelah_cliper_ditutup(self):
        self.hubungkan()
        # Seolah Cliper mati saat 4096 byte sudah sampai.
        self.google.sesi["1"] = {"meta": {}, "data": self.isi[:4096], "id": None}
        p = self.akar / "video" / ".posting"
        p.mkdir(exist_ok=True)
        (p / "x.mp4").write_bytes(self.isi)
        (p / "antrean.json").write_text(json.dumps([{
            "id": "x", "klip": "a@24+23.4", "kanal": "UC1", "judul": "J", "deskripsi": "J", "persen": 40, "pesan": "",
            "waktu": "2020-01-01T00:00:00+00:00", "status": "mengirim", "video": None,
            "sesi": self.google.alamat + "/sesi/1"}]))
        self.buka()
        self.tunggu("terkirim")
        self.assertEqual([s["data"] for s in self.google.jadi], [self.isi])

    def test_gagal_lalu_diulang(self):
        self.google.gangguan = ["kuota"]
        self.hubungkan()
        self.kirim(waktu="2020-01-01T00:00:00Z")
        d = self.tunggu("gagal")
        self.assertIn("Kuota unggah", d["pesan"])
        self.assertEqual(self.google.jadi, [])
        self.web.post(f"/api/posting/{d['id']}/ulang")
        self.tunggu("terkirim")
        self.assertEqual(self.web.delete(f"/api/posting/{d['id']}").json()["antrean"], [])

    def test_izin_berakhir(self):
        self.hubungkan()
        self.google.tolak_token = True
        self.buka()
        self.kirim(waktu="2020-01-01T00:00:00Z")
        self.assertIn("Hubungkan", self.tunggu("gagal")["pesan"])
        self.assertTrue(self.web.get("/api/posting").json()["akun"][0]["putus"])

    def test_masukan_ditolak(self):
        self.assertEqual(self.kirim().status_code, 400)  # akun belum terhubung
        self.hubungkan()
        for ubah, kode in (({"klip": "a@1+2"}, 409), ({"sumber": "../a"}, 404), ({"berkas": "../../.env"}, 422),
                           ({"caption": " <> "}, 400), ({"waktu": "2027-01-01T00:00:00"}, 422), ({}, 400)):
            self.assertEqual(self.kirim(**ubah).status_code, kode, ubah)
        r = self.web.post("/api/posting", json={}, headers={"Origin": "https://jahat.id"})
        self.assertEqual((r.status_code, self.google.sesi), (403, {}))


if __name__ == "__main__":
    unittest.main()
