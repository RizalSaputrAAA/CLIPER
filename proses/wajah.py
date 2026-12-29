"""
Bingkai yang mengikuti wajah, cukup dengan CPU.

Wajah diperiksa beberapa kali per detik. Gerak bingkai dihitung dari situ:
diam selama wajah masih di tengah, bergeser pelan bila keluar, dan langsung
pindah saat adegan berganti. Cara ini mengikuti SmoothedCameraman dan
SpeakerTracker dari OpenShorts (MIT, lihat lisensi/openshorts-MIT.txt).
"""
import re
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
import numpy as np

from . import Gagal, ffmpeg

MODEL = Path(__file__).with_name("model") / "wajah.tflite"
PER_DETIK = 3
LEBAR = 480
WAJAH_MINIMAL = 0.3   # sebagian kecil frame berwajah belum cukup untuk layar penuh
ZONA_DIAM = 0.18      # bagian dari lebar bingkai
YAKIN = 2             # pergeseran harus terlihat sekian kali supaya salah deteksi diabaikan
KECEPATAN = 0.6       # lebar bingkai per detik
JARAK_SAMA = 0.15     # wajah yang bergeser kurang dari ini dianggap orang yang sama


def ukuran_gambar(video):
    # Satu frame didekode supaya video dari HP yang diputar terbaca sesuai tampilannya.
    p = ffmpeg("-i", video, "-map", "0:v:0", "-frames:v", 1, "-vf", "showinfo", "-f", "null", "-", tingkat="info")
    m = re.search(r"\bs:(\d+)x(\d+)", p.stderr)
    if not m:
        raise Gagal("Gambar video tidak bisa dibaca. File mungkin rusak.")
    return int(m[1]), int(m[2])


def buat_pendeteksi():
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision

    # Dibaca sebagai isi file karena MediaPipe bisa gagal membuka alamat dengan huruf khusus.
    alat = vision.FaceDetector.create_from_options(vision.FaceDetectorOptions(
        base_options=BaseOptions(model_asset_buffer=MODEL.read_bytes()), min_detection_confidence=0.5))

    def cari(gambar):
        """Mengembalikan daftar (pusat 0 sampai 1, luas) setiap wajah."""
        kotak = [d.bounding_box for d in
                 alat.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=gambar)).detections]
        return [((k.origin_x + k.width / 2) / gambar.shape[1], k.width * k.height) for k in kotak]

    return cari


def amati(video, mulai, durasi, ukuran, cari):
    """Mengembalikan wajah di setiap frame contoh dan waktu pergantian adegan."""
    tinggi = max(2, round(LEBAR * ukuran[1] / ukuran[0] / 2) * 2)
    besar = LEBAR * tinggi * 3
    wajah = []
    # Frame pertama selalu diloloskan: FFmpeg menganggap keluaran tanpa frame sebagai kegagalan.
    # Catatan FFmpeg ditampung di file; pipa yang penuh akan membuat keduanya saling menunggu.
    with tempfile.TemporaryFile() as catatan:
        p = subprocess.Popen(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-nostdin", "-nostats", "-loglevel", "info",
             "-ss", f"{mulai:.3f}", "-t", f"{durasi:.3f}", "-i", str(video), "-filter_complex",
             f"[0:v]scale={LEBAR}:{tinggi},split[a][b];[a]fps={PER_DETIK},format=rgb24[v];"
             "[b]select='eq(n,0)+gt(scene,0.3)',showinfo[c]",
             "-map", "[v]", "-f", "rawvideo", "pipe:1", "-map", "[c]", "-f", "null", "-"],
            stdout=subprocess.PIPE, stderr=catatan)
        try:
            while len(isi := p.stdout.read(besar)) == besar:
                wajah.append(cari(np.frombuffer(isi, np.uint8).reshape(tinggi, LEBAR, 3).copy()))
        finally:
            p.stdout.close()
            kode = p.wait()
        catatan.seek(0)
        teks = catatan.read().decode("utf-8", "replace")
    if kode or not wajah:
        raise Gagal("Gambar video tidak bisa dibaca. File mungkin rusak.")
    return wajah, [float(t) for t in re.findall(r"pts_time:([\d.]+)", teks)]


def orang_utama(contoh):
    """Dari daftar (waktu, wajah) satu adegan, mengikuti orang yang paling besar dan paling sering tampak."""
    orang = []
    for t, semua in contoh:
        bebas = list(orang)
        for x, luas in sorted(semua, key=lambda w: -w[1]):
            cocok = min(bebas, key=lambda o: abs(o["titik"][-1][1] - x), default=None)
            if cocok is None or abs(cocok["titik"][-1][1] - x) > JARAK_SAMA:
                cocok = {"titik": [], "bobot": 0}
                orang.append(cocok)
            else:
                bebas.remove(cocok)
            cocok["titik"].append((t, x))
            cocok["bobot"] += luas
    return max(orang, key=lambda o: o["bobot"], default={"titik": []})["titik"]


def gerak(titik, awal, akhir, lebar_bingkai):
    """Mengubah posisi wajah satu adegan menjadi titik (detik, pusat bingkai)."""
    if not titik:
        return [(awal, 0.5), (akhir, 0.5)]
    kini = float(np.median([x for _, x in titik[:3]]))
    jalur, bebas, tunggu = [(awal, kini)], awal, []
    for t, x in titik:
        if t < bebas or abs(x - kini) <= ZONA_DIAM * lebar_bingkai:
            tunggu = []
            continue
        tunggu.append(x)
        if len(tunggu) < YAKIN:
            continue
        tujuan = float(np.median(tunggu))
        tiba = min(akhir, t + abs(tujuan - kini) / (KECEPATAN * lebar_bingkai))
        if tiba <= t:
            break
        jalur += [(t, kini), (tiba, tujuan)]
        kini, bebas, tunggu = tujuan, tiba, []
    return jalur + [(akhir, kini)]


def jalur_bingkai(video, mulai, durasi, ukuran, cari):
    """Mengembalikan titik gerak bingkai, atau None bila wajahnya terlalu jarang tampak."""
    lebar_bingkai = min(1, 9 / 16 * ukuran[1] / ukuran[0])
    if lebar_bingkai == 1:
        return [(0, 0.5)]  # video sudah tegak, tidak ada sisi yang perlu dipilih
    wajah, ganti = amati(video, mulai, durasi, ukuran, cari)
    if sum(map(bool, wajah)) < WAJAH_MINIMAL * len(wajah):
        return None
    batas = [0.0, *sorted(t for t in ganti if 0 < t < durasi), durasi]
    jalur = []
    for a, b in zip(batas, batas[1:]):
        contoh = [(n / PER_DETIK, w) for n, w in enumerate(wajah) if a <= n / PER_DETIK < b]
        jalur += gerak(orang_utama(contoh), a, b, lebar_bingkai)
    return jalur
