"""
Server lokal Cliper: menjalankan main.py dari halaman web.

Pasang dulu : pip install faster-whisper imageio-ffmpeg fastapi uvicorn
Cara pakai  : python server.py, atau klik dua kali jalankan.bat
"""
import argparse
import codecs
import json
import os
import re
import socket
import subprocess
import sys
import threading
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import ClientDisconnect

AKAR = Path(__file__).resolve().parent
JENIS_VIDEO = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"}


class Pekerjaan:
    """Satu proses main.py. Hanya satu yang boleh berjalan karena berat di CPU."""

    def __init__(self):
        self.kunci = threading.Lock()
        self.proses = None
        self.dibatalkan = False
        self.status = {"jalan": False, "video": None, "tahap": 0, "persen": 0, "unduh": 0,
                       "selesai": 0, "jumlah": 0, "akhir": None, "pesan": ""}

    def mulai(self, video, permintaan):
        with self.kunci:
            if self.status["jalan"]:
                raise HTTPException(409, "Masih ada video yang sedang diproses.")
            lingkungan = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
            self.proses = subprocess.Popen(
                [sys.executable, str(AKAR / "main.py"), str(video),
                 "--jumlah", str(permintaan.jumlah), "--bahasa", permintaan.bahasa,
                 "--mode", permintaan.mode],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                env=lingkungan,
            )
            self.dibatalkan = False
            self.status = {"jalan": True, "video": video.stem, "tahap": 1, "persen": 0, "unduh": 0,
                           "selesai": 0, "jumlah": permintaan.jumlah, "akhir": None, "pesan": ""}
        threading.Thread(target=self._pantau, args=(self.proses,), daemon=True).start()

    def _pantau(self, proses):
        # main.py menulis persentase dengan \r, jadi keluaran tidak bisa dibaca per baris.
        pengurai = codecs.getincrementaldecoder("utf-8")("replace")
        sisa, terakhir = "", ""
        while potongan := proses.stdout.read1(4096):
            *baris, sisa = re.split(r"[\r\n]+", sisa + pengurai.decode(potongan))
            # Angka kemajuan datang tanpa pemisah di belakangnya.
            if re.fullmatch(r"\s*\d+(%| MB)", sisa):
                baris.append(sisa)
            for b in filter(None, map(str.strip, baris)):
                if not re.fullmatch(r"\d+(%| MB)", b):
                    terakhir = b
                self._catat(b)
        kode = proses.wait()
        with self.kunci:
            akhir = "batal" if self.dibatalkan else "gagal" if kode else "selesai"
            pesan = (sisa.strip() or terakhir) if akhir == "gagal" else ""
            self.status = {**self.status, "jalan": False, "akhir": akhir, "pesan": pesan[-600:]}

    def _catat(self, baris):
        ubah = {}
        if m := re.fullmatch(r"(\d+)%", baris):
            ubah["persen"] = int(m[1])
        elif m := re.fullmatch(r"(\d+) MB", baris):
            ubah["unduh"] = int(m[1])
        elif m := re.match(r"([0-3])/3 ", baris):
            ubah["tahap"] = int(m[1])
        elif re.match(r"klip_\d+\.mp4 ", baris):
            ubah["selesai"] = self.status["selesai"] + 1
        if ubah:
            with self.kunci:
                self.status = {**self.status, **ubah}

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
    video: str
    jumlah: int = Field(3, ge=1, le=20)
    bahasa: str = Field("id", pattern="^[a-z]{2}$")
    mode: Literal["blur", "crop"] = "blur"


def buat_aplikasi(folder, port):
    kerja = Pekerjaan()

    @asynccontextmanager
    async def hidup(_):
        yield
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
        return kerja.status

    @app.post("/api/proses")
    def mulai_proses(permintaan: Permintaan):
        video = next((f for f in daftar_video() if f.name == permintaan.video), None)
        if not video:
            raise HTTPException(404, "Video tidak ditemukan di folder video.")
        kerja.mulai(video, permintaan)
        return kerja.status

    @app.post("/api/proses/batal")
    def batalkan():
        kerja.batal()
        return kerja.status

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
    def putar(nama: str, berkas: str):
        if not re.fullmatch(r"klip_\d+\.mp4", berkas):
            raise HTTPException(404)
        f = cari_hasil(nama) / berkas
        if not f.is_file():
            raise HTTPException(404)
        return FileResponse(f, media_type="video/mp4")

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
