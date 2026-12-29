import argparse
import json
import os
import shutil
import sys
import traceback
from pathlib import Path

from dotenv import dotenv_values

from proses import Gagal, Kemajuan, ganti, judul, momen, render, tautan, tulis_json, wajah
from proses.transkrip import transkrip

BAWAAN = {"jumlah": 3, "min": 20, "maks": 45, "mode": "wajah", "model": "small", "bahasa": "id"}


def siapkan_folder(video, bahasa):
    """Folder hasil yang belum berisi klip. Klip lama dari video yang sama tidak pernah ditimpa,
    tetapi transkripnya dipakai lagi supaya tidak menghabiskan kuota."""
    n, folder, lama = 1, video.parent / f"hasil_{video.stem}", []
    while (folder / "daftar_klip.json").exists():
        lama.append(folder)
        n += 1
        folder = video.parent / f"hasil_{video.stem} ({n})"
    folder.mkdir(exist_ok=True)
    for f in reversed(lama):
        info = f / "transkrip_info.json"
        if info.exists() and json.loads(info.read_text(encoding="utf-8")).get("bahasa") == bahasa:
            for nama in ("transkrip.json", "transkrip_info.json"):
                shutil.copyfile(f / nama, folder / nama)
            break
    return folder


def buat_klip(video, p, kemajuan):
    if not video.is_file():
        raise Gagal(f"Video tidak ditemukan: {video}")
    folder = siapkan_folder(video, p["bahasa"])
    kemajuan.lapor(jumlah=p["jumlah"])

    kata = transkrip(video, folder, p["bahasa"], p["model"], kemajuan)
    if not kata:
        raise Gagal("Tidak ada ucapan yang terdengar di video ini.")

    kemajuan.lapor(tahap="momen", persen=0)
    dipilih = momen.pilih(kata, p["jumlah"], p["min"], p["maks"], kemajuan)
    if not dipilih:
        raise Gagal(f"Tidak ada bagian berdurasi {p['min']:.0f} sampai {p['maks']:.0f} detik. "
                    "Coba video yang lebih panjang.")
    kemajuan.lapor(jumlah=len(dipilih))
    if len(dipilih) < p["jumlah"]:
        kemajuan.catat(f"Hanya ada {len(dipilih)} momen yang cukup panjang di video ini.")

    # Klip dipindah ke tempatnya setelah semuanya jadi, supaya web tidak menampilkan hasil setengah jadi.
    baru = folder / "baru"
    shutil.rmtree(baru, ignore_errors=True)
    baru.mkdir()
    cari = wajah.buat_pendeteksi() if p["mode"] == "wajah" else None
    ukuran = wajah.ukuran_gambar(video) if cari else None
    daftar = []
    for n, klip in enumerate(dipilih, 1):
        mode, jalur = p["mode"], None
        if cari:
            kemajuan.lapor(tahap="wajah", selesai=n - 1)
            jalur = wajah.jalur_bingkai(video, *render.rentang(klip), ukuran, cari)
            if jalur is None:
                mode = "blur"
                kemajuan.catat("Klip yang jarang menampakkan wajah dibuat dengan gambar utuh dan latar buram.")
        kemajuan.lapor(tahap="potong", selesai=n - 1)
        daftar.append(render.potong(video, klip, n, baru, mode, jalur))
        kemajuan.lapor(selesai=n)
    try:
        for berkas in baru.iterdir():
            ganti(berkas, folder / berkas.name)
    except PermissionError:
        raise Gagal("Klip tidak bisa disimpan karena filenya sedang dipakai program lain. Coba lagi.")
    tulis_json(folder / "daftar_klip.json", daftar, indent=2)
    shutil.rmtree(baru, ignore_errors=True)
    return folder.name.removeprefix("hasil_")


def main():
    p = argparse.ArgumentParser(description="Potong video panjang jadi klip vertikal")
    p.add_argument("video", type=Path, nargs="?")
    p.add_argument("--pekerjaan", type=Path, help="file permintaan dari server")
    p.add_argument("--jumlah", type=int, help="banyaknya klip")
    p.add_argument("--min", type=float, help="durasi terpendek (detik)")
    p.add_argument("--maks", type=float, help="durasi terpanjang (detik)")
    p.add_argument("--mode", choices=["wajah", "blur", "crop"],
                   help="wajah: layar penuh mengikuti wajah, blur: gambar utuh dengan latar buram, "
                        "crop: layar penuh di tengah")
    p.add_argument("--model", help="model Whisper lokal, dipakai bila GROQ_API_KEY kosong")
    p.add_argument("--bahasa")
    a = vars(p.parse_args())
    video, pekerjaan = a.pop("video"), a.pop("pekerjaan")
    if bool(video) == bool(pekerjaan):
        p.error("isi salah satu: video atau --pekerjaan")

    # Hanya .env yang berlaku. Kunci dengan nama sama di Windows bisa milik proyek lain.
    atur = dotenv_values(Path(__file__).with_name(".env"))
    for nama in ("GROQ_API_KEY", "GEMINI_API_KEY", "GEMINI_MODEL", "CLIPER_ENKODER"):
        os.environ[nama] = atur.get(nama) or ""
    pilihan = {**BAWAAN, **{k: v for k, v in a.items() if v is not None}}
    kemajuan = Kemajuan()
    if pekerjaan:
        pekerjaan = pekerjaan.resolve()
        kemajuan = Kemajuan(pekerjaan.with_name("kemajuan.json"))
        pilihan.update(json.loads(pekerjaan.read_text(encoding="utf-8")))
        video = pekerjaan.parent / pilihan.get("video", "")
    try:
        if pilihan.get("jenis") == "judul":
            hasil = judul.perbarui(pekerjaan.parent.parent / pilihan["folder"], pilihan["isian"], pilihan["buat"], kemajuan)
            kemajuan.lapor(tahap="selesai", persen=100, pesan="", hasil=hasil)
            return
        if pilihan.get("tautan"):
            folder = pekerjaan.parent.parent
            video = folder / tautan.unduh(pilihan["tautan"], folder, pekerjaan.parent, kemajuan)
        video = video.resolve()
        kemajuan.lapor(nama=video.stem)
        hasil = buat_klip(video, pilihan, kemajuan)
        kemajuan.lapor(tahap="selesai", persen=100, pesan="", hasil=hasil)
    except Gagal as salah:
        kemajuan.lapor(galat=str(salah))
        sys.exit(str(salah))
    except Exception as salah:
        traceback.print_exc()
        kemajuan.lapor(galat=f"Ada kesalahan di program ({type(salah).__name__}). "
                             "Rinciannya di video/.kerja/keluaran.txt.")
        sys.exit(1)


if __name__ == "__main__":
    main()
