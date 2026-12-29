# Peta recon: OpenShorts (web)

Lingkup, ditentukan pengguna: Clip Generator, editor klip, posting dan jadwal, YouTube Studio, AI Shorts. Dikerjakan satu per satu dengan urutan itu.
Untuk: aplikasi milik pengguna bernama Cliper. Saat ini hanya dipakai sendiri.
Tanggal: 2026-12-29

Halaman setelah login tidak dibuka, jadi isinya disimpulkan dari README dan gambar resmi.

## Sumber

| # | sumber | URL | catatan |
| --- | --- | --- | --- |
| 1 | README | https://github.com/mutonby/openshorts | daftar fitur, alur teknis, batas |
| 2 | Lisensi | https://github.com/mutonby/openshorts/blob/main/LICENSE | MIT; folder `cloud/` berlisensi komersial terpisah |
| 3 | Aplikasi, mode pratinjau | https://www.openshorts.app/#app | S01 dilihat langsung |
| 4 | Halaman depan | https://www.openshorts.app/ | alur dan janji produk |
| 5 | Harga | https://www.openshorts.app/pricing | pembagian fitur per paket |
| 6 | Gambar kartu klip | https://github.com/mutonby/openshorts/blob/main/dashboard/public/screens/app-clipcard.webp | S03 |
| 7 | Gambar editor | https://github.com/mutonby/openshorts/blob/main/dashboard/public/screens/app-editor.webp | S04 |

| 8 | Kode sumber di luar `cloud/` | commit 7bfd522, disalin ke `../openshorts-ref` | berlisensi MIT, dibaca atas izin pengguna |

Batas video pertama paket gratis tidak konsisten: README menulis 60 menit, situsnya 30 menit.

## Alur inti

Satu video panjang masuk, beberapa klip 9:16 bersubtitle keluar, siap diposting.

## Layar

| ID | layar | cara mencapai | tujuan | komponen utama | keadaan terlihat |
| --- | --- | --- | --- | --- | --- |
| S01 | Clip generator | `#app` | memasukkan video | tab unggah/tautan, area seret, pilihan 9:16, 1:1, 16:9, opsi lanjutan, centang hak konten, tombol proses | kosong, tombol nonaktif, belum login |
| S02 | Proses berjalan | setelah S01 | memantau pekerjaan | tahap dan kemajuan | tidak terlihat (dugaan) |
| S03 | Daftar klip | setelah S02 | menilai dan memakai klip | pemutar, skor, judul, caption per platform, tombol edit, bingkai, subtitle, hook, suara, posting, unduh | terisi |
| S04 | Editor klip | S03, edit clip | mengubah potongan | monitor sumber dan hasil, naskah per kata, segmen, pilihan bingkai, render ulang | terisi |
| S05 | Posting | S03, post | memposting atau menjadwalkan | pilihan akun, waktu | tidak terlihat (dari README) |
| S07 | YouTube Studio | menu | thumbnail, judul, deskripsi | unggah video, 10 judul, obrolan perbaikan, thumbnail, bab | tidak terlihat (dari README dan kode) |
| S08 | AI Shorts | menu | video promosi dengan aktor AI | deskripsi produk, naskah, aktor, suara, hasil | tidak terlihat (dari README dan kode) |
| S06 | Pengaturan | menu settings | menyimpan kunci API | isian kunci | tidak terlihat (dari README) |

## Alur

```
F01 Membuat klip
    S01 -> S02 -> S03
    klik: 4 (area unggah, pilih file, centang hak, proses)
    kasus tepi: video tanpa ucapan, unggahan putus, video terlalu pendek, proses gagal

F02 Memperbaiki potongan
    S03 -> S04 -> S03
    klik: 4 (edit, kata awal, kata akhir, render ulang)
    kasus tepi: batas terbalik, render gagal, klip lama harus tetap ada

F03 Menjadwalkan
    S03 -> S05
    kasus tepi: akun terputus, posting gagal, terkirim dua kali

F04 Mengunduh
    S03, klik: 1
```

```
F05 YouTube Studio
    S07: unggah -> pilih judul -> pilih thumbnail -> salin deskripsi

F06 AI Shorts
    S08: isi produk -> pilih naskah -> pilih aktor -> pilih suara -> buat -> hasil
    kasus tepi: layanan berbayar gagal di tengah jalan, biaya tidak boleh terulang
```

## Komponen

| komponen | varian | keadaan | dipakai di |
| --- | --- | --- | --- |
| Tombol | utama, garis, teks | biasa, nonaktif, memuat | semua |
| Area unggah | file, tautan | kosong, diseret, mengunggah, gagal | S01 |
| Pilihan format | 9:16, 1:1, 16:9 | dipilih, tidak | S01 |
| Kemajuan | persen, tanpa angka | berjalan, gagal, batal | S02 |
| Kartu klip | - | memuat, siap, gagal | S03 |
| Naskah per kata | - | dalam klip, di luar, dipilih | S04 |

## Model data (kesimpulan)

```
Video      nama, durasi, ukuran, naskah per kata     bukti: S01, S04    keyakinan: tinggi
Pekerjaan  video, pilihan, tahap, kemajuan, status   bukti: README API  keyakinan: tinggi
Klip       video, segmen, judul, caption, skor, file bukti: S03, S04    keyakinan: tinggi
Akun       platform, nama                            bukti: README      keyakinan: sedang
Jadwal     klip, akun, waktu, status, views          bukti: README      keyakinan: sedang
```

Hubungan: Video 1-n Pekerjaan, Video 1-n Klip, Klip 1-n Jadwal, Akun 1-n Jadwal.

## Matriks fitur

Lihat `features.csv`.

## Di luar lingkup

- Nama, logo, warna, teks, dan gambar OpenShorts. Cliper tetap memakai desainnya sendiri.
- Folder `cloud/` milik OpenShorts, karena lisensinya terpisah. Folder ini tidak ada di `../openshorts-ref`. Saat pengambilan pertama sempat ikut terunduh karena kesalahan pola, lalu dikeluarkan; hanya nama file dan jumlah barisnya yang terlihat.
- `ultralytics` (YOLO), karena lisensinya AGPL-3.0, bukan MIT. Wajah dideteksi dengan MediaPipe saja.
- Proxy dan cookie akun untuk menembus pemeriksaan bot YouTube.
- Langganan, kuota, dan tanda air: penggunanya hanya satu.
- Galeri publik, MCP, Autopilot: tidak diminta.

## Ukuran

8 layar, 6 alur, 5 entitas (belum termasuk S07 dan S08). Bagian sulit: unggah file besar, proses GPU di latar belakang, editor per kata, posting ke platform. Ukuran: L untuk semua fitur, M untuk fitur 1 saja.
