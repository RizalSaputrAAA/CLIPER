"""Mengambil video dari tautan YouTube."""
import re
from urllib.parse import parse_qs, urlsplit

import imageio_ffmpeg

from . import Gagal, ganti

SITUS = {"youtube.com", "www.youtube.com", "m.youtube.com"}
SARAN = "Pakai file video sebagai gantinya."
SALAH = ("Tautannya salah. Pakai tautan satu video YouTube, misalnya https://youtu.be/... "
         "atau https://www.youtube.com/watch?v=...")
# Urutannya penting: pesan jaringan bisa memuat kata yang juga dipakai di pesan lain.
GALAT = (
    (r"getaddrinfo|timed out|Connection|Unable to connect|Failed to establish|Network|TransportError|ProxyError",
     "Internet terputus saat mengunduh video. Periksa internet, lalu coba lagi."),
    (r"not a bot", f"YouTube menolak unduhan otomatis. {SARAN}"),
    (r"private", f"Video ini privat, jadi tidak bisa diunduh. {SARAN}"),
    (r"members|join this channel", "Video ini hanya untuk anggota kanalnya, jadi tidak bisa diunduh."),
    (r"confirm your age|age.restricted", f"Video ini dibatasi umur, jadi tidak bisa diunduh. {SARAN}"),
    (r"in your country|geo", "Video ini tidak tersedia di negaramu."),
    (r"live event|Premieres in", "Video ini belum tayang. Coba lagi setelah selesai tayang."),
    (r"429|Too Many Requests", "YouTube sedang membatasi unduhan. Coba lagi beberapa menit lagi."),
    (r"No space left|Errno 28", "Penyimpanan laptop penuh. Kosongkan sebagian, lalu coba lagi."),
    (r"unavailable|not available|removed|terminated|Incomplete YouTube ID",
     "Video tidak ditemukan. Mungkin sudah dihapus atau tautannya salah."),
)


def nomor(alamat):
    """Mengembalikan nomor video dari tautan youtu.be, watch, atau shorts. None bila bukan tautan video.
    Tambahan seperti ?si= atau &list= diabaikan."""
    alamat = alamat.strip()
    if "://" not in alamat:
        alamat = f"https://{alamat}"
    try:
        u = urlsplit(alamat)
        if u.scheme not in ("http", "https") or u.port is not None or u.username is not None:
            return None
    except ValueError:
        return None
    bagian = u.path.strip("/").split("/")
    if u.hostname == "youtu.be" and len(bagian) == 1:
        calon = bagian[0]
    elif u.hostname in SITUS and bagian == ["watch"]:
        calon = parse_qs(u.query).get("v", [""])[0]
    elif u.hostname in SITUS and len(bagian) == 2 and bagian[0] == "shorts":
        calon = bagian[1]
    else:
        return None
    return calon if re.fullmatch(r"[\w-]{11}", calon, re.ASCII) else None


def cari_unduhan(video, folder):
    """Nama file bila video itu sudah pernah diunduh. Nomor videonya selalu ada di ujung nama."""
    for f in sorted(folder.iterdir()):
        if f.is_file() and f.suffix.lower() in (".mp4", ".mkv", ".webm") and f.stem.endswith(f"[{video}]"):
            return f.name
    return None


def jelaskan(teks):
    for pola, pesan in GALAT:
        if re.search(pola, teks, re.IGNORECASE):
            return pesan
    return f"Video tidak bisa diambil dari YouTube. {SARAN}"


def unduh(alamat, folder, kerja, kemajuan):
    """Mengembalikan nama file video di dalam folder."""
    import yt_dlp

    video = nomor(alamat)
    if not video:
        raise Gagal(SALAH)
    if ada := cari_unduhan(video, folder):
        return ada

    def pantau(d):
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if d["status"] == "downloading" and total:
            # Gambar dan suara diunduh bergantian. Angkanya tidak boleh mundur saat pindah ke suara.
            persen = min(99, int(d["downloaded_bytes"] / total * 100))
            kemajuan.lapor(persen=max(persen, kemajuan.isi["persen"]))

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
            info = y.extract_info(f"https://www.youtube.com/watch?v={video}", download=True)
    except yt_dlp.utils.DownloadError as salah:
        teks = re.sub(r"\x1b\[[\d;]*m", "", str(salah))
        print(teks, flush=True)
        raise Gagal(jelaskan(teks))
    unduhan = (info or {}).get("requested_downloads")
    if not unduhan:
        raise Gagal("Video ini masih siaran langsung. Coba lagi setelah siarannya selesai.")
    hasil = type(kerja)(unduhan[0]["filepath"])
    ganti(hasil, folder / hasil.name)
    return hasil.name
