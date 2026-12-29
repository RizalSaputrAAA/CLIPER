"""
Pemotong video otomatis (versi uji coba)

Mengubah satu video panjang menjadi beberapa klip vertikal 1080x1920 bersubtitle.

Pasang dulu : pip install faster-whisper imageio-ffmpeg
Cara pakai  : python main.py video.mp4
Hasil       : folder "hasil_<nama video>"
"""
import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import imageio_ffmpeg

# Kata yang sering muncul di kalimat pembuka yang menarik. Silakan ditambah.
KATA_MENARIK = {
    "kenapa", "mengapa", "gimana", "bagaimana", "rahasia", "ternyata", "jangan",
    "kesalahan", "salah", "cara", "gagal", "bangkrut", "sukses", "berhasil",
    "untung", "rugi", "modal", "uang", "gratis", "bahaya", "penting", "padahal",
    "faktanya", "masalahnya", "banyak", "orang", "pertama", "terbesar", "mahal",
}
# Klip yang dibuka dengan kata ini biasanya terasa terpotong di tengah.
KATA_SAMBUNG = {
    "dan", "terus", "jadi", "nah", "tapi", "tetapi", "karena", "makanya", "lalu",
    "atau", "itu", "ini", "oke", "ya", "kemudian", "sehingga", "selain",
}
# Kalimat yang dibuka begini menandakan pindah topik atau penutup.
TANDA_PINDAH = (
    "selanjutnya", "baik", "oke", "itu saja", "sampai jumpa", "sekian", "nanti kita",
    "sekarang kita", "kita lanjut", "berikutnya",
)


# Suara menjadi teks

def siapkan_model(model):
    """Mengembalikan folder model suara. Model diunduh sekali saja, saat pertama dipakai."""
    # Jalur xet milik Hugging Face bisa macet di 0 byte tanpa pesan kesalahan.
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    from faster_whisper.utils import download_model
    from huggingface_hub.constants import HF_HUB_CACHE

    try:
        folder = Path(download_model(model, local_files_only=True))
        # Unduhan yang terputus meninggalkan folder tanpa model.bin.
        if (folder / "model.bin").exists():
            return str(folder)
    except Exception:
        pass

    print("0/3 Mengunduh model suara, hanya sekali dan butuh internet...")
    selesai = threading.Event()

    def pantau():
        while not selesai.wait(1):
            ukuran = [f.stat().st_size for f in
                      Path(HF_HUB_CACHE).glob(f"models--*faster-whisper-{model}/blobs/*.incomplete")]
            print(f"\r    {max(ukuran, default=0) // 1_000_000} MB", end="", flush=True)

    threading.Thread(target=pantau, daemon=True).start()
    try:
        for sisa in range(9, -1, -1):
            try:
                folder = Path(download_model(model))
                if (folder / "model.bin").exists():
                    return str(folder)
            except ValueError:
                sys.exit(f"Model {model} tidak dikenal.")
            except Exception as salah:
                if not sisa:
                    sys.exit(f"Model suara gagal diunduh. Periksa internet, lalu coba lagi. ({type(salah).__name__})")
            time.sleep(3)
        sys.exit("Model suara gagal diunduh. Periksa internet, lalu coba lagi.")
    finally:
        selesai.set()
        print()


def transkrip(video, folder, model, bahasa):
    """Mengembalikan daftar kata beserta waktunya. Hasilnya disimpan supaya
    percobaan berikutnya tidak perlu mengulang dari awal."""
    simpanan = folder / "transkrip.json"
    penanda = folder / "transkrip_info.json"
    berkas = video.stat()
    ciri = {"model": model, "bahasa": bahasa, "ukuran": berkas.st_size, "diubah": berkas.st_mtime_ns}
    # Transkrip lama hanya dipakai kalau video, model, dan bahasanya sama.
    if simpanan.exists() and penanda.exists() and json.loads(penanda.read_text(encoding="utf-8")) == ciri:
        print("1/3 Memakai transkrip yang sudah ada")
        return json.loads(simpanan.read_text(encoding="utf-8"))

    from faster_whisper import WhisperModel

    berkas_model = siapkan_model(model)
    print(f"1/3 Mengubah suara jadi teks (model {model}), ini bagian paling lama...")
    whisper = WhisperModel(berkas_model, device="cpu", compute_type="int8")
    bagian, info = whisper.transcribe(
        str(video), language=bahasa, word_timestamps=True, vad_filter=True
    )
    kata = []
    for b in bagian:
        for w in b.words or []:
            if w.word.strip():
                kata.append({"teks": w.word.strip(), "awal": w.start, "akhir": w.end})
        print(f"\r    {min(100, b.end / info.duration * 100):3.0f}%", end="", flush=True)
    print()
    penanda.unlink(missing_ok=True)
    simpanan.write_text(json.dumps(kata, ensure_ascii=False), encoding="utf-8")
    penanda.write_text(json.dumps(ciri), encoding="utf-8")
    return kata


# Memilih momen

def susun_kalimat(kata):
    kalimat, isi = [], []
    for i, k in enumerate(kata):
        isi.append(k)
        jeda = kata[i + 1]["awal"] - k["akhir"] if i + 1 < len(kata) else 99
        if k["teks"][-1] in ".?!" or jeda > 0.8 or len(isi) >= 30:
            kalimat.append(isi)
            isi = []
    return kalimat


def bersih(teks):
    return re.sub(r"[^\w]", "", teks.lower())


def nilai(potongan):
    """Memberi nilai sebuah calon klip. Makin tinggi, makin layak dipilih.
    Bagian inilah yang nanti diganti model AI."""
    pembuka = potongan[0]
    semua = [k for kal in potongan for k in kal]
    durasi = semua[-1]["akhir"] - semua[0]["awal"]

    skor = 0.0
    if pembuka[-1]["teks"].endswith("?"):
        skor += 3
    skor += 1.5 * min(2, sum(bersih(k["teks"]) in KATA_MENARIK for k in pembuka))
    skor += 0.3 * min(5, sum(bersih(k["teks"]) in KATA_MENARIK for k in semua))
    if any(c.isdigit() for k in pembuka for c in k["teks"]):
        skor += 1
    if bersih(pembuka[0]["teks"]) in KATA_SAMBUNG:
        skor -= 3
    if semua[-1]["teks"][-1] in ".?!":
        skor += 1
    for kal in potongan[1:]:
        if " ".join(bersih(k["teks"]) for k in kal).startswith(TANDA_PINDAH):
            skor -= 2
    diam = sum(max(0, b["awal"] - a["akhir"] - 1) for a, b in zip(semua, semua[1:]))
    skor -= diam
    skor -= abs(durasi - 30) / 30
    return skor


def pilih_momen(kata, jumlah, minimal, maksimal):
    kalimat = susun_kalimat(kata)
    calon = []
    for i in range(len(kalimat)):
        for j in range(i, len(kalimat)):
            durasi = kalimat[j][-1]["akhir"] - kalimat[i][0]["awal"]
            if durasi > maksimal:
                break
            if durasi >= minimal:
                calon.append((nilai(kalimat[i:j + 1]), i, j))

    dipilih = []
    for skor, i, j in sorted(calon, reverse=True):
        if all(j < a or i > b for _, a, b in dipilih):
            dipilih.append((skor, i, j))
        if len(dipilih) == jumlah:
            break

    hasil = []
    for skor, i, j in sorted(dipilih, key=lambda d: d[1]):
        hasil.append({
            "judul": buat_judul(kalimat[i]),
            "skor": round(skor, 2),
            "kata": [k for kal in kalimat[i:j + 1] for k in kal],
        })
    return hasil


def buat_judul(kalimat, batas=60):
    judul = ""
    for k in kalimat:
        if len(judul) + len(k["teks"]) + 1 > batas:
            return judul.rstrip(" ,.") + "..."
        judul = f"{judul} {k['teks']}".strip()
    return judul.rstrip(".,")


# Subtitle dan pemotongan

KEPALA_ASS = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV
Style: Teks,Arial,88,&H00FFFFFF,&H00000000,&H00000000,-1,1,7,0,2,90,90,440
Style: Judul,Arial,68,&H00FFFFFF,&H00000000,&H00000000,-1,1,5,0,2,90,90,1310

[Events]
Format: Layer, Start, End, Style, Text
"""


def waktu(detik):
    cs = max(0, round(detik * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def aman(teks):
    return teks.replace("\\", "").replace("{", "(").replace("}", ")")


def tulis_subtitle(klip, mulai, durasi, berkas, pakai_judul):
    baris = []
    if pakai_judul:
        baris.append(f"Dialogue: 0,{waktu(0)},{waktu(durasi)},Judul,{aman(klip['judul'])}")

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


def potong(video, klip, nomor, folder, mode):
    mulai = max(0, klip["kata"][0]["awal"] - 0.15)
    durasi = klip["kata"][-1]["akhir"] + 0.35 - mulai
    ass, keluaran = f"klip_{nomor}.ass", f"klip_{nomor}.mp4"
    tulis_subtitle(klip, mulai, durasi, folder / ass, pakai_judul=(mode == "blur"))

    if mode == "crop":
        gambar = "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920[v0]"
    else:
        gambar = (
            "[0:v]split[a][b];"
            "[a]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,"
            "boxblur=12:2,eq=brightness=-0.12,scale=1080:1920[latar];"
            "[b]scale=1080:1920:force_original_aspect_ratio=decrease[depan];"
            "[latar][depan]overlay=(W-w)/2:(H-h)/2[v0]"
        )
    # Dijalankan dari dalam folder hasil supaya alamat subtitle aman di Windows.
    proses = subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
            "-ss", f"{mulai:.3f}", "-t", f"{durasi:.3f}", "-i", str(video),
            "-filter_complex", f"{gambar};[v0]ass={ass},setsar=1,format=yuv420p[v]",
            "-map", "[v]", "-map", "0:a:0",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-r", "30",
            "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
            "-movflags", "+faststart", keluaran,
        ],
        cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if proses.returncode:
        sys.exit(f"FFmpeg gagal di klip {nomor}:\n{proses.stderr}")
    return {"file": keluaran, "judul": klip["judul"], "mulai": round(mulai, 1),
            "durasi": round(durasi, 1), "skor": klip["skor"],
            "teks": " ".join(k["teks"] for k in klip["kata"])}


def main():
    p = argparse.ArgumentParser(description="Potong video panjang jadi klip vertikal")
    p.add_argument("video", type=Path)
    p.add_argument("--jumlah", type=int, default=3, help="banyaknya klip")
    p.add_argument("--min", type=float, default=20, help="durasi terpendek (detik)")
    p.add_argument("--maks", type=float, default=45, help="durasi terpanjang (detik)")
    p.add_argument("--mode", choices=["blur", "crop"], default="blur",
                   help="blur: gambar utuh dengan latar buram, crop: penuh layar, sisi terpotong")
    p.add_argument("--model", default="small", help="tiny, base, small, medium")
    p.add_argument("--bahasa", default="id")
    a = p.parse_args()

    video = a.video.resolve()
    if not video.is_file():
        sys.exit(f"Video tidak ditemukan: {video}")
    folder = video.parent / f"hasil_{video.stem}"
    folder.mkdir(exist_ok=True)

    kata = transkrip(video, folder, a.model, a.bahasa)
    if not kata:
        sys.exit("Tidak ada ucapan yang terdengar di video ini.")

    print("2/3 Memilih momen")
    momen = pilih_momen(kata, a.jumlah, a.min, a.maks)
    if not momen:
        sys.exit(f"Tidak ada bagian berdurasi {a.min:.0f} sampai {a.maks:.0f} detik. "
                 "Coba video lebih panjang atau kecilkan --min.")

    print("3/3 Memotong video")
    daftar = []
    for n, klip in enumerate(momen, 1):
        d = potong(video, klip, n, folder, a.mode)
        daftar.append(d)
        print(f"    {d['file']}  {d['durasi']:.0f} detik  {d['judul']}")
    (folder / "daftar_klip.json").write_text(
        json.dumps(daftar, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Selesai. Buka folder: {folder}")


if __name__ == "__main__":
    main()