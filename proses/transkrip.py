"""Suara menjadi teks dengan waktu per kata: Groq, atau Whisper lokal bila tanpa kunci."""
import difflib
import json
import os
import re
import sys
import tempfile
import threading
import time
from pathlib import Path

import requests

from . import Gagal, audio, pemakaian, tulis_json

ALAMAT = "https://api.groq.com/openai/v1/audio/transcriptions"
MODEL = "whisper-large-v3-turbo"
TUNGGU_MAKS = 65 * 60  # kuota per jam layak ditunggu, kuota harian tidak
COBA_MAKS = 5


def bersih(teks):
    return re.sub(r"[^\w]", "", teks.lower())


def transkrip(video, folder, bahasa, model_lokal, kemajuan):
    """Mengembalikan daftar kata. Hasilnya disimpan supaya tidak perlu diulang."""
    simpanan, penanda = folder / "transkrip.json", folder / "transkrip_info.json"
    kunci = os.environ.get("GROQ_API_KEY", "").strip()
    berkas = video.stat()
    ciri = {"model": MODEL if kunci else model_lokal, "bahasa": bahasa,
            "ukuran": berkas.st_size, "diubah": berkas.st_mtime_ns}
    # Tanpa kunci, transkrip Groq yang sudah ada tetap lebih baik daripada mengulang di laptop.
    layak = [ciri, {**ciri, "model": MODEL}]
    if simpanan.exists() and penanda.exists() and json.loads(penanda.read_text(encoding="utf-8")) in layak:
        kemajuan.lapor(tahap="teks", persen=100, pesan="")
        return json.loads(simpanan.read_text(encoding="utf-8"))

    if kunci:
        kata = lewat_groq(video, folder, bahasa, kunci, ciri, kemajuan)
    else:
        kemajuan.catat("GROQ_API_KEY masih kosong, jadi suara diubah jadi teks di laptop dan lebih lama.")
        kata = lewat_lokal(video, bahasa, model_lokal, kemajuan)
    penanda.unlink(missing_ok=True)
    tulis_json(simpanan, kata)
    tulis_json(penanda, ciri)
    (folder / "transkrip_bagian.json").unlink(missing_ok=True)
    return kata


# Groq

def lewat_groq(video, folder, bahasa, kunci, ciri, kemajuan):
    catatan = folder / "transkrip_bagian.json"
    jadi = {}
    if catatan.exists():
        lama = json.loads(catatan.read_text(encoding="utf-8"))
        if lama["ciri"] == ciri:
            jadi = lama["bagian"]

    kemajuan.lapor(tahap="audio", persen=0, pesan="")
    kata = []
    with tempfile.TemporaryDirectory(prefix="cliper-") as sementara:
        utuh = Path(sementara) / "utuh.flac"
        durasi, hening = audio.ambil(video, utuh)
        bagian = audio.bagi(durasi, hening)
        for n, (awal, akhir, kirim_awal, kirim_akhir) in enumerate(bagian):
            kemajuan.lapor(tahap="teks", persen=round(n / len(bagian) * 100), pesan="")
            nomor = f"{kirim_awal:.2f}-{kirim_akhir:.2f}"
            if nomor not in jadi:
                kecil = Path(sementara) / "audio.ogg"
                audio.kompres(utuh, kirim_awal, kirim_akhir, kecil)
                jadi[nomor] = rapikan(kirim(kecil, bahasa, kunci, kemajuan))
                pemakaian.catat("groq", max(10, round(kirim_akhir - kirim_awal)))  # Groq menghitung minimal 10 detik
                tulis_json(catatan, {"ciri": ciri, "bagian": jadi})
            gabung(kata, jadi[nomor], kirim_awal, awal, akhir if n + 1 < len(bagian) else float("inf"))
    kemajuan.lapor(tahap="teks", persen=100, pesan="")
    return kata


def gabung(kata, tambahan, geser, awal, akhir):
    """Menambahkan kata dari satu bagian, dengan waktu dihitung dari awal video."""
    for k in tambahan:
        k = {"teks": k["teks"], "awal": round(k["awal"] + geser, 3), "akhir": round(k["akhir"] + geser, 3)}
        if not awal <= (k["awal"] + k["akhir"]) / 2 < akhir:
            continue
        # Kata di garis potong bisa terdengar di dua bagian dengan waktu sedikit berbeda.
        if kata and k["awal"] < kata[-1]["akhir"] and bersih(k["teks"]) == bersih(kata[-1]["teks"]):
            continue
        # Groq kadang memulai kalimat baru sedikit sebelum kata terakhir selesai.
        if kata and k["awal"] < kata[-1]["akhir"]:
            k["awal"] = kata[-1]["akhir"]
            k["akhir"] = max(k["akhir"], round(k["awal"] + 0.05, 3))
        kata.append(k)


def rapikan(jawaban):
    kata = [{"teks": str(w["word"]).strip(), "awal": float(w["start"]), "akhir": float(w["end"])}
            for w in jawaban.get("words") or [] if str(w["word"]).strip()]
    # Daftar kata bisa datang tanpa tanda baca, padahal tanda baca menentukan batas kalimat.
    lengkap = str(jawaban.get("text") or "").split()
    cocok = difflib.SequenceMatcher(None, [bersih(k["teks"]) for k in kata],
                                    [bersih(t) for t in lengkap], autojunk=False)
    for a, b, n in cocok.get_matching_blocks():
        for i in range(n):
            kata[a + i]["teks"] = lengkap[b + i]
    return kata


def kirim(berkas, bahasa, kunci, kemajuan):
    data = [("model", MODEL), ("language", bahasa), ("temperature", "0"),
            ("response_format", "verbose_json"), ("timestamp_granularities[]", "word")]
    gagal = tertunda = 0
    while True:
        try:
            with berkas.open("rb") as f:
                r = requests.post(ALAMAT, headers={"Authorization": f"Bearer {kunci}"}, data=data,
                                  files={"file": ("audio.ogg", f, "audio/ogg")}, timeout=(15, 300))
        except requests.RequestException:
            r = None
        if r is not None and r.status_code == 200:
            try:
                return r.json()
            except ValueError:
                r = None
        if r is not None and r.status_code == 429:
            jeda = lama_tunggu(r)
            pemakaian.catat_habis("groq", time.time() + jeda)
            if tertunda + jeda > TUNGGU_MAKS:
                raise Gagal(f"Kuota Groq habis. Coba lagi sekitar {menit(jeda)} lagi. "
                            "Bagian yang sudah selesai tersimpan.")
            tertunda += jeda
            tunggu(jeda, kemajuan)
            continue
        if r is not None and r.status_code in (401, 403):
            raise Gagal("Groq menolak kuncinya. Periksa GROQ_API_KEY di file .env.")
        if r is not None and 400 <= r.status_code < 500 and r.status_code != 408:
            raise Gagal(f"Groq menolak permintaan ({r.status_code}): {pesan_galat(r)}")
        gagal += 1
        if gagal >= COBA_MAKS:
            raise Gagal("Groq tidak bisa dihubungi. Periksa internet, lalu coba lagi. "
                        "Bagian yang sudah selesai tersimpan.")
        time.sleep(2 ** gagal)


def pesan_galat(r):
    try:
        return str(r.json()["error"]["message"])[:300]
    except (ValueError, KeyError, TypeError):
        return "tanpa penjelasan"


def lama_tunggu(r):
    try:
        return max(1.0, float(r.headers.get("retry-after", "")))
    except ValueError:
        return 60.0


def menit(detik):
    return f"{max(1, round(detik / 60))} menit"


def tunggu(detik, kemajuan):
    selesai = time.monotonic() + detik
    while (sisa := selesai - time.monotonic()) > 0:
        kemajuan.lapor(pesan=f"Kuota Groq habis, lanjut otomatis sekitar {menit(sisa)} lagi")
        time.sleep(min(sisa, 15))
    kemajuan.lapor(pesan="")


# Whisper lokal

def siapkan_model(model, kemajuan):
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

    kemajuan.lapor(tahap="model", persen=0, pesan="")
    selesai = threading.Event()

    def pantau():
        while not selesai.wait(1):
            ukuran = [f.stat().st_size for f in
                      Path(HF_HUB_CACHE).glob(f"models--*faster-whisper-{model}/blobs/*.incomplete")]
            kemajuan.lapor(pesan=f"{max(ukuran, default=0) // 1_000_000} MB")

    pemantau = threading.Thread(target=pantau, daemon=True)
    pemantau.start()
    try:
        for _ in range(10):
            try:
                folder = Path(download_model(model))
                if (folder / "model.bin").exists():
                    return str(folder)
            except ValueError:
                raise Gagal(f"Model {model} tidak dikenal.")
            except Exception as salah:
                print(f"Unduhan model terputus: {type(salah).__name__}", file=sys.stderr)
            time.sleep(3)
        raise Gagal("Model suara gagal diunduh. Periksa internet, lalu coba lagi.")
    finally:
        selesai.set()
        pemantau.join()


def lewat_lokal(video, bahasa, model, kemajuan):
    from faster_whisper import WhisperModel

    berkas_model = siapkan_model(model, kemajuan)
    kemajuan.lapor(tahap="teks", persen=0, pesan="")
    whisper = WhisperModel(berkas_model, device="cpu", compute_type="int8")
    bagian, info = whisper.transcribe(str(video), language=bahasa, word_timestamps=True, vad_filter=True)
    kata = []
    for b in bagian:
        for w in b.words or []:
            if w.word.strip():
                kata.append({"teks": w.word.strip(), "awal": float(w.start), "akhir": float(w.end)})
        kemajuan.lapor(persen=min(100, round(b.end / info.duration * 100)))
    return kata
