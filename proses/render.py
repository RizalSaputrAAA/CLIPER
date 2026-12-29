"""Membuat klip 1080x1920 bersubtitle dengan FFmpeg."""
import functools
import os
import shutil

from . import Gagal, ffmpeg

LAMA_HOOK = 4  # detik

KEPALA_ASS = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV
Style: Teks,Arial,88,&H00FFFFFF,&H00000000,&H00000000,-1,1,7,0,2,90,90,440
Style: Judul,Arial,68,&H00FFFFFF,&H00000000,&H00000000,-1,1,5,0,2,90,90,1310
Style: Hook,Arial,72,&H00201C1C,&H0042E4FB,&H0042E4FB,-1,3,22,0,8,110,110,170

[Events]
Format: Layer, Start, End, Style, Text
"""


def waktu(detik):
    cs = max(0, round(detik * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def aman(teks):
    return teks.replace("\\", "").replace("{", "(").replace("}", ")")


def tulis_judul(judul, durasi, berkas, penuh):
    # Pada gambar utuh ada ruang kosong di atas video. Pada layar penuh, judul hanya tampil sebentar.
    gaya, habis = ("Hook", min(durasi, LAMA_HOOK)) if penuh else ("Judul", durasi)
    baris = f"Dialogue: 0,{waktu(0)},{waktu(habis)},{gaya},{aman(judul)}\n" if judul else ""
    berkas.write_text(KEPALA_ASS + baris, encoding="utf-8")


def tulis_subtitle(klip, mulai, durasi, berkas):
    baris = []

    # Tampilkan 3 sampai 4 kata sekaligus, kata yang sedang diucapkan berwarna kuning.
    grup, isi = [], []
    for k in klip["kata"]:
        isi.append(k)
        if len(isi) == 4 or k["teks"][-1] in ".?!," or sum(len(x["teks"]) for x in isi) > 20:
            grup.append(isi)
            isi = []
    if isi:
        grup.append(isi)

    for g, isi in enumerate(grup):
        batas = grup[g + 1][0]["awal"] if g + 1 < len(grup) else mulai + durasi
        for n, k in enumerate(isi):
            habis = isi[n + 1]["awal"] if n + 1 < len(isi) else min(batas, k["akhir"] + 0.6)
            if habis <= k["awal"]:
                continue
            teks = " ".join(
                f"{{\\c&H00E5FF&}}{aman(x['teks'])}{{\\c&HFFFFFF&}}" if m == n else aman(x["teks"])
                for m, x in enumerate(isi)
            )
            baris.append(
                f"Dialogue: 1,{waktu(k['awal'] - mulai)},{waktu(habis - mulai)},Teks,{teks}"
            )
    berkas.write_text(KEPALA_ASS + "\n".join(baris) + "\n", encoding="utf-8")


ENKODER = {
    # Chip grafis Intel. Lebih cepat daripada prosesor dan tidak membebani laptop.
    "h264_qsv": ("nv12", ["-preset", "veryfast", "-global_quality", "23"]),
    # Untuk nanti, bila proses ini dipindah ke komputer dengan GPU NVIDIA.
    "h264_nvenc": ("yuv420p", ["-preset", "p4", "-cq", "23", "-b:v", "0"]),
    "libx264": ("yuv420p", ["-preset", "veryfast", "-crf", "21"]),
}


@functools.lru_cache(1)
def pilih_enkoder():
    diminta = os.environ.get("CLIPER_ENKODER", "").strip()
    if diminta in ENKODER:
        return diminta
    for nama in ("h264_nvenc", "h264_qsv"):
        bentuk, pilihan = ENKODER[nama]
        # Terdaftar di FFmpeg belum berarti perangkatnya ada, jadi dicoba dulu.
        if not ffmpeg("-f", "lavfi", "-i", "testsrc=s=1080x1920:r=30", "-frames:v", 5, "-pix_fmt", bentuk,
                      "-c:v", nama, *pilihan, "-f", "null", "-").returncode:
            return nama
    return "libx264"


def susun_gambar(mode, jalur):
    if mode == "blur":
        return ("[0:v]fps=30,split[a][b];"
                "[a]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,"
                "boxblur=12:2,eq=brightness=-0.12,scale=1080:1920[latar];"
                "[b]scale=1080:1920:force_original_aspect_ratio=decrease[depan];"
                "[latar][depan]overlay=(W-w)/2:(H-h)/2[v0]")
    # Diperbesar dulu baru dipotong, supaya bingkai bergeser halus dan tidak meloncat per piksel asli.
    besar = "[0:v]fps=30,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920"
    return f"{besar}:x='{rumus(jalur)}':y=0[v0]" if mode == "wajah" else f"{besar}[v0]"


def rumus(jalur):
    """Mengubah titik (detik, pusat 0 sampai 1) menjadi rumus posisi bingkai untuk FFmpeg."""
    if len(jalur) == 1:
        pusat = f"{jalur[0][1]:.4f}"
    else:
        ruas = [f"lt(t,{jalur[0][0]:.3f})*{jalur[0][1]:.4f}"]
        for (a, x), (b, y) in zip(jalur, jalur[1:]):
            if b > a:
                ruas.append(f"gte(t,{a:.3f})*lt(t,{b:.3f})*({x:.4f}+({y - x:.4f})*(t-{a:.3f})/{b - a:.3f})")
        ruas.append(f"gte(t,{jalur[-1][0]:.3f})*{jalur[-1][1]:.4f}")
        pusat = "+".join(ruas)
    return f"clip(iw*({pusat})-540,0,iw-1080)"


def rentang(klip):
    mulai = max(0, klip["kata"][0]["awal"] - 0.15)
    return mulai, klip["kata"][-1]["akhir"] + 0.35 - mulai


def jalankan(nomor, folder, susun):
    """Bila chip grafis gagal di tengah jalan, klip yang sama diulang dengan prosesor."""
    for enkoder in dict.fromkeys((pilih_enkoder(), "libx264")):
        bentuk, pilihan = ENKODER[enkoder]
        # Dijalankan dari dalam folder hasil supaya alamat subtitle aman di Windows.
        p = ffmpeg(*susun(bentuk, ["-c:v", enkoder, *pilihan]), folder=folder)
        if not p.returncode:
            return
        print(p.stderr[-2000:], flush=True)
    raise Gagal(f"FFmpeg gagal membuat klip {nomor}: {p.stderr.strip()[-300:]}")


def potong(video, klip, nomor, folder, mode, jalur=None):
    """Membuat klip_N.mp4, dan dasar_N.mp4 yang sama tetapi tanpa judul supaya judulnya bisa diganti nanti."""
    mulai, durasi = rentang(klip)
    tulis_subtitle(klip, mulai, durasi, folder / f"klip_{nomor}.ass")
    tulis_judul(klip["hook"], durasi, folder / f"judul_{nomor}.ass", penuh=mode != "blur")
    suara = ["-map", "0:a:0", "-c:a", "aac", "-b:a", "160k", "-ar", 48000, "-movflags", "+faststart"]
    jalankan(nomor, folder, lambda bentuk, enkoder: [
        "-ss", f"{mulai:.3f}", "-t", f"{durasi:.3f}", "-i", video, "-filter_complex",
        f"{susun_gambar(mode, jalur)};[v0]ass=klip_{nomor}.ass,setsar=1,split[a1][b1];"
        f"[a1]format={bentuk}[dasar];[b1]ass=judul_{nomor}.ass,format={bentuk}[v]",
        "-map", "[dasar]", *enkoder, *suara, f"dasar_{nomor}.mp4",
        "-map", "[v]", *enkoder, *suara, f"klip_{nomor}.mp4"])
    return {"file": f"klip_{nomor}.mp4", "judul": klip["judul"], "hook": klip["hook"], "mulai": round(mulai, 1),
            "durasi": round(durasi, 1), "skor": klip["skor"], "alasan": klip["alasan"], "mode": mode,
            "video": video.name, "teks": " ".join(k["teks"] for k in klip["kata"])}


def ganti_judul(folder, nomor, judul, durasi, mode, tujuan):
    """Menulis ulang judul di atas dasar_N.mp4. Video aslinya tidak diperlukan."""
    tulis_judul(judul, durasi, tujuan / f"judul_{nomor}.ass", penuh=mode != "blur")
    if not judul:
        shutil.copyfile(folder / f"dasar_{nomor}.mp4", tujuan / f"klip_{nomor}.mp4")
        return
    jalankan(nomor, tujuan, lambda bentuk, enkoder: [
        "-i", folder / f"dasar_{nomor}.mp4", "-vf", f"ass=judul_{nomor}.ass,format={bentuk}",
        *enkoder, "-c:a", "copy", "-movflags", "+faststart", f"klip_{nomor}.mp4"])
