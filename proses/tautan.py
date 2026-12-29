"""Mengambil video dari tautan YouTube."""
import re
from urllib.parse import urlsplit

import imageio_ffmpeg

from . import Gagal, ganti

SITUS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
SARAN = "Unduh videonya sendiri, lalu pakai Unggah video."


def sah(alamat):
    try:
        u = urlsplit(alamat)
        return u.scheme == "https" and u.hostname in SITUS and u.port is None and not u.username
    except ValueError:
        return False


def unduh(alamat, folder, kerja, kemajuan):
    """Mengembalikan nama file video di dalam folder."""
    import yt_dlp

    if not sah(alamat):
        raise Gagal("Tautan harus dari YouTube dan diawali https://")

    def pantau(d):
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if d["status"] == "downloading" and total:
            kemajuan.lapor(persen=min(99, int(d["downloaded_bytes"] / total * 100)))

    kemajuan.lapor(tahap="unduh", persen=0)
    pilihan = {
        # H.264 didahulukan karena paling ringan dibaca laptop.
        "format": "bv*+ba/b", "format_sort": ["vcodec:h264", "res:1080", "acodec:aac"],
        "merge_output_format": "mp4", "noplaylist": True, "quiet": True, "noprogress": True,
        "windowsfilenames": True, "outtmpl": str(kerja / "%(title).80B [%(id)s].%(ext)s"),
        "ffmpeg_location": imageio_ffmpeg.get_ffmpeg_exe(), "progress_hooks": [pantau],
        "js_runtimes": {"deno": {}, "node": {}}, "retries": 3, "socket_timeout": 30,
        "match_filter": yt_dlp.utils.match_filter_func("!is_live"),
    }
    try:
        with yt_dlp.YoutubeDL(pilihan) as y:
            info = y.extract_info(alamat, download=True)
    except yt_dlp.utils.DownloadError as salah:
        teks = re.sub(r"\x1b\[[\d;]*m", "", str(salah))
        print(teks, flush=True)
        if "not a bot" in teks:
            raise Gagal(f"YouTube menolak unduhan otomatis. {SARAN}")
        raise Gagal(f"Video tidak bisa diambil dari YouTube. {SARAN}")
    unduhan = (info or {}).get("requested_downloads")
    if not unduhan:
        raise Gagal(f"Tautan ini tidak berisi video yang bisa diambil. {SARAN}")
    hasil = type(kerja)(unduhan[0]["filepath"])
    ganti(hasil, folder / hasil.name)
    return hasil.name
