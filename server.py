"""
Server lokal Cliper: menjalankan main.py dari halaman web.

Pasang dulu : pip install -r requirements.txt
Cara pakai  : python server.py, atau klik dua kali jalankan.bat
"""
import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import urlencode

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import ClientDisconnect

from posting.antrean import Antrean
from posting.youtube import Gagal, Sementara, YouTube
from proses import momen, pemakaian, tautan

AKAR = Path(__file__).resolve().parent
JENIS_VIDEO = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"}


class Pekerjaan:
    """Menjalankan main.py sebagai program terpisah. Hanya satu dalam satu waktu karena berat.
    Untuk memindahkan proses ke komputer lain, cukup kelas ini yang diganti."""

    def __init__(self, folder):
        self.folder = folder / ".kerja"
        self.kunci = threading.Lock()
        self.proses = None
        self.dibatalkan = False
        self.status = {"jalan": False, "jenis": "klip", "nama": "", "akhir": None}

    def mulai(self, nama, isi):
        with self.kunci:
            if self.status["jalan"]:
                raise HTTPException(409, "Masih ada video yang sedang diproses.")
            # Sisa pekerjaan sebelumnya, termasuk unduhan yang dibatalkan.
            shutil.rmtree(self.folder, ignore_errors=True)
            self.folder.mkdir(exist_ok=True)
            pekerjaan = self.folder / "pekerjaan.json"
            pekerjaan.write_text(json.dumps(isi, ensure_ascii=False), encoding="utf-8")
            lingkungan = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
            with (self.folder / "keluaran.txt").open("wb") as keluaran:
                self.proses = subprocess.Popen(
                    [sys.executable, str(AKAR / "main.py"), "--pekerjaan", str(pekerjaan)],
                    stdin=subprocess.DEVNULL, stdout=keluaran, stderr=subprocess.STDOUT, env=lingkungan)
            self.dibatalkan = False
            self.status = {"jalan": True, "jenis": isi.get("jenis", "klip"), "nama": nama, "akhir": None}
        threading.Thread(target=self._pantau, args=(self.proses,), daemon=True).start()

    def _pantau(self, proses):
        kode = proses.wait()
        with self.kunci:
            akhir = "batal" if self.dibatalkan else "gagal" if kode else "selesai"
            self.status = {**self.status, "jalan": False, "akhir": akhir}

    def lihat(self):
        with self.kunci:
            status = self.status
        kemajuan = {"tahap": "mulai", "persen": 0, "selesai": 0, "jumlah": 0,
                    "pesan": "", "catatan": [], "galat": "", "hasil": ""}
        for _ in range(3):
            try:
                kemajuan.update(json.loads((self.folder / "kemajuan.json").read_text(encoding="utf-8")))
                break
            except FileNotFoundError:
                break
            except (PermissionError, ValueError):
                time.sleep(0.05)  # sedang diganti oleh main.py
        if status["akhir"] == "gagal" and not kemajuan["galat"]:
            kemajuan["galat"] = "Program berhenti mendadak. Rinciannya di video/.kerja/keluaran.txt."
        # Nama video dari tautan baru diketahui setelah diunduh.
        return {**kemajuan, **status, "nama": status["nama"] or kemajuan.get("nama", "")}

    def batal(self):
        with self.kunci:
            if not self.status["jalan"]:
                return
            self.dibatalkan = True
        # terminate() di Windows membiarkan FFmpeg, anak dari main.py, tetap berjalan.
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proses.pid)], capture_output=True)
        else:
            self.proses.terminate()


class Permintaan(BaseModel):
    """Isi salah satu: nama file di folder video, atau tautan YouTube."""
    video: str = Field("", max_length=300)
    tautan: str = Field("", max_length=500)
    jumlah: int = Field(3, ge=1, le=20)
    bahasa: str = Field("id", pattern="^[a-z]{2}$")
    mode: Literal["wajah", "blur", "crop"] = "wajah"


class Judul(BaseModel):
    """Judul baru untuk klip yang sudah jadi: diisi sendiri (isian) atau ditulis Gemini (buat)."""
    sumber: str = Field(max_length=200)
    isian: dict[str, str] = Field({}, max_length=20)
    buat: list[str] = Field([], max_length=20)
    setuju: bool = False  # pengguna sudah menyetujui perubahan klip yang terjadwal


class Kiriman(BaseModel):
    klip: str = Field(max_length=300)
    sumber: str = Field(max_length=200)
    berkas: str = Field(pattern=r"^klip_\d+\.mp4$")
    kanal: str = Field(max_length=100)
    caption: str = Field(max_length=4900)
    waktu: datetime


class Batas(BaseModel):
    model: Literal[momen.MODEL]
    batas: int = Field(ge=1, le=1_000_000)


def buat_aplikasi(folder, port):
    kerja = Pekerjaan(folder)
    youtube = YouTube(AKAR / ".env", AKAR / ".akun")
    antrean = Antrean(folder / ".posting", youtube)

    @asynccontextmanager
    async def hidup(_):
        antrean.jalankan()
        yield
        antrean.tutup()
        kerja.batal()

    app = FastAPI(lifespan=hidup, docs_url=None, redoc_url=None, openapi_url=None)
    alamat = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    @app.middleware("http")
    async def jaga(request: Request, lanjut):
        # Situs lain yang terbuka di browser tidak boleh memerintah server ini.
        asal = request.headers.get("origin")
        if request.method not in ("GET", "HEAD") and asal and asal not in alamat:
            return JSONResponse({"detail": "Asal permintaan ditolak."}, 403)
        jawaban = await lanjut(request)
        jawaban.headers["Cache-Control"] = "no-cache"
        return jawaban

    @app.exception_handler(Gagal)
    @app.exception_handler(Sementara)
    async def tolak(_, salah):
        return JSONResponse({"detail": str(salah)}, 400)

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    def daftar_video():
        return sorted((f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in JENIS_VIDEO),
                      key=lambda f: f.name.lower())

    def daftar_hasil():
        semua = [f.parent for f in folder.glob("hasil_*/daftar_klip.json")]
        return sorted(semua, key=lambda f: (f / "daftar_klip.json").stat().st_mtime)

    def cari_hasil(nama):
        for f in daftar_hasil():
            if f.name == f"hasil_{nama}":
                return f
        raise HTTPException(404, "Hasil video ini tidak ditemukan.")

    @app.get("/api/video")
    def lihat_video():
        return [{"nama": f.name, "ukuran": f.stat().st_size} for f in daftar_video()]

    @app.put("/api/video/{nama}")
    async def unggah(nama: str, request: Request):
        if (Path(nama).name != nama or re.search(r'[<>:"/\\|?*\x00-\x1f]', nama)
                or nama.startswith(".") or len(nama) > 150):
            raise HTTPException(400, "Nama file tidak bisa dipakai. Ganti namanya dulu.")
        if Path(nama).suffix.lower() not in JENIS_VIDEO:
            raise HTTPException(400, "Jenis file tidak didukung. Pakai MP4, MKV, MOV, WEBM, AVI, atau M4V.")
        # Folder hasil dinamai tanpa ekstensi, jadi a.mp4 dan a.mkv akan saling menimpa.
        if any(f.stem.lower() == Path(nama).stem.lower() for f in daftar_video()):
            raise HTTPException(409, "Sudah ada video bernama sama. Ganti nama filenya dulu.")
        sementara = folder / f"{nama}.part"
        try:
            with sementara.open("xb") as tujuan:
                async for potongan in request.stream():
                    tujuan.write(potongan)
        except FileExistsError:
            raise HTTPException(409, "Video ini sedang diunggah.")
        except (ClientDisconnect, OSError):
            sementara.unlink(missing_ok=True)
            raise HTTPException(500, "Unggahan terputus. Coba lagi.")
        sementara.rename(folder / nama)
        return {"nama": nama}

    @app.get("/api/proses")
    def lihat_proses():
        return kerja.lihat()

    @app.post("/api/proses")
    def mulai_proses(permintaan: Permintaan):
        if bool(permintaan.video) == bool(permintaan.tautan.strip()):
            raise HTTPException(400, "Pilih file video atau isi tautan YouTube, salah satu saja.")
        isi = permintaan.model_dump()
        if not permintaan.video:
            if not tautan.nomor(permintaan.tautan):
                raise HTTPException(400, tautan.SALAH)
            kerja.mulai("", isi)
            return kerja.lihat()
        video = next((f for f in daftar_video() if f.name == permintaan.video), None)
        if not video:
            raise HTTPException(404, "Video tidak ditemukan di folder video.")
        kerja.mulai(video.stem, {**isi, "video": f"../{video.name}"})
        return kerja.lihat()

    @app.post("/api/proses/batal")
    def batalkan():
        kerja.batal()
        return kerja.lihat()

    @app.post("/api/judul")
    def ubah_judul(j: Judul):
        f = cari_hasil(j.sumber)
        isian = {berkas: " ".join(teks.split()) for berkas, teks in j.isian.items()}
        for teks in isian.values():
            if not teks:
                raise HTTPException(400, "Judulnya masih kosong.")
            if len(teks) > momen.HURUF_JUDUL:
                raise HTTPException(400, f"Judul paling panjang {momen.HURUF_JUDUL} huruf. Sekarang {len(teks)} huruf.")
        klip = {d["file"]: f"{j.sumber}@{d['mulai']:.10g}+{d['durasi']:.10g}"
                for d in json.loads((f / "daftar_klip.json").read_text(encoding="utf-8"))}
        diminta = {*isian, *j.buat}
        if not diminta or not diminta <= klip.keys():
            raise HTTPException(404, "Klipnya tidak ditemukan. Muat ulang halaman, lalu coba lagi.")
        terjadwal = {d["klip"] for d in antrean.lihat()}
        if not j.setuju and any(klip[b] in terjadwal for b in diminta):
            raise HTTPException(409, "Klip ini sudah dijadwalkan, jadi tidak diubah tanpa persetujuanmu.")
        kerja.mulai(j.sumber, {"jenis": "judul", "folder": f.name, "isian": isian, "buat": j.buat})
        return kerja.lihat()

    @app.get("/api/hasil")
    def lihat_hasil():
        return [f.name.removeprefix("hasil_") for f in daftar_hasil()]

    @app.get("/api/hasil/{nama}")
    def isi_hasil(nama: str):
        f = cari_hasil(nama)
        kata = f / "transkrip.json"
        return {
            "daftar": json.loads((f / "daftar_klip.json").read_text(encoding="utf-8")),
            "kata": json.loads(kata.read_text(encoding="utf-8")) if kata.exists() else [],
            "versi": (f / "daftar_klip.json").stat().st_mtime_ns // 1_000_000,
        }

    @app.get("/hasil/{nama}/{berkas}")
    def putar(nama: str, berkas: str, unduh: bool = False):
        if not re.fullmatch(r"klip_\d+\.mp4", berkas):
            raise HTTPException(404)
        f = cari_hasil(nama) / berkas
        if not f.is_file():
            raise HTTPException(404)
        return FileResponse(f, media_type="video/mp4", filename=f"{nama}_{berkas}" if unduh else None)

    @app.get("/api/kuota")
    def lihat_kuota():
        return pemakaian.ringkas(momen.MODEL)

    @app.post("/api/kuota/batas")
    def atur_batas(b: Batas):
        pemakaian.atur_batas(b.model, b.batas)
        return lihat_kuota()

    # Posting

    @app.get("/api/posting")
    def lihat_posting():
        return {"siap": youtube.siap(), "akun": youtube.akun(), "antrean": antrean.lihat()}

    @app.post("/api/youtube/hubungkan")
    def hubungkan():
        return {"alamat": youtube.mulai_hubungkan(f"http://127.0.0.1:{port}/api/youtube/kembali")}

    @app.get("/api/youtube/kembali")
    def kembali(state: str = "", code: str = "", error: str = ""):
        try:
            if error or not code:
                raise Gagal("Akun YouTube tidak jadi dihubungkan.")
            hasil = f"Akun {youtube.selesai_hubungkan(state, code)} terhubung"
        except (Gagal, Sementara) as salah:
            hasil = str(salah)
        return RedirectResponse(f"/?{urlencode({'kabar': hasil})}#jadwal", 303)

    @app.delete("/api/youtube/{kanal}")
    def putuskan(kanal: str):
        if any(d["kanal"] == kanal and d["status"] in ("antre", "mengirim") for d in antrean.lihat()):
            raise Gagal("Masih ada klip yang sedang dikirim ke akun ini.")
        youtube.putuskan(kanal)
        return lihat_posting()

    @app.post("/api/posting")
    def kirim(k: Kiriman):
        f = cari_hasil(k.sumber)
        daftar = json.loads((f / "daftar_klip.json").read_text(encoding="utf-8"))
        # Video bisa diproses ulang di jendela lain. Yang terkirim harus klip yang benar-benar disetujui.
        if not any(d["file"] == k.berkas and f"{k.sumber}@{d['mulai']:.10g}+{d['durasi']:.10g}" == k.klip for d in daftar):
            raise HTTPException(409, "Klip ini sudah diganti. Muat ulang halaman, lalu tinjau lagi.")
        if k.kanal not in {a["id"] for a in youtube.akun()}:
            raise Gagal("Akun YouTube ini sudah tidak terhubung.")
        if k.waktu.tzinfo is None:
            raise HTTPException(422, "Waktu tayang harus menyertakan zona waktu.")
        waktu = k.waktu.astimezone(timezone.utc)
        if waktu > datetime.now(timezone.utc) + timedelta(days=365):
            raise Gagal("Waktu tayang paling jauh satu tahun lagi.")
        caption = k.caption.replace("<", "").replace(">", "").strip()
        judul = " ".join(caption.split())
        if not judul:
            raise Gagal("Caption masih kosong. Caption dipakai sebagai judul di YouTube.")
        if len(judul) > 100:
            judul = judul[:97].rsplit(" ", 1)[0] + "..."
        antrean.tambah(k.klip, f / k.berkas, k.kanal, judul, caption, waktu.strftime("%Y-%m-%dT%H:%M:%S+00:00"))
        return lihat_posting()

    @app.post("/api/posting/{nomor}/ulang")
    def ulang(nomor: str):
        antrean.ulang(nomor)
        return lihat_posting()

    @app.delete("/api/posting/{nomor}")
    def hapus_kiriman(nomor: str):
        antrean.hapus(nomor)
        return lihat_posting()

    app.mount("/", StaticFiles(directory=AKAR / "web", html=True))
    return app


def main():
    p = argparse.ArgumentParser(description="Jalankan Cliper di browser")
    p.add_argument("--folder", type=Path, default=AKAR / "video", help="folder video")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--tanpa-browser", action="store_true")
    a = p.parse_args()

    url = f"http://127.0.0.1:{a.port}"
    with socket.socket() as s:
        s.settimeout(1)
        if s.connect_ex(("127.0.0.1", a.port)) == 0:
            print(f"Port {a.port} sudah dipakai, mungkin Cliper sudah berjalan. Membuka {url}")
            if not a.tanpa_browser:
                webbrowser.open(url)
            return

    folder = a.folder.resolve()
    folder.mkdir(exist_ok=True)
    if not a.tanpa_browser:
        threading.Timer(1.5, webbrowser.open, [url]).start()
    print(f"Cliper berjalan di {url}\nBiarkan jendela ini terbuka. Tekan Ctrl+C untuk berhenti.")
    uvicorn.run(buat_aplikasi(folder, a.port), host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
