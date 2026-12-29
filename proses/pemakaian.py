"""
Mencatat pemakaian Groq dan Gemini supaya sisa kuotanya bisa ditampilkan.

Kedua layanan tidak memberi tahu sisa kuota yang dibutuhkan, jadi angkanya
dihitung sendiri dari permintaan yang dikirim Cliper. Pemakaian kunci yang sama
di program lain tidak terlihat di sini.
"""
import json
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import tulis_json

FOLDER = Path(__file__).resolve().parent.parent / ".pakai"
JAM, HARI = 3600, 86400
# https://console.groq.com/docs/rate-limits untuk whisper-large-v3-turbo, dalam detik audio.
GROQ = (("Audio per jam", JAM, 1800), ("Audio per hari", HARI, 7200))
PASIFIK = ZoneInfo("America/Los_Angeles")  # kuota harian Gemini pulih tengah malam di zona ini


def _baca(nama, bawaan):
    try:
        return json.loads((FOLDER / nama).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return bawaan


def _ubah(kerja):
    # Catatan ini hanya pelengkap. Kegagalannya tidak boleh menghentikan pemrosesan video.
    try:
        d = _baca("riwayat.json", {"pakai": [], "habis": {}, "batas": {}})
        d["pakai"] = [p for p in d["pakai"] if time.time() - p[0] < 2 * HARI]
        kerja(d)
        FOLDER.mkdir(exist_ok=True)
        tulis_json(FOLDER / "riwayat.json", d)
    except OSError as salah:
        print(f"Pemakaian tidak tercatat: {salah}", flush=True)


def catat(layanan, jumlah=1):
    def kerja(d):
        d["pakai"].append([time.time(), layanan, jumlah])
        d["habis"].pop(layanan, None)
    _ubah(kerja)


def catat_habis(layanan, sampai, batas=None):
    def kerja(d):
        d["habis"][layanan] = sampai
        if batas:
            d["batas"][layanan] = batas
    _ubah(kerja)


def batas_dari_galat(teks):
    """Google kadang menyebut angka batasnya di pesan penolakan."""
    m = re.search(r'"quotaValue":\s*"?(\d+)', teks)
    return int(m[1]) if m else None


def tengah_malam(kini=None, geser=0):
    kini = datetime.fromtimestamp(time.time() if kini is None else kini, PASIFIK)
    hari = (kini + timedelta(days=geser)).date()
    return datetime(hari.year, hari.month, hari.day, tzinfo=PASIFIK).timestamp()


def atur_batas(model, batas):
    semua = _baca("batas.json", {})
    semua[model] = batas
    FOLDER.mkdir(exist_ok=True)
    tulis_json(FOLDER / "batas.json", semua)


def ringkas(model_gemini):
    d, atur, kini = _baca("riwayat.json", {"pakai": [], "habis": {}, "batas": {}}), _baca("batas.json", {}), time.time()

    def baris(layanan, kunci, nama, sejak, batas, satuan, pulih):
        isi = [p for p in d["pakai"] if p[1] == kunci and p[0] > sejak]
        habis = d["habis"].get(kunci, 0)
        return {"layanan": layanan, "kunci": kunci, "nama": nama, "satuan": satuan, "batas": batas,
                "terpakai": sum(p[2] for p in isi), "pulih": pulih(isi), "habis": habis if habis > kini else None}

    hasil = [baris("Groq", "groq", nama, kini - lama, batas, "detik",
                   lambda isi, lama=lama: min(p[0] for p in isi) + lama if isi else None)
             for nama, lama, batas in GROQ]
    for m in model_gemini:
        batas = atur.get(m) or d["batas"].get(m)
        hasil.append(baris("Gemini", m, m, tengah_malam(kini), batas, "permintaan",
                           lambda isi: tengah_malam(kini, 1) if isi else None))
    return hasil
