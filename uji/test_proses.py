"""Uji tanpa internet: Groq dan Gemini digantikan server tiruan di laptop ini.
Jalankan: python -m unittest discover uji"""
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from proses import Gagal, Kemajuan, audio, ffmpeg, judul, momen, pemakaian, render, tautan, transkrip, wajah


def setUpModule():
    # Uji tidak boleh mengotori catatan pemakaian yang asli.
    d = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(d.cleanup)
    p = mock.patch.object(pemakaian, "FOLDER", Path(d.name))
    p.start()
    unittest.addModuleCleanup(p.stop)


class Tiruan:
    """Server HTTP yang menjawab sesuai antrean dan mencatat permintaannya."""

    def __init__(self, *jawaban):
        self.jawaban, self.masuk = list(jawaban), []
        luar = self

        class Penjawab(BaseHTTPRequestHandler):
            def do_POST(self):
                luar.masuk.append((dict(self.headers), self.rfile.read(int(self.headers["Content-Length"]))))
                kode, isi, kepala = (luar.jawaban.pop(0) if len(luar.jawaban) > 1 else luar.jawaban[0])
                data = isi if isinstance(isi, bytes) else json.dumps(isi).encode()
                self.send_response(kode)
                for k, v in kepala.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Penjawab)
        self.alamat = f"http://127.0.0.1:{self.server.server_port}/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.server.shutdown()
        self.server.server_close()


def kata_dari(teks, awal=0.0, lama=0.5):
    return [{"teks": t, "awal": awal + i * lama, "akhir": awal + (i + 1) * lama} for i, t in enumerate(teks.split())]


JAWABAN = {"text": "Halo, semua. Apa kabar?", "words": [
    {"word": w, "start": i * 0.5, "end": i * 0.5 + 0.4} for i, w in enumerate(["Halo", "semua", "Apa", "kabar"])]}


class UjiAudio(unittest.TestCase):
    def test_video_pendek_satu_bagian(self):
        self.assertEqual(audio.bagi(100, []), [(0, 100, 0, 100)])

    def test_dipotong_di_hening_terpanjang(self):
        b = audio.bagi(900, [(500, 500.4), (550, 552), (700, 705)])
        self.assertEqual(b, [(0, 551, 0, 551), (551, 900, 551, 900)])

    def test_tanpa_hening_bertumpang(self):
        self.assertEqual(audio.bagi(900, []), [(0, 600, 0, 602.5), (600, 900, 597.5, 900)])

    def test_bagian_menutup_seluruh_video(self):
        b = audio.bagi(7300, [(x, x + 1) for x in range(0, 7300, 37)])
        self.assertEqual((b[0][0], b[-1][1]), (0, 7300))
        self.assertTrue(all(x[1] == y[0] for x, y in zip(b, b[1:])))
        self.assertTrue(all(x[1] - x[0] <= 600 for x in b))

    def test_video_tanpa_suara(self):
        with tempfile.TemporaryDirectory() as d:
            v = Path(d) / "bisu.mp4"
            ffmpeg("-f", "lavfi", "-i", "testsrc=s=64x64:d=1", v)
            with self.assertRaisesRegex(Gagal, "tidak punya suara"):
                audio.ambil(v, Path(d) / "a.flac")


class UjiTranskrip(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.folder = Path(self.dir.name)
        self.berkas = self.folder / "a.ogg"
        self.berkas.write_bytes(b"suara")

    def kirim(self, *jawaban):
        with Tiruan(*jawaban) as t, mock.patch.object(transkrip, "ALAMAT", t.alamat), \
                mock.patch.object(transkrip.time, "sleep"):
            try:
                return transkrip.kirim(self.berkas, "id", "kunci-uji", Kemajuan()), t
            except Gagal as salah:
                return salah, t

    def test_isi_permintaan(self):
        hasil, t = self.kirim((200, JAWABAN, {}))
        self.assertEqual(hasil, JAWABAN)
        kepala, isi = t.masuk[0]
        self.assertEqual(kepala["Authorization"], "Bearer kunci-uji")
        for potongan in (b"whisper-large-v3-turbo", b"verbose_json", b'name="timestamp_granularities[]"', b"word"):
            self.assertIn(potongan, isi)

    def test_kuota_per_jam_ditunggu(self):
        hasil, t = self.kirim((429, {}, {"retry-after": "0.01"}), (200, JAWABAN, {}))
        self.assertEqual((hasil, len(t.masuk)), (JAWABAN, 2))

    def test_kuota_harian_menyerah(self):
        hasil, _ = self.kirim((429, {}, {"retry-after": "40000"}))
        self.assertIn("Kuota Groq habis", str(hasil))

    def test_kunci_salah(self):
        hasil, t = self.kirim((401, {}, {}))
        self.assertIn("GROQ_API_KEY", str(hasil))
        self.assertEqual(len(t.masuk), 1)

    def test_server_rusak_dicoba_ulang(self):
        hasil, t = self.kirim((500, {}, {}), (200, b"bukan json", {}), (200, JAWABAN, {}))
        self.assertEqual((hasil, len(t.masuk)), (JAWABAN, 3))

    def test_tanda_baca_dikembalikan(self):
        self.assertEqual([k["teks"] for k in transkrip.rapikan(JAWABAN)], ["Halo,", "semua.", "Apa", "kabar?"])

    def test_kata_di_garis_potong_tidak_ganda(self):
        semua = []
        transkrip.gabung(semua, kata_dari("satu dua tiga empat"), 0, 0, 1.4)
        transkrip.gabung(semua, kata_dari("dua tiga empat", 0.1), 0.5, 1.4, 99)
        self.assertEqual([k["teks"] for k in semua], ["satu", "dua", "tiga", "empat"])

    def test_waktu_tidak_pernah_mundur(self):
        semua = []
        transkrip.gabung(semua, [{"teks": "bikin", "awal": 44.28, "akhir": 44.64},
                                 {"teks": "Ketika", "awal": 44.16, "akhir": 45.02}], 0, 0, 99)
        self.assertEqual(semua[1], {"teks": "Ketika", "awal": 44.64, "akhir": 45.02})

    def test_lanjut_dari_bagian_yang_sudah_jadi(self):
        video = self.folder / "v.mp4"
        ffmpeg("-f", "lavfi", "-i", "testsrc=s=64x64:d=16", "-f", "lavfi", "-i", "sine=d=16", "-shortest", video)
        lingkungan = mock.patch.dict(os.environ, {"GROQ_API_KEY": "kunci-uji"})
        with lingkungan, mock.patch.object(transkrip.time, "sleep"), \
                mock.patch.object(audio.bagi, "__defaults__", (8,)):
            with Tiruan((200, JAWABAN, {}), (400, {"error": {"message": "x"}}, {})) as t, \
                    mock.patch.object(transkrip, "ALAMAT", t.alamat), self.assertRaises(Gagal):
                transkrip.transkrip(video, self.folder, "id", "small", Kemajuan())
            susulan = {**JAWABAN, "words": [{**w, "start": w["start"] + 5, "end": w["end"] + 5}
                                            for w in JAWABAN["words"]]}
            with Tiruan((200, susulan, {})) as t, mock.patch.object(transkrip, "ALAMAT", t.alamat):
                kata = transkrip.transkrip(video, self.folder, "id", "small", Kemajuan())
                self.assertEqual(len(t.masuk), 1)
                transkrip.transkrip(video, self.folder, "id", "small", Kemajuan())
                self.assertEqual(len(t.masuk), 1)
        self.assertEqual([k["awal"] for k in kata], [0, 0.5, 1, 1.5, 10.5, 11, 11.5, 12])
        self.assertFalse((self.folder / "transkrip_bagian.json").exists())


def jawab(klip):
    return 200, {"candidates": [{"content": {"parts": [{"text": json.dumps({"klip": klip})}]}}]}, {}


class UjiJudul(unittest.TestCase):
    TEKS = ["orang miskin susah keluar karena miskin itu mahal", "cari diskon 27 ribu selama tiga jam", "umur 19 cari uang"]

    def buat(self, *jawaban, usulan=("", "", ""), hindari=()):
        k = Kemajuan()
        with Tiruan(*jawaban) as t, mock.patch.object(momen, "ALAMAT", t.alamat + "{model}"), \
                mock.patch.object(momen.time, "sleep"), mock.patch.dict(os.environ, {"GEMINI_MODEL": ""}), \
                mock.patch.object(momen.time, "monotonic", side_effect=range(0, 100000, 25)):
            return momen.buat_judul(self.TEKS, usulan, "k", k, hindari), t, k

    @staticmethod
    def isi(*judul):
        return jawab([{"nomor": n, "judul": j} for n, j in enumerate(judul)])

    def test_semua_dalam_satu_permintaan(self):
        baik = ["Kenapa Orang Miskin Susah Keluar dari Kemiskinan", "Berburu Diskon 27 Ribu Itu Rugi", "Umur 19 Fokus Cari Uang Dulu"]
        jadi, t, _ = self.buat(self.isi(*baik))
        self.assertEqual((jadi, len(t.masuk)), (baik, 1))
        kiriman = json.loads(t.masuk[0][1])["contents"][0]["parts"][0]["text"]
        self.assertTrue(all(x in kiriman for x in self.TEKS))

    def test_diperpendek_satu_kali_saja(self):
        panjang = "Ini Judul yang Kepanjangan Sekali Sampai Lebih Lima Puluh Huruf"
        jadi, t, _ = self.buat(self.isi("Miskin Itu Mahal Banget Ternyata", panjang, panjang),
                               jawab([{"nomor": 1, "judul": "Berburu Diskon Itu Buang Waktu"}, {"nomor": 2, "judul": panjang}]),
                               self.isi("x", "x", "x"))
        self.assertEqual(jadi, ["Miskin Itu Mahal Banget Ternyata", "Berburu Diskon Itu Buang Waktu", ""])
        self.assertEqual(len(t.masuk), 2)
        self.assertIn(panjang, json.loads(t.masuk[1][1])["contents"][0]["parts"][0]["text"])

    def test_aturan(self):
        for j, sah in (("Kenapa Miskin Itu Mahal Banget", True), ("Orang miskin itu ya...", False), ("Miskin Itu Mahal", False),
                       ("Rugi 99 Juta Gara-gara Miskin", False), ("satu dua tiga empat lima enam tujuh delapan sembilan", False),
                       ("Miskin Itu Mahal Banget Lho", False)):
            self.assertEqual(momen.layak(j, self.TEKS[0], ["miskin itu mahal banget, lho!"]), sah, j)

    def test_model_kedua_dipakai(self):
        jadi, t, _ = self.buat((429, {"error": {"quotaId": "PerDay"}}, {}), self.isi("Miskin Itu Mahal Banget Ternyata"))
        self.assertEqual(jadi[0], "Miskin Itu Mahal Banget Ternyata")

    def test_semua_gagal_tetap_kosong(self):
        jadi, _, k = self.buat((503, {}, {}))
        self.assertEqual(jadi, ["", "", ""])
        self.assertIn("penuh", k.isi["catatan"][0])


class UjiGantiJudul(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name) / "hasil_v"
        self.folder.mkdir()
        self.video = Path(d.name) / "v.mp4"
        ffmpeg("-f", "lavfi", "-i", "color=gray:s=320x180:r=30:d=8", "-f", "lavfi", "-i", "sine=d=8", self.video)
        kata = kata_dari("satu dua tiga empat lima enam", 1)
        klip = {"judul": "Judul Lama Sekali Ini", "hook": "Judul Lama Sekali Ini", "skor": 1, "alasan": "", "kata": kata}
        self.d = render.potong(self.video, klip, 1, self.folder, "crop")
        (self.folder / "daftar_klip.json").write_text(json.dumps([self.d]))
        (self.folder / "transkrip.json").write_text(json.dumps(kata))
        (self.folder / "transkrip_info.json").write_text(json.dumps({"ukuran": self.video.stat().st_size}))

    def kuning(self, berkas):
        """Banyaknya titik kuning di area judul pada detik pertama."""
        ffmpeg("-ss", 1, "-i", self.folder / berkas, "-frames:v", 1, "-vf", "crop=1080:400:0:100,scale=108:40,format=rgb24",
               "-f", "rawvideo", self.folder / "x.raw")
        b = (self.folder / "x.raw").read_bytes()
        return sum(b[i] > 200 and b[i + 1] > 180 and b[i + 2] < 120 for i in range(0, len(b), 3))

    def isi(self):
        return json.loads((self.folder / "daftar_klip.json").read_text(encoding="utf-8"))[0]

    def test_tanpa_video_asli(self):
        self.assertGreater(self.kuning("klip_1.mp4"), 100)
        self.assertEqual(self.kuning("dasar_1.mp4"), 0)
        self.video.unlink()
        lama = self.kuning("klip_1.mp4")
        judul.perbarui(self.folder, {"klip_1.mp4": "Pendek Aja Nih Bos"}, [], Kemajuan())
        self.assertTrue(0 < self.kuning("klip_1.mp4") < lama)
        self.assertEqual((self.isi()["hook"], self.isi()["mulai"], self.isi()["teks"]),
                         ("Pendek Aja Nih Bos", self.d["mulai"], self.d["teks"]))
        self.assertFalse((self.folder / "baru").exists())

    def test_klip_lama_dari_video_asli(self):
        (self.folder / "dasar_1.mp4").unlink()
        judul.perbarui(self.folder, {"klip_1.mp4": "Judul Baru Buat Klip"}, [], Kemajuan())
        self.assertTrue((self.folder / "dasar_1.mp4").exists())
        self.assertEqual(self.isi()["hook"], "Judul Baru Buat Klip")

    def test_kuota_tidak_terpakai_bila_tidak_bisa(self):
        (self.folder / "dasar_1.mp4").unlink()
        self.video.unlink()
        with mock.patch.object(momen, "tanya", side_effect=AssertionError("tidak boleh memanggil Gemini")), \
                self.assertRaisesRegex(Gagal, "video aslinya"):
            judul.perbarui(self.folder, {}, ["klip_1.mp4"], Kemajuan())

    def test_gemini_gagal_judul_lama_tetap(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k"}), \
                mock.patch.object(momen, "tanya", side_effect=momen.GeminiGagal("Kuota Gemini habis.")), \
                self.assertRaisesRegex(Gagal, "Kuota Gemini habis"):
            judul.perbarui(self.folder, {}, ["klip_1.mp4"], Kemajuan())
        self.assertEqual(self.isi()["hook"], "Judul Lama Sekali Ini")


class UjiMomen(unittest.TestCase):
    def setUp(self):
        # 20 kalimat, masing-masing 5 detik.
        self.kata = [k for n in range(20) for k in kata_dari("ini adalah kalimat uji yang nomornya paling jelas "
                                                               f"yaitu {n}.", n * 5)]

    def pilih(self, *klip, jawaban=None, jumlah=2):
        dasar = {"skor": 8, "alasan": "bagus"}
        isi = jawab([{**dasar, "awal": a, "akhir": b, "judul": f"Judul uji nomor {'abcdefg'[n]}"}
                     for n, (a, b) in enumerate(klip)])
        k = Kemajuan()
        with Tiruan(jawaban or isi) as t, mock.patch.dict(os.environ, {"GEMINI_API_KEY": "kunci-uji"}), \
                mock.patch.object(momen, "ALAMAT", t.alamat + "{model}"), mock.patch.object(momen.time, "sleep"), \
                mock.patch.object(momen, "TUNGGU_MAKS", 0.2):
            return momen.pilih(self.kata, jumlah, 20, 45, k), k.isi["catatan"], t

    def test_pilihan_gemini_dipakai(self):
        hasil, catatan, t = self.pilih((10, 15), (0, 4))
        self.assertEqual([h["kata"][0]["awal"] for h in hasil], [0, 50])
        self.assertEqual((hasil[0]["hook"], hasil[0]["judul"], catatan, len(t.masuk)),
                         ("Judul uji nomor b", "Judul uji nomor b", [], 1))
        self.assertEqual(t.masuk[0][0]["x-goog-api-key"], "kunci-uji")

    def test_durasi_dirapikan(self):
        for i, j in ((0, 0), (0, 19)):
            hasil, _, _ = self.pilih((i, j), jumlah=1)
            lama = hasil[0]["kata"][-1]["akhir"] - hasil[0]["kata"][0]["awal"]
            self.assertTrue(20 <= lama <= 45, lama)
            self.assertEqual(hasil[0]["judul"], "Judul uji nomor a")

    def test_nomor_ngawur_dan_tumpang_diganti_aturan(self):
        hasil, _, _ = self.pilih((90, 95), (5, 2), (0, 4), (3, 8))
        self.assertEqual(len(hasil), 2)
        self.assertEqual(sum(h["alasan"] == "bagus" for h in hasil), 1)
        self.assertLessEqual(hasil[0]["kata"][-1]["akhir"], hasil[1]["kata"][0]["awal"])

    def tanya(self, *jawaban):
        k = Kemajuan()
        with Tiruan(*jawaban) as t, mock.patch.object(momen, "ALAMAT", t.alamat + "{model}"), \
                mock.patch.object(momen.time, "sleep"), mock.patch.dict(os.environ, {"GEMINI_MODEL": ""}):
            try:
                return momen.tanya_gemini(momen.susun_kalimat(self.kata), 2, 20, 45, "k", k), t, k
            except momen.GeminiGagal as salah:
                return salah, t, k

    def test_ditunggu_sampai_tidak_penuh(self):
        isi = {"candidates": [{"content": {"parts": [{"text": json.dumps({"klip": []})}]}}]}
        hasil, t, k = self.tanya(*[(503, {}, {})] * 7, (200, isi, {}))
        self.assertEqual((hasil, len(t.masuk), k.isi["pesan"]), ([], 8, ""))

    def test_kuota_harian_tidak_ditunggu(self):
        hasil, t, _ = self.tanya((429, {"error": {"quotaId": "RequestsPerDayPerProject"}}, {}))
        self.assertIn("Kuota", str(hasil))
        self.assertEqual(len(t.masuk), 2)
        self.assertTrue(all(q["habis"] for q in pemakaian.ringkas(momen.MODEL) if q["layanan"] == "Gemini"))

    def test_kunci_salah_langsung_berhenti(self):
        hasil, t, _ = self.tanya((403, {}, {}))
        self.assertIn("GEMINI_API_KEY", str(hasil))
        self.assertEqual(len(t.masuk), 1)

    def test_gagal_kembali_ke_aturan(self):
        for jawaban, teks in (((429, {}, {}), "Kuota"), ((403, {}, {}), "GEMINI_API_KEY"),
                              ((404, {}, {}), "tidak tersedia"), ((200, b"x", {}), "tidak bisa dibaca"),
                              ((200, {"candidates": []}, {}), "tidak bisa dibaca")):
            hasil, catatan, _ = self.pilih(jawaban=jawaban)
            self.assertEqual(len(hasil), 2)
            self.assertIn(teks, catatan[0])
            # Judul tidak pernah diambil dari potongan ucapan.
            self.assertEqual([h["hook"] for h in hasil], ["", ""])
            self.assertIn("belum punya judul", catatan[-1])


class UjiWajah(unittest.TestCase):
    def test_diam_bila_wajah_di_tengah(self):
        jalur = wajah.gerak([(t / 3, 0.5 + 0.01 * (t % 2)) for t in range(30)], 0, 10, 0.316)
        self.assertEqual(len({x for _, x in jalur}), 1)

    def test_salah_deteksi_sekali_diabaikan(self):
        titik = [(t / 3, 0.9 if t == 10 else 0.5) for t in range(30)]
        self.assertEqual({x for _, x in wajah.gerak(titik, 0, 10, 0.316)}, {0.5})

    def test_bergeser_bila_wajah_pindah(self):
        jalur = wajah.gerak([(t / 3, 0.3 if t < 15 else 0.6) for t in range(30)], 0, 10, 0.316)
        self.assertEqual((jalur[0][1], jalur[-1][1]), (0.3, 0.6))
        self.assertEqual([t for t, _ in jalur], sorted(t for t, _ in jalur))

    def test_orang_terbesar_diikuti(self):
        titik = wajah.orang_utama([(t, [(0.2, 100), (0.8, 900)]) for t in range(5)])
        self.assertEqual({x for _, x in titik}, {0.8})

    def test_tanpa_wajah_memakai_blur(self):
        with mock.patch.object(wajah, "amati", return_value=([[]] * 9 + [[(0.5, 9)]], [])):
            self.assertIsNone(wajah.jalur_bingkai("v", 0, 4, (1920, 1080), None))

    def test_pindah_langsung_saat_ganti_adegan(self):
        semua = [[(0.2, 9)]] * 6 + [[(0.8, 9)]] * 6
        with mock.patch.object(wajah, "amati", return_value=(semua, [0.0, 2.0])):
            jalur = wajah.jalur_bingkai("v", 0, 4, (1920, 1080), None)
        self.assertEqual(jalur, [(0.0, 0.2), (2.0, 0.2), (2.0, 0.8), (4, 0.8)])


class UjiRender(unittest.TestCase):
    def test_bingkai_benar_benar_mengikuti_jalur(self):
        # Kotak putih di kiri lalu di kanan; bingkai yang benar selalu memuatnya di tengah.
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            v = d / "v.mp4"
            ffmpeg("-f", "lavfi", "-i", "color=black:s=640x360:r=30:d=4", "-vf",
                   "drawbox=x=140:y=160:w=40:h=40:color=white:t=fill:enable='lt(t,2)',"
                   "drawbox=x=460:y=160:w=40:h=40:color=white:t=fill:enable='gte(t,2)'", v)
            p = ffmpeg("-i", v, "-filter_complex",
                       render.susun_gambar("wajah", [(0, 0.25), (2, 0.25), (2, 0.75), (4, 0.75)])
                       + ";[v0]scale=27:48,format=gray[v]", "-map", "[v]", "-f", "rawvideo", d / "x.raw")
            self.assertEqual(p.returncode, 0, p.stderr)
            isi = (d / "x.raw").read_bytes()
            for n in (15, 45, 75, 110):
                frame = isi[n * 1296:(n + 1) * 1296]
                putih = [i % 27 for i, nilai in enumerate(frame) if nilai > 128]
                self.assertTrue(putih, n)
                self.assertAlmostEqual(sum(putih) / len(putih), 13, delta=1.5)


class UjiPemakaian(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = mock.patch.object(pemakaian, "FOLDER", Path(d.name) / "pakai")
        p.start()
        self.addCleanup(p.stop)

    def lihat(self, kini):
        with mock.patch.object(pemakaian.time, "time", return_value=kini):
            return {q["nama"]: q for q in pemakaian.ringkas(["model-a"])}

    def catat(self, kini, *isi):
        with mock.patch.object(pemakaian.time, "time", return_value=kini):
            pemakaian.catat(*isi)

    def test_jendela_groq(self):
        t = 1_798_500_000
        self.catat(t, "groq", 600)
        self.catat(t + 1800, "groq", 300)
        q = self.lihat(t + 3700)
        self.assertEqual((q["Audio per jam"]["terpakai"], q["Audio per hari"]["terpakai"]), (300, 900))
        self.assertEqual(q["Audio per jam"]["pulih"], t + 5400)
        self.assertEqual(self.lihat(t + 90000)["Audio per hari"]["terpakai"], 0)

    def test_gemini_pulih_tengah_malam_pasifik(self):
        malam = pemakaian.tengah_malam(1_798_500_000, 1)
        self.catat(malam - 60, "model-a")
        self.assertEqual(self.lihat(malam - 30)["model-a"]["terpakai"], 1)
        self.assertEqual(self.lihat(malam - 30)["model-a"]["pulih"], malam)
        self.assertEqual(self.lihat(malam + 1)["model-a"]["terpakai"], 0)

    def test_habis_dan_batas(self):
        t = 1_798_500_000
        self.assertEqual(pemakaian.batas_dari_galat('{"quotaValue": "20"}'), 20)
        with mock.patch.object(pemakaian.time, "time", return_value=t):
            pemakaian.catat_habis("model-a", t + 100, 20)
        self.assertEqual((self.lihat(t)["model-a"]["habis"], self.lihat(t)["model-a"]["batas"]), (t + 100, 20))
        self.assertIsNone(self.lihat(t + 101)["model-a"]["habis"])
        pemakaian.atur_batas("model-a", 500)
        self.assertEqual(self.lihat(t)["model-a"]["batas"], 500)


class UjiTautan(unittest.TestCase):
    N = "dQw4w9WgX-_"

    def test_bentuk_yang_diterima(self):
        for a in ("https://youtu.be/{}", "https://youtu.be/{}?si=AbC123", "https://www.youtube.com/watch?v={}",
                  "https://youtube.com/watch?si=x&v={}&list=PL1&t=30s", "https://m.youtube.com/watch?v={}",
                  "https://www.youtube.com/shorts/{}?si=x", "https://youtube.com/shorts/{}/", "youtu.be/{}",
                  "http://youtu.be/{}", "  https://youtu.be/{}\n"):
            self.assertEqual(tautan.nomor(a.format(self.N)), self.N, a)

    def test_tautan_salah(self):
        for a in ("", "halo", "--exec", "file:///c:/x", "https://127.0.0.1/watch?v={}", "https://youtube.com.jahat.id/watch?v={}",
                  "https://a@youtube.com/watch?v={}", "https://youtube.com:99999/watch?v={}", "https://youtu.be/pendek",
                  "https://www.youtube.com/@kanal", "https://www.youtube.com/playlist?list=PL1",
                  "https://www.youtube.com/watch", "https://youtu.be/{}x", "https://vimeo.com/{}"):
            self.assertIsNone(tautan.nomor(a.format(self.N)), a)

    def test_unduhan_lama_dipakai(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / f"Judul [{self.N}].mp4").write_bytes(b"x")
            with mock.patch("yt_dlp.YoutubeDL", side_effect=AssertionError("tidak boleh mengunduh")):
                self.assertEqual(tautan.unduh(f"https://youtu.be/{self.N}?si=x", Path(d), Path(d), Kemajuan()),
                                 f"Judul [{self.N}].mp4")

    def test_pesan_kegagalan(self):
        for teks, isi in (("ERROR: [youtube] x: Private video. Sign in if you've been granted access", "privat"),
                          ("ERROR: Unable to download API page: <urlopen error [Errno 11001] getaddrinfo failed>", "Internet"),
                          ("ERROR: [youtube] x: Video unavailable", "tidak ditemukan"),
                          ("ERROR: Sign in to confirm you're not a bot", "menolak"),
                          ("ERROR: Sign in to confirm your age", "umur"), ("ERROR: aneh", "tidak bisa diambil")):
            self.assertIn(isi, tautan.jelaskan(teks))


class UjiFolderHasil(unittest.TestCase):
    def test_klip_lama_tidak_ditimpa(self):
        import main
        with tempfile.TemporaryDirectory() as d:
            video = Path(d) / "a.mp4"
            satu = main.siapkan_folder(video, "id")
            self.assertEqual(satu.name, "hasil_a")
            self.assertEqual(main.siapkan_folder(video, "id"), satu)  # percobaan yang gagal dilanjutkan
            (satu / "transkrip.json").write_text("[1]")
            (satu / "transkrip_info.json").write_text('{"bahasa": "id"}')
            (satu / "daftar_klip.json").write_text("[]")
            dua = main.siapkan_folder(video, "id")
            self.assertEqual((dua.name, (dua / "transkrip.json").read_text()), ("hasil_a (2)", "[1]"))
            (dua / "daftar_klip.json").write_text("[]")
            self.assertEqual([f.name for f in main.siapkan_folder(video, "en").iterdir()], [])


if __name__ == "__main__":
    unittest.main()
