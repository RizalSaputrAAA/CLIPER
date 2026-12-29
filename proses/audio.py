"""Mengambil suara dari video, lalu memecahnya menjadi file kecil untuk dikirim."""
import re

from . import Gagal, ffmpeg

BATAS_UKURAN = 25_000_000  # batas satu file di Groq
PANJANG_BAGIAN = 600       # detik
CARI_HENING = 120          # jeda dicari di dua menit terakhir setiap bagian
TUMPANG = 2.5              # dipakai hanya bila tidak ada jeda untuk memotong


def ambil(video, tujuan):
    """Membuat FLAC mono 16 kHz. Mengembalikan durasi dan daftar bagian hening."""
    p = ffmpeg("-i", video, "-map", "0:a:0", "-vn", "-ac", 1, "-ar", 16000,
               # Suara yang mulai terlambat atau berlubang tetap sejajar dengan gambar.
               "-af", "aresample=async=1:first_pts=0,silencedetect=noise=-32dB:d=0.3",
               "-c:a", "flac", tujuan, tingkat="info")
    if p.returncode:
        if "matches no streams" in p.stderr:
            raise Gagal("Video ini tidak punya suara.")
        raise Gagal("Suara video tidak bisa dibaca. File mungkin rusak.")
    hening = [(float(akhir) - float(lama), float(akhir)) for akhir, lama in
              re.findall(r"silence_end: ([\d.]+) \| silence_duration: ([\d.]+)", p.stderr)]
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", ffmpeg("-i", tujuan, tingkat="info").stderr)
    if not m:
        raise Gagal("Suara video tidak bisa dibaca. File mungkin rusak.")
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]), hening


def bagi(durasi, hening, panjang=PANJANG_BAGIAN):
    """Mengembalikan daftar (awal, akhir, awal_kirim, akhir_kirim) dalam detik.
    Kata di antara awal dan akhir menjadi milik bagian itu."""
    batas, pas = [0.0], [True]
    while durasi - batas[-1] > panjang:
        ujung = batas[-1] + panjang
        calon = [(b - a, (a + b) / 2) for a, b in hening
                 if ujung - CARI_HENING <= (a + b) / 2 <= ujung and (a + b) / 2 > batas[-1] + 1]
        batas.append(max(calon)[1] if calon else ujung)
        pas.append(bool(calon))
    batas.append(durasi)
    pas.append(True)
    return [(a, b, max(0, a - (0 if pas[i] else TUMPANG)), min(durasi, b + (0 if pas[i + 1] else TUMPANG)))
            for i, (a, b) in enumerate(zip(batas, batas[1:]))]


def kompres(sumber, awal, akhir, tujuan):
    p = ffmpeg("-ss", f"{awal:.3f}", "-t", f"{akhir - awal:.3f}", "-i", sumber,
               "-c:a", "libopus", "-b:a", "32k", "-application", "voip", tujuan)
    if p.returncode:
        raise Gagal("Suara video gagal dikompres.")
    if tujuan.stat().st_size > BATAS_UKURAN:
        raise Gagal("Potongan suara melebihi 25 MB.")
