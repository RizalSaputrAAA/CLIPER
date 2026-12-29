"""
Program pemroses video Cliper. Tidak mengenal web sama sekali: masukannya
pekerjaan.json, kemajuannya kemajuan.json, dan hasilnya folder hasil_<video>.
"""
import json
import os
import subprocess
import time
from pathlib import Path

import imageio_ffmpeg


class Gagal(Exception):
    """Kegagalan yang pesannya layak dibaca pengguna."""


def tulis_json(berkas, isi, **pilihan):
    """Menulis lewat file sementara supaya pembaca tidak pernah melihat isi setengah jadi."""
    berkas = Path(berkas)
    sementara = berkas.with_name(berkas.name + ".tmp")
    sementara.write_text(json.dumps(isi, ensure_ascii=False, **pilihan), encoding="utf-8")
    ganti(sementara, berkas)


def ganti(asal, tujuan):
    # Windows menolak mengganti file yang sedang dibaca proses lain, biasanya hanya sesaat.
    for sisa in range(50, -1, -1):
        try:
            os.replace(asal, tujuan)
            return
        except PermissionError:
            if not sisa:
                raise
            time.sleep(0.1)


class Kemajuan:
    def __init__(self, berkas=None):
        self.berkas = berkas
        self.isi = {"tahap": "mulai", "persen": 0, "selesai": 0, "jumlah": 0,
                    "nama": "", "pesan": "", "catatan": [], "galat": "", "hasil": ""}

    def lapor(self, **ubah):
        baru = {**self.isi, **ubah}
        if baru == self.isi:
            return
        self.isi = baru
        if self.berkas:
            tulis_json(self.berkas, baru)
        print(f"{baru['tahap']} {baru['persen']}% {baru['pesan']}".rstrip(), flush=True)

    def catat(self, teks):
        """Hal yang perlu diketahui pengguna walaupun prosesnya tetap berhasil."""
        if teks not in self.isi["catatan"]:
            self.lapor(catatan=self.isi["catatan"] + [teks])


def ffmpeg(*argumen, folder=None, tingkat="error"):
    return subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-hide_banner", "-nostdin", "-nostats",
         "-loglevel", tingkat, *map(str, argumen)],
        cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
