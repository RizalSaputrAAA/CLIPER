"""Mengganti judul klip yang sudah jadi, tanpa memproses videonya dari awal."""
import json
import os
import re
import shutil

from . import Gagal, ganti, momen, render, tulis_json, wajah


def cari_video(folder, d):
    """Video asli sebuah klip, untuk klip lama yang belum punya versi tanpa judul."""
    nama = folder.name.removeprefix("hasil_")
    stem = {nama, re.sub(r" \(\d+\)$", "", nama)}
    try:
        ukuran = json.loads((folder / "transkrip_info.json").read_text(encoding="utf-8"))["ukuran"]
    except (OSError, ValueError, KeyError):
        return None
    for f in folder.parent.iterdir():
        # Ukurannya dicocokkan supaya tidak memotong video lain yang kebetulan bernama sama.
        if f.is_file() and (f.name == d.get("video") or f.stem in stem) and f.stat().st_size == ukuran:
            return f
    return None


def cari_kata(folder, d):
    kata = json.loads((folder / "transkrip.json").read_text(encoding="utf-8"))
    panjang = len(d["teks"].split(" "))
    for i, k in enumerate(kata):
        if abs(k["awal"] - d["mulai"]) < 1 and " ".join(x["teks"] for x in kata[i:i + panjang]) == d["teks"]:
            return kata[i:i + panjang]
    return None


def perbarui(folder, isian, buat, kemajuan):
    """isian: judul dari pengguna per nama file. buat: nama file yang judulnya ditulis Gemini."""
    daftar = json.loads((folder / "daftar_klip.json").read_text(encoding="utf-8"))
    klip = {d["file"]: d for d in daftar}
    sasaran = [f for f in klip if f in isian or f in buat]
    if not sasaran:
        raise Gagal("Klipnya tidak ditemukan. Muat ulang halaman, lalu coba lagi.")

    # Diperiksa sebelum memanggil Gemini, supaya kuota tidak terpakai untuk klip yang tidak bisa diubah.
    sumber = {}
    for f in list(sasaran):
        nomor = int(re.search(r"\d+", f)[0])
        if not (folder / f"dasar_{nomor}.mp4").is_file():
            sumber[f] = (cari_video(folder, klip[f]), cari_kata(folder, klip[f]))
            if not all(sumber[f]):
                sasaran.remove(f)
    if not sasaran:
        raise Gagal("Judul klip lama ini hanya bisa diganti bila video aslinya ada di folder video. "
                    "Kembalikan videonya, lalu coba lagi.")
    if lewat := sum(not all(s) for s in sumber.values()):
        kemajuan.catat(f"{lewat} klip dilewati karena video aslinya sudah tidak ada di folder video.")

    baru = {f: isian[f] for f in sasaran if f in isian}
    minta = [f for f in sasaran if f not in isian]
    if minta:
        kunci = os.environ.get("GEMINI_API_KEY", "").strip()
        if not kunci:
            raise Gagal("GEMINI_API_KEY di file .env masih kosong. Isi judulnya sendiri.")
        # Judul yang sekarang ikut dihindari, supaya hasilnya benar-benar berbeda.
        hindari = [d.get("hook", "") for d in daftar] + list(baru.values())
        jadi = momen.buat_judul([klip[f]["teks"] for f in minta], [""] * len(minta), kunci, kemajuan, hindari)
        baru.update({f: j for f, j in zip(minta, jadi) if j})
        if gagal := jadi.count(""):
            kemajuan.catat(f"{gagal} judul belum berhasil dibuat, jadi tidak diubah. Isi sendiri atau coba lagi nanti.")
    if not baru:
        raise Gagal(" ".join(kemajuan.isi["catatan"]))

    kerja = folder / "baru"
    shutil.rmtree(kerja, ignore_errors=True)
    kerja.mkdir()
    cari = None
    for n, (f, judul) in enumerate(baru.items()):
        kemajuan.lapor(tahap="tulis", selesai=n, jumlah=len(baru))
        d, nomor = klip[f], int(re.search(r"\d+", f)[0])
        mode = d.get("mode", "blur")
        if f in sumber:
            video, kata = sumber[f]
            bahan = {**d, "judul": judul, "hook": judul, "kata": kata, "alasan": d.get("alasan", "")}
            jalur = None
            if mode == "wajah":
                cari = cari or wajah.buat_pendeteksi()
                jalur = wajah.jalur_bingkai(video, *render.rentang(bahan), wajah.ukuran_gambar(video), cari) or [(0, 0.5)]
            render.potong(video, bahan, nomor, kerja, mode, jalur)
        else:
            render.ganti_judul(folder, nomor, judul, d["durasi"], mode, kerja)
        d["judul"] = d["hook"] = judul
    try:
        for berkas in kerja.iterdir():
            ganti(berkas, folder / berkas.name)
    except PermissionError:
        raise Gagal("Klip sedang dipakai program lain. Tutup pemutar videonya, lalu coba lagi.")
    tulis_json(folder / "daftar_klip.json", daftar, indent=2)
    shutil.rmtree(kerja, ignore_errors=True)
    return folder.name.removeprefix("hasil_")
