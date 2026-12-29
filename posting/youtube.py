"""
YouTube lewat API resmi: menghubungkan akun dan mengunggah video.

Kunci aplikasi dibaca dari .env. Izin akun disimpan di folder .akun, yang tidak
pernah masuk Git dan tidak bisa dibuka dari web.
"""
import base64
import hashlib
import json
import secrets
import threading
import time
from pathlib import Path
from urllib.parse import urlencode

import requests
from dotenv import dotenv_values

from proses import tulis_json

MASUK = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
CABUT = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/youtube/v3"
UNGGAH = "https://www.googleapis.com/upload/youtube/v3/videos"
# Mengunggah, dan membaca nama kanal. Sengaja tanpa izin mengubah atau menghapus video.
IZIN = ("https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly")
POTONGAN = 4 * 1024 * 1024  # harus kelipatan 256 KB


class Gagal(Exception):
    """Tidak akan berhasil bila diulang begitu saja. Pesannya layak dibaca pengguna."""


class Sementara(Exception):
    """Gangguan jaringan atau server, layak diulang."""


class SesiHabis(Exception):
    """Unggahan harus dimulai lagi. Belum ada video yang jadi."""


class YouTube:
    def __init__(self, env, folder):
        self.env, self.folder = Path(env), Path(folder)
        self.kunci = threading.Lock()
        self.menunggu = {}  # state ke (verifier, alamat kembali, waktu)
        self.akses = {}     # id kanal ke (token, habis)

    # Akun

    def aplikasi(self):
        atur = dotenv_values(self.env)
        return ((atur.get("YOUTUBE_CLIENT_ID") or "").strip(), (atur.get("YOUTUBE_CLIENT_SECRET") or "").strip())

    def siap(self):
        return all(self.aplikasi())

    def _berkas(self):
        return self.folder / "youtube.json"

    def _baca(self):
        try:
            return json.loads(self._berkas().read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}

    def _simpan(self, isi):
        self.folder.mkdir(exist_ok=True)
        tulis_json(self._berkas(), isi)

    def akun(self):
        return [{"id": i, "nama": a["nama"], "putus": a.get("putus", False)} for i, a in self._baca().items()]

    def mulai_hubungkan(self, kembali):
        if not self.siap():
            raise Gagal("YOUTUBE_CLIENT_ID dan YOUTUBE_CLIENT_SECRET di file .env masih kosong.")
        state, rahasia = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
        with self.kunci:
            kini = time.time()
            self.menunggu = {s: m for s, m in self.menunggu.items() if kini - m[2] < 900}
            self.menunggu[state] = (rahasia, kembali, kini)
        sidik = base64.urlsafe_b64encode(hashlib.sha256(rahasia.encode()).digest()).rstrip(b"=").decode()
        return MASUK + "?" + urlencode({
            "client_id": self.aplikasi()[0], "redirect_uri": kembali, "response_type": "code",
            "scope": " ".join(IZIN), "state": state, "code_challenge": sidik, "code_challenge_method": "S256",
            "access_type": "offline", "prompt": "consent select_account"})

    def selesai_hubungkan(self, state, kode):
        with self.kunci:
            catatan = self.menunggu.pop(state, None)
        if not catatan or time.time() - catatan[2] > 900:
            raise Gagal("Permintaan sudah kedaluwarsa. Hubungkan lagi dari Cliper.")
        nomor, rahasia = self.aplikasi()
        r = _minta("POST", TOKEN, data={
            "client_id": nomor, "client_secret": rahasia, "code": kode, "code_verifier": catatan[0],
            "grant_type": "authorization_code", "redirect_uri": catatan[1]})
        if r.status_code != 200:
            raise Gagal(f"Google menolak sambungan ({_alasan(r)}). Periksa kunci YouTube di file .env.")
        d = r.json()
        if not set(IZIN) <= set(d.get("scope", "").split()) or not d.get("refresh_token"):
            raise Gagal("Izinnya belum lengkap. Hubungkan lagi dan centang semua izin yang diminta.")
        r = _minta("GET", f"{API}/channels", params={"part": "snippet", "mine": "true"},
                   headers={"Authorization": f"Bearer {d['access_token']}"})
        if r.status_code != 200:
            raise Gagal(f"Kanal YouTube tidak bisa dibaca ({_alasan(r)}).")
        kanal = r.json().get("items")
        if not kanal:
            raise Gagal("Akun Google ini belum punya kanal YouTube. Buat kanalnya dulu.")
        nomor, nama = kanal[0]["id"], kanal[0]["snippet"]["title"]
        with self.kunci:
            semua = self._baca()
            semua[nomor] = {"nama": nama, "refresh_token": d["refresh_token"]}
            self._simpan(semua)
            self.akses[nomor] = (d["access_token"], time.time() + d.get("expires_in", 3600))
        return nama

    def putuskan(self, kanal):
        with self.kunci:
            semua = self._baca()
            akun = semua.pop(kanal, None)
            self._simpan(semua)
            self.akses.pop(kanal, None)
        if akun:
            try:
                _minta("POST", CABUT, data={"token": akun["refresh_token"]})
            except Sementara:
                pass  # izinnya sudah terhapus dari laptop ini

    def _token(self, kanal):
        with self.kunci:
            akses = self.akses.get(kanal)
            akun = self._baca().get(kanal)
        if not akun:
            raise Gagal("Akun YouTube ini sudah tidak terhubung.")
        if akses and akses[1] - time.time() > 120:
            return akses[0]
        nomor, rahasia = self.aplikasi()
        r = _minta("POST", TOKEN, data={"client_id": nomor, "client_secret": rahasia,
                                        "refresh_token": akun["refresh_token"], "grant_type": "refresh_token"})
        if r.status_code != 200:
            if _alasan(r) == "invalid_grant":
                with self.kunci:
                    semua = self._baca()
                    if kanal in semua:
                        semua[kanal]["putus"] = True
                        self._simpan(semua)
                raise Gagal("Izin YouTube sudah berakhir. Hubungkan akunnya lagi, lalu coba lagi.")
            raise Gagal(f"Google menolak sambungan ({_alasan(r)}). Periksa kunci YouTube di file .env.")
        d = r.json()
        with self.kunci:
            self.akses[kanal] = (d["access_token"], time.time() + d.get("expires_in", 3600))
        return d["access_token"]

    # Unggah

    def buka_sesi(self, kanal, ukuran, judul, deskripsi, tayang):
        """tayang: waktu UTC, atau None untuk langsung publik. Belum ada video yang jadi di tahap ini."""
        status = {"privacyStatus": "public", "selfDeclaredMadeForKids": False}
        if tayang:
            status.update(privacyStatus="private", publishAt=tayang)
        r = _minta("POST", UNGGAH, params={"uploadType": "resumable", "part": "snippet,status"},
                   headers={"Authorization": f"Bearer {self._token(kanal)}",
                            "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(ukuran)},
                   json={"snippet": {"title": judul, "description": deskripsi, "categoryId": "22"}, "status": status})
        if r.status_code != 200 or not r.headers.get("Location"):
            raise Gagal(_jelaskan(r))
        return r.headers["Location"]

    def kirim(self, kanal, sesi, berkas, maju=lambda persen: None):
        """Mengirim atau melanjutkan unggahan. Mengembalikan id video.
        Selalu bertanya dulu sampai mana, supaya video yang sudah jadi tidak terkirim dua kali."""
        ukuran = berkas.stat().st_size
        r = self._put(kanal, sesi, b"", f"bytes */{ukuran}")
        with berkas.open("rb") as f:
            while r.status_code == 308:
                sampai = r.headers.get("Range")
                mulai = int(sampai.rsplit("-", 1)[1]) + 1 if sampai else 0
                maju(int(mulai / ukuran * 100))
                f.seek(mulai)
                isi = f.read(POTONGAN)
                if not isi:
                    raise Sementara("Unggahan belum lengkap.")
                r = self._put(kanal, sesi, isi, f"bytes {mulai}-{mulai + len(isi) - 1}/{ukuran}")
        if r.status_code in (200, 201):
            return r.json()["id"]
        if r.status_code in (404, 410):
            raise SesiHabis
        raise Gagal(_jelaskan(r))

    def _put(self, kanal, sesi, isi, rentang):
        return _minta("PUT", sesi, data=isi, allow_redirects=False, headers={
            "Authorization": f"Bearer {self._token(kanal)}", "Content-Range": rentang,
            "Content-Length": str(len(isi))})


def _minta(cara, alamat, **isi):
    try:
        r = requests.request(cara, alamat, timeout=(15, 180), **isi)
    except requests.RequestException:
        raise Sementara("Google tidak bisa dihubungi.")
    if r.status_code >= 500:
        raise Sementara("Server Google sedang bermasalah.")
    return r


def _alasan(r):
    try:
        galat = r.json()["error"]
        return galat if isinstance(galat, str) else galat["errors"][0]["reason"]
    except (ValueError, KeyError, IndexError, TypeError):
        return str(r.status_code)


def _jelaskan(r):
    alasan = _alasan(r)
    return {
        "quotaExceeded": "Kuota unggah YouTube hari ini habis. Coba lagi besok.",
        "rateLimitExceeded": "Kuota unggah YouTube sedang habis. Coba lagi nanti.",
        "uploadLimitExceeded": "Kanal ini sudah mencapai batas unggahan. Coba lagi besok.",
        "youtubeSignupRequired": "Akun Google ini belum punya kanal YouTube.",
        "accessNotConfigured": "YouTube Data API v3 belum diaktifkan di proyek Google Cloud.",
        "invalidTitle": "YouTube menolak judulnya. Ubah caption, lalu kirim lagi.",
        "invalidPublishAt": "YouTube menolak waktu tayangnya. Pilih waktu lain.",
    }.get(alasan, f"YouTube menolak unggahan ({alasan}).")
