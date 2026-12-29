"""
Antrean unggahan. Tersimpan di file supaya tetap ada setelah Cliper ditutup.

Status: antre, mengirim, terkirim, gagal. Setelah terkirim, YouTube sendiri yang
menayangkan video pada waktunya, jadi laptop boleh mati.
"""
import json
import shutil
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

from proses import tulis_json

from .youtube import Gagal, Sementara, SesiHabis

COBA_MAKS = 6


class Antrean:
    def __init__(self, folder, youtube):
        self.folder, self.youtube = folder, youtube
        self.berkas = folder / "antrean.json"
        self.kunci = threading.RLock()
        self.bangun = threading.Event()
        self.berhenti = threading.Event()
        try:
            self.isi = json.loads(self.berkas.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.isi = []
        # Cliper tertutup di tengah unggahan: lanjutkan. Sesi lama mencegah video terkirim dua kali.
        for d in self.isi:
            if d["status"] == "mengirim":
                d["status"] = "antre"

    def jalankan(self):
        self.bangun.set()
        threading.Thread(target=self._kerja, daemon=True).start()

    def tutup(self):
        self.berhenti.set()
        self.bangun.set()

    def lihat(self):
        with self.kunci:
            return [{k: v for k, v in d.items() if k != "sesi"} for d in self.isi]

    def tambah(self, klip_id, berkas, kanal, judul, deskripsi, waktu):
        with self.kunci:
            if any(d["klip"] == klip_id and d["kanal"] == kanal for d in self.isi):
                raise Gagal("Klip ini sudah pernah dijadwalkan ke akun itu.")
            nomor = uuid.uuid4().hex
            self.folder.mkdir(exist_ok=True)
            # Disalin karena memproses ulang video akan mengganti file klip aslinya.
            shutil.copyfile(berkas, self.folder / f"{nomor}.mp4")
            baru = {"id": nomor, "klip": klip_id, "kanal": kanal, "judul": judul, "deskripsi": deskripsi,
                    "waktu": waktu, "status": "antre", "persen": 0, "pesan": "", "video": None, "sesi": None}
            self.isi.append(baru)
            self._simpan()
        self.bangun.set()
        return nomor

    def ulang(self, nomor):
        with self.kunci:
            d = self._cari(nomor)
            if d["status"] != "gagal":
                raise Gagal("Kiriman ini tidak perlu diulang.")
            self._ubah(d, status="antre", pesan="")
        self.bangun.set()

    def hapus(self, nomor):
        with self.kunci:
            d = self._cari(nomor)
            if d["status"] == "mengirim":
                raise Gagal("Video sedang diunggah. Tunggu sampai selesai.")
            # Yang sudah terkirim hanya hilang dari catatan ini, videonya tetap ada di YouTube.
            self.isi.remove(d)
            self._simpan()
        (self.folder / f"{nomor}.mp4").unlink(missing_ok=True)

    def _cari(self, nomor):
        for d in self.isi:
            if d["id"] == nomor:
                return d
        raise Gagal("Kiriman tidak ditemukan.")

    def _simpan(self):
        tulis_json(self.berkas, self.isi)

    def _ubah(self, d, **nilai):
        with self.kunci:
            d.update(nilai)
            self._simpan()

    def _kerja(self):
        while not self.berhenti.is_set():
            with self.kunci:
                d = next((x for x in self.isi if x["status"] == "antre"), None)
                if d:
                    self._ubah(d, status="mengirim", pesan="")
                else:
                    self.bangun.clear()
            if not d:
                self.bangun.wait()
                continue
            try:
                self._kirim(d)
            except Gagal as salah:
                self._ubah(d, status="gagal", pesan=str(salah))
            except Exception as salah:
                print(f"Unggahan gagal: {type(salah).__name__}: {salah}", flush=True)
                self._ubah(d, status="gagal", pesan="Ada kesalahan di program. Coba lagi.")

    def _kirim(self, d):
        berkas = self.folder / f"{d['id']}.mp4"
        if not berkas.is_file():
            raise Gagal("File klipnya hilang. Hapus kiriman ini, lalu jadwalkan lagi.")
        gagal = 0
        while True:
            try:
                if not d["sesi"]:
                    # YouTube menolak jadwal yang terlalu mepet, jadi langsung ditayangkan.
                    nanti = datetime.fromisoformat(d["waktu"]) > datetime.now(timezone.utc) + timedelta(minutes=10)
                    sesi = self.youtube.buka_sesi(d["kanal"], berkas.stat().st_size, d["judul"], d["deskripsi"],
                                                  d["waktu"] if nanti else None)
                    self._ubah(d, sesi=sesi)
                video = self.youtube.kirim(d["kanal"], d["sesi"], berkas, lambda p: self._ubah(d, persen=p))
                self._ubah(d, status="terkirim", persen=100, video=video, sesi=None, pesan="")
                berkas.unlink(missing_ok=True)
                return
            except SesiHabis:
                self._ubah(d, sesi=None, persen=0)
                pesan = "Sesi unggahan habis."
            except Sementara as salah:
                pesan = str(salah)
            gagal += 1
            if gagal >= COBA_MAKS:
                raise Gagal(f"{pesan} Periksa internet, lalu coba lagi.")
            if self.berhenti.wait(min(2 ** gagal, 60)):
                self._ubah(d, status="antre")
                return
