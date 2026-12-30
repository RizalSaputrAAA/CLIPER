"""
Menyiapkan web untuk dilihat orang lain di Vercel: halaman dan klip saja.

Cara pakai: python terbitkan.py               klip dari hasil terbaru
            python terbitkan.py hasil_a ...   klip dari folder hasil tertentu
Lalu      : vercel deploy --prod --yes --project cliper   (dari folder .terbit)

Klip dibuat ulang lebih kecil karena paket gratis Vercel membatasi ukuran unggahan.
"""
import json
import shutil
import sys
from pathlib import Path

from proses import ffmpeg

AKAR = Path(__file__).resolve().parent
TUJUAN = AKAR / ".terbit"
BATAS = 95_000_000


def main():
    video = AKAR / "video"
    if sys.argv[1:]:
        hasil = [video / nama for nama in sys.argv[1:]]
    else:
        hasil = [max((f.parent for f in video.glob("hasil_*/daftar_klip.json")),
                     key=lambda f: (f / "daftar_klip.json").stat().st_mtime)]
    shutil.rmtree(TUJUAN, ignore_errors=True)
    shutil.copytree(AKAR / "web", TUJUAN)
    semua = []
    for n, f in enumerate(hasil, 1):
        folder = TUJUAN / "tayang" / f"video-{n}"
        folder.mkdir(parents=True)
        daftar = json.loads((f / "daftar_klip.json").read_text(encoding="utf-8"))
        for d in daftar:
            p = ffmpeg("-i", f / d["file"], "-vf", "scale=720:-2", "-c:v", "libx264", "-preset", "veryfast",
                       "-crf", 25, "-maxrate", "1300k", "-bufsize", "2600k", "-c:a", "aac", "-b:a", "96k",
                       "-movflags", "+faststart", folder / d["file"])
            if p.returncode:
                sys.exit(f"{d['file']} gagal dibuat: {p.stderr[-300:]}")
            print(d["file"], d["judul"], flush=True)
        semua.append({"nama": f.name.removeprefix("hasil_"), "folder": folder.name, "daftar": daftar,
                      "kata": json.loads((f / "transkrip.json").read_text(encoding="utf-8")),
                      "versi": (f / "daftar_klip.json").stat().st_mtime_ns // 1_000_000})
    (TUJUAN / "tayang" / "daftar.json").write_text(json.dumps(semua, ensure_ascii=False), encoding="utf-8")
    # Hanya untuk orang yang diberi alamatnya, bukan untuk mesin pencari.
    (TUJUAN / "vercel.json").write_text(json.dumps({"headers": [
        {"source": "/(.*)", "headers": [{"key": "X-Robots-Tag", "value": "noindex, nofollow"}]}]}), encoding="utf-8")
    ukuran = sum(x.stat().st_size for x in TUJUAN.rglob("*") if x.is_file())
    print(f"Siap di {TUJUAN}, {ukuran / 1e6:.0f} MB")
    if ukuran > BATAS:
        sys.exit("Terlalu besar untuk Vercel gratis. Pilih lebih sedikit folder hasil.")


if __name__ == "__main__":
    main()
