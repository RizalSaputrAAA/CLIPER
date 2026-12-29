# Arsitektur: Cliper tanpa GPU

Membangun ulang fitur OpenShorts di atas kode Cliper yang sudah ada. Diperbarui 29 Desember 2026: Modal tidak jadi dipakai. Disetujui pengguna 29 Desember 2026. Lihat `recon.md` dan `features.csv`.

## Susunan

| lapisan | pilihan | alasan |
| --- | --- | --- |
| web | HTML, JavaScript, Tailwind yang sekarang | sudah jalan dan desainnya sudah disetujui |
| server | `server.py` (FastAPI) di laptop | sudah ada |
| transkripsi | Groq API, `whisper-large-v3-turbo`, waktu per kata | bagian terberat pindah dari laptop |
| pemilih momen | Gemini API, aturan lama sebagai cadangan | tanpa Gemini pun klip tetap jadi |
| pelacak wajah | MediaPipe FaceDetector di CPU, 3 frame per detik | ringan dan sudah terpasang; YOLO dihindari karena AGPL |
| potong, subtitle, 9:16 | FFmpeg di laptop | sesuai permintaan pengguna |
| data fitur 1 | file JSON di folder hasil | sama seperti sekarang |
| halaman online | Vercel, proyek `cliper` | hanya menampilkan klip yang sudah diunggah |

```
Browser -> server.py -> proses terpisah (satu video dalam satu waktu)
                          1. FFmpeg    video -> audio kecil
                          2. Groq      audio -> kata dan waktunya
                          3. Gemini    transkrip -> momen, judul, hook
                          4. MediaPipe posisi wajah, hanya di momen terpilih
                          5. FFmpeg    klip 9:16 bersubtitle
```

Yang keluar dari laptop hanya audio (ke Groq) dan transkrip (ke Gemini). Videonya tidak dikirim.

### Akibat memakai laptop

- Laptop harus menyala dan `jalankan.bat` terbuka saat memproses.
- Cliper dibuka di `http://127.0.0.1:8765` pada laptop itu. Alamat Vercel tidak bisa memproses video.
- Membuka Cliper dari HP perlu terowongan dan kode rahasia. Ini tidak termasuk fitur 1.

## Proses video yang terpisah

`server.py` tidak memuat kode video. Ia hanya menulis permintaan, menjalankan program proses, dan membaca kemajuannya.

```
server.py            API web, menjalankan satu pekerjaan
main.py              pintu masuk: membaca pekerjaan.json, menjalankan tahap berurutan
proses/audio.py      ambil, kompres, dan pecah audio
proses/transkrip.py  Groq; Whisper lokal sebagai pilihan
proses/momen.py      Gemini; aturan lama sebagai cadangan
proses/wajah.py      posisi wajah dan gerak bingkai
proses/render.py     subtitle dan FFmpeg
```

Kesepakatan antara server dan proses hanya berupa file:

- masukan: file video dan `pekerjaan.json` (jumlah klip, bahasa, mode)
- kemajuan: `kemajuan.json`, di `video/.kerja/` bersama `pekerjaan.json` (tahap, persen, pesan)
- hasil: `daftar_klip.json`, `transkrip.json`, `klip_N.mp4`

Untuk pindah ke GPU nanti, yang diganti hanya cara `server.py` menjalankan program itu dan bagian yang memakai GPU: enkoder di `render.py`, atau Whisper lokal di `transkrip.py`. Web dan format hasil tidak berubah.

## Rincian tiap tahap

### 1. Audio dan Groq

- Audio dijadikan mono 16 kHz, Ogg Opus 32 kbps. Diukur pada `video.mkv` (10 menit): 2,4 MB dan 10 detik. FLAC untuk video yang sama 23 MB, jadi tidak dipakai.
- Batas 25 MB per file. Dengan Opus itu sekitar 100 menit.
- Audio juga dipecah tiap sekitar 10 menit, walaupun belum 25 MB, supaya kegagalan hanya mengulang satu bagian dan kuota per jam tidak habis oleh satu kiriman.
- Pemotongan dilakukan di bagian hening. Bila tidak ada, bagian dibuat bertumpang 5 detik dan kata ganda dibuang. Ukuran setiap bagian diperiksa sebelum dikirim.
- Waktu kata dari setiap bagian digeser sesuai posisi awal bagiannya.
- Permintaan memakai `response_format=verbose_json` dan `timestamp_granularities[]=word`.
- Whisper turbo bisa mengembalikan kata tanpa tanda baca, padahal `susun_kalimat` memakainya. Ini diperiksa dengan jawaban asli pertama; tanda baca diambil dari teks lengkap bila perlu.
- Hasil tiap bagian disimpan, jadi proses yang terhenti tidak mengirim ulang dari awal.

### 2. Gemini

- Yang dikirim: kalimat bernomor beserta waktunya. Yang diminta: JSON berisi nomor kalimat awal dan akhir, judul, hook, dan alasan.
- Gemini memilih nomor kalimat, bukan menulis waktu sendiri, supaya potongan selalu jatuh di batas kalimat.
- Jawaban diperiksa: nomor ada, durasi sesuai, tidak bertumpuk. Kekurangannya diisi aturan lama.
- Model awal `gemini-3.8-flash`, lalu `gemini-3.5-flash-lite` bila penuh. Keduanya dicoba bergantian selama sekitar 5 menit sebelum memakai aturan lama. Bisa diganti lewat pengaturan. Satu video umumnya satu permintaan.
- Bila kunci kosong, kuota habis, atau jawaban rusak, dipakai aturan lama dan web memberi tahu.

### 3. Wajah

- Hanya momen terpilih yang diperiksa, bukan seluruh video.
- FFmpeg mengambil 3 frame per detik dengan lebar 480 piksel. Posisi di antaranya dihitung dan dihaluskan.
- Bingkai diam selama wajah masih di area tengah, lalu bergeser pelan. Saat adegan berganti, bingkai langsung pindah.
- Bila wajah tidak ditemukan, dipakai mode blur.
- Bila ada beberapa wajah, dipilih yang terbesar dan paling konsisten. Mendeteksi siapa yang berbicara tidak termasuk.
- Kode OpenShorts memakai `mp.solutions`, yang tidak ada di MediaPipe 1.0.1 pada laptop ini. Yang diambil hanya logika kameranya. Detektor ditulis dengan API baru dan perlu mengunduh satu file model kecil dari Google.

### 4. FFmpeg

- Klip dirender satu per satu.
- Enkoder `h264_qsv` memakai chip grafis Intel yang sudah ada di laptop. Bila gagal, kembali ke `libx264`.
- Diukur untuk klip 10 detik, dipotong ke 1080x1920 tanpa subtitle: `h264_qsv` 5,0 detik, `libx264` 11,5 detik.

Diukur untuk `video.mkv` (10 menit) dengan Groq dan Gemini asli: 3 klip dalam 4 menit. Cara lama sekitar 13 menit.

## API

Server hanya bisa dibuka dari laptop ini, jadi belum memakai kode rahasia. Pemeriksaan asal permintaan yang sudah ada dipertahankan.

| metode dan jalur | tugas | keadaan | alur |
| --- | --- | --- | --- |
| GET /api/video | daftar video | ada | F01 |
| PUT /api/video/{nama} | unggah video | ada | F01 |
| GET /api/proses | kemajuan | diubah: membaca `kemajuan.json` | F01 |
| POST /api/proses | mulai proses dari `video` atau `tautan`, salah satu | diubah: tautan diunduh lalu langsung diproses | F01 |
| POST /api/proses/batal | batalkan | ada | F01 |
| POST /api/judul | ganti atau buat ulang judul klip | baru | F02 |
| GET /api/hasil, /api/hasil/{nama} | klip dan naskah | diubah: tambah hook | F01, F04 |
| GET /hasil/{nama}/{berkas} | putar atau unduh klip | diubah: tambah unduh | F04 |

Jalur untuk editor, akun, dan jadwal dirinci saat fiturnya dikerjakan.

## Posting (fitur 2)

Keputusan pengguna: klip ditinjau dan disetujui dulu, baru dikirim. Dimulai dari YouTube Shorts lewat API resmi, tanpa Upload-Post.

- `posting/youtube.py`: menghubungkan akun (OAuth, aplikasi Desktop) dan mengunggah bertahap. `posting/antrean.py`: antrean di `video/.posting/`.
- Video diunggah saat disetujui dengan `publishAt`, sehingga YouTube yang menayangkannya dan laptop boleh mati. Jadwal kurang dari 10 menit langsung publik.
- Sebelum mengirim atau melanjutkan, Cliper bertanya ke YouTube sampai mana unggahannya, supaya tidak ada video ganda.
- Izin yang diminta hanya mengunggah dan membaca. Membatalkan video yang sudah terkirim dilakukan di YouTube Studio.
- Izin akun disimpan di `.akun/`, di luar Git.
- Status aplikasi di Google Cloud harus "In production". Dalam status "Testing", izin berakhir setelah 7 hari.

| metode dan jalur | tugas |
| --- | --- |
| GET /api/posting | akun dan antrean |
| POST /api/youtube/hubungkan, GET /api/youtube/kembali | menghubungkan akun |
| DELETE /api/youtube/{kanal} | memutuskan akun |
| POST /api/posting | mengirim klip yang disetujui |
| POST /api/posting/{id}/ulang, DELETE /api/posting/{id} | mengulang, menghapus dari daftar |

## Judul klip

- Judul (tulisan di video) ditulis Gemini bersama pilihan momen, dalam satu permintaan. Aturannya di `momen.py`: 4 sampai 8 kata, maksimal 50 huruf, tidak terpotong, tidak kembar, dan angkanya harus disebut di klip.
- Judul yang tidak memenuhi aturan diminta diperbaiki satu kali. Kalau tetap gagal, judul dikosongkan dan web menampilkan "Judul perlu diisi". Potongan ucapan tidak pernah dipakai sebagai judul.
- Setiap klip punya `dasar_N.mp4`, yaitu klip tanpa judul. `judul.py` memakainya untuk mengganti judul tanpa video asli. Klip lama yang belum punya dasar memerlukan video aslinya sekali.
- `POST /api/judul` menerima judul dari pengguna atau meminta judul baru. Klip yang ada di antrean posting ditolak kecuali pengguna menyetujui.

## Kuota

Halaman Kuota menampilkan bar pemakaian Groq dan Gemini. Groq tidak mengirim sisa menit audio dan Gemini tidak mengirim batas maupun sisa, jadi `proses/pemakaian.py` menghitung sendiri dan menyimpannya di `.pakai/`. Batas Groq diambil dari dokumentasinya. Batas Gemini diisi pengguna dari AI Studio, atau terisi sendiri bila Google menyebutnya saat menolak. Perhitungan Groq memakai jendela bergulir, dan ini perkiraan karena cara pemulihannya tidak dijelaskan.

## Skema

`schema.sql` berisi 5 tabel dan belum dijalankan di mana pun. Fitur 1 tidak memakai database. Perlu tidaknya Supabase diputuskan di fitur 2.

## Bagian yang rawan

- **Kuota Groq.** Halaman resminya mencantumkan 1.800 detik audio per jam dan 7.200 detik per hari untuk model ini, yaitu 30 menit per jam dan 2 jam per hari. Halaman itu menyebutnya batas paket Developer dan tidak mencantumkan angka paket gratis. Batas akun dilihat di https://console.groq.com/settings/limits. Bila kuota habis, proses menunggu sesuai jawaban Groq dan web menampilkannya.
- **Kuota Gemini.** Batas paket gratis `gemini-3.8-flash` belum pasti; pengguna lain melaporkan 20 permintaan per hari.
- **Privasi.** Pada paket gratis Gemini, isi yang dikirim dipakai Google untuk mengembangkan produknya. Jangan memproses video rahasia.
- **RAM 8 GB.** Satu video dalam satu waktu, klip satu per satu, frame dibaca bertahap, dan Whisper lokal tidak dimuat bila Groq dipakai.
- **Pekerjaan kedua.** Ditolak dengan pesan bahwa masih ada video yang diproses, seperti sekarang.
- **Internet putus.** Diulang beberapa kali, lalu berhenti dengan pesan jelas. Bagian yang selesai tidak hilang.
- **Tautan YouTube.** Dicoba sekali secara biasa. Bila ditolak, pengguna diminta mengunggah file. Tidak memakai proxy atau cookie akun.
- **Memproses ulang video yang sama.** Hasilnya masuk ke folder baru, misalnya `hasil_video (2)`. Klip lama tidak ditimpa dan transkripnya dipakai lagi.
- **Hak cipta.** Klip bisa berisi video orang lain.

## Kode yang dipakai dari OpenShorts

Hanya dari luar `cloud/`, dengan teks lisensi MIT disimpan di repo Cliper:

- logika `SmoothedCameraman` dan `SpeakerTracker` di `main.py`, ditulis ulang di `proses/wajah.py`
- kolom kiriman per platform di `social_platforms.py` (fitur 2)

Nama, logo, teks, dan tampilan OpenShorts tidak dipakai. Setiap pustaka baru diperiksa lisensinya sebelum dipasang.

## Kunci API

Disimpan di `.env`, yang sudah masuk `.gitignore`. Kunci bernama sama di pengaturan Windows sengaja diabaikan karena bisa milik proyek lain. Hanya dibaca program proses, tidak pernah dikirim ke browser atau ditulis di log.

| fitur | akun | biaya |
| --- | --- | --- |
| 1 | Groq (`GROQ_API_KEY`) | ada paket gratis; harga berbayar $0,04 per jam audio |
| 1 | Gemini (`GEMINI_API_KEY`) | ada paket gratis |
| 2 | Google Cloud, YouTube Data API v3 (`YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`) | gratis, 100 unggahan per hari |
| 2 | Upload-Post, hanya bila TikTok dibutuhkan | gratis 10 kiriman per bulan tanpa TikTok; Basic $24 per bulan |
| 4 | Gemini | gambar AI kemungkinan berbayar, diperiksa saat fitur dikerjakan |
| 5 | fal.ai, ElevenLabs | sekitar $0,65 sampai $2 per video menurut OpenShorts |

## Urutan pembuatan

Berhenti dan menunggu persetujuan pengguna setelah setiap fitur.

1. **Clip Generator** (S01, S02, S03, sebagian S06)
   1. Pisahkan proses video dari server, hasil tetap sama
   2. Transkripsi dengan Groq
   3. Pemilih momen, judul, dan hook dengan Gemini
   4. Bingkai mengikuti wajah dan enkoder Intel
   5. Tautan YouTube, dengan unggah file sebagai cadangan
   6. Uji dengan `video.mkv`, lalu laporkan waktu dan hasilnya
2. **Posting dan jadwal** (S05). Didahulukan karena menjadi inti permintaan. YouTube Shorts dulu, lalu IG Reels, lalu TikTok.
3. **Editor klip** (S04)
4. **YouTube Studio** (S07)
5. **AI Shorts** (S08)
