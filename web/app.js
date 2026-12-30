"use strict";

const KUNCI = "cliper-v1";
const $ = (s) => document.querySelector(s);

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const idBaru = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
const angka = (n) => Number(n).toLocaleString("id-ID");
const jam = (d) => {
  const t = Math.round(d), j = Math.floor(t / 3600);
  const sisa = `${String(Math.floor(t / 60) % 60).padStart(j ? 2 : 1, "0")}:${String(t % 60).padStart(2, "0")}`;
  return j ? `${j}:${sisa}` : sisa;
};
const lokal = (d) => new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
const hariKe = (n, pukul) => {
  const d = new Date();
  d.setDate(d.getDate() + n);
  d.setHours(pukul, 0, 0, 0);
  return lokal(d);
};

const kosongkan = () => ({ sumber: [], klip: [], akun: [], jadwal: [] });

function muat() {
  try {
    const d = JSON.parse(localStorage.getItem(KUNCI));
    // Versi lama menyimpan data contoh. Data itu dibuang.
    if (d && !d.contoh && Array.isArray(d.klip) && Array.isArray(d.sumber)) return d;
  } catch { /* data rusak: mulai dari kosong */ }
  return kosongkan();
}

let S = muat();
let sumberAktif = S.sumber[0]?.id;
let klipAktif = S.klip.find((k) => k.sumberId === sumberAktif)?.id;
let pakaiServer = false; // benar bila halaman dibuka lewat server.py
let hanyaLihat = false; // benar di web online: klip bisa ditonton, tetapi tidak diproses atau dijadwalkan
let memuat = location.protocol.startsWith("http");
const berkasVideo = new Map(); // id klip ke alamat video, hanya hidup selama halaman terbuka

function simpan() {
  try {
    localStorage.setItem(KUNCI, JSON.stringify(S));
  } catch {
    pesan("Perubahan tidak tersimpan. Penyimpanan browser penuh atau diblokir.");
  }
}

let tundaPesan;
function pesan(teks) {
  $("#pesan").textContent = teks;
  // Dipasang ulang sebagai popover supaya tampil di atas dialog yang sedang terbuka.
  if ($("#pesan").matches(":popover-open")) $("#pesan").hidePopover();
  $("#pesan").showPopover();
  $("#pesan").style.opacity = 1;
  clearTimeout(tundaPesan);
  tundaPesan = setTimeout(() => { $("#pesan").style.opacity = 0; }, 4500);
}

const cariKlip = (id) => S.klip.find((k) => k.id === id);
const cariAkun = (id) => S.akun.find((a) => a.id === id);
const namaStatus = { baru: "Belum ditinjau", setuju: "Disetujui", tolak: "Ditolak" };

const ikon = (nama) => `<span class="ikon" aria-hidden="true">${nama}</span>`;
const singkat = (w) => new Date(w).toLocaleString("id-ID", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const terjadwal = (k) => S.jadwal.some((j) => j.klipId === k.id && j.status === "antre");

// Nomor video YouTube di ujung nama file berguna untuk program, bukan untuk dibaca.
const namaTampil = (nama) => nama.replace(/ \[[\w-]{11}\](?= \(\d+\)$|$)/, "");

function labelStatus(k) {
  const j = S.jadwal.filter((x) => x.klipId === k.id);
  if (j.some((x) => x.kirim === "gagal")) return `<span class="label-status border border-current">${ikon("error")}Gagal dikirim</span>`;
  const tayang = j.filter((x) => x.status === "diposting").length;
  const antre = j.filter((x) => x.status === "antre").sort((a, b) => a.waktu.localeCompare(b.waktu));
  const [gambarIkon, teks, warna] = antre.length ? ["schedule", singkat(antre[0].waktu), "bg-secondary-container text-on-surface"]
    : tayang ? ["check_circle", `Tayang di ${tayang} akun`, "bg-tertiary-container text-on-tertiary-container"]
    : k.status === "setuju" ? ["check", namaStatus.setuju, "bg-surface-high text-on-surface"]
    : k.status === "tolak" ? ["close", namaStatus.tolak, "border border-current"]
    : ["visibility", namaStatus.baru, "bg-surface-high text-on-surface"];
  return `<span class="label-status ${warna}">${ikon(gambarIkon)}${teks}</span>`;
}

// Halaman klip

const jedaTerbuka = new Set();
let saringan = "semua";
const SARINGAN = {
  semua: ["Semua", () => true],
  baru: ["Belum ditinjau", (k) => k.status === "baru"],
  terjadwal: ["Terjadwal", terjadwal],
};

const paragraf = (p) => `<p class="px-4 leading-7 break-words text-on-surface-variant"><span class="mr-3 text-sm font-medium text-on-surface tabular-nums">${jam(p.awal)}</span>${esc(p.teks)}</p>`;

function barisKlip(k) {
  const judul = k.hook ?? k.judul;
  return `<li><button type="button" id="tanda-${esc(k.id)}" data-aksi="pilih" data-id="${esc(k.id)}" aria-pressed="${k.id === klipAktif}" class="baris-klip">
      <span class="block leading-6 font-semibold break-words ${k.status === "tolak" ? "line-through" : ""}">${judul ? esc(judul) : PERLU_DIISI}</span>
      <span class="mt-2 flex flex-wrap items-center justify-between gap-2"><span class="redup text-sm tabular-nums">${Math.round(k.durasi)} detik, mulai ${jam(k.mulai)}</span>${labelStatus(k)}</span>
    </button></li>`;
}

const kutipan = (k) => `<button type="button" id="kutipan-${esc(k.id)}" data-aksi="pilih" data-id="${esc(k.id)}" aria-pressed="${k.id === klipAktif}" class="kutipan"><span class="mr-3 text-sm font-semibold tabular-nums">${jam(k.mulai)}</span>${esc(k.teks)}</button>`;

// Hanya paragraf yang menempel ke klip yang tampil, supaya video panjang tetap mudah dibaca.
function selaNaskah(isi, kunci) {
  if (isi.length <= 3) return isi.map(paragraf).join("");
  const tengah = isi.slice(1, -1);
  return `${paragraf(isi[0])}
    <details data-jeda="${esc(kunci)}" ${jedaTerbuka.has(kunci) ? "open" : ""}>
      <summary class="tombol teks ml-4 list-none">${ikon("unfold_more")}Bagian ${jam(tengah[0].awal)} sampai ${jam(isi.at(-1).awal)}</summary>
      <div class="mt-5 grid gap-5">${tengah.map(paragraf).join("")}</div>
    </details>
    ${paragraf(isi.at(-1))}`;
}

function naskah(sumber, daftar) {
  const sisa = [...(sumber.naskah || [])];
  const ambil = (batas) => {
    const n = sisa.findIndex((p) => p.awal >= batas);
    return sisa.splice(0, n < 0 ? sisa.length : n);
  };
  return daftar.map((k, i) => selaNaskah(ambil(k.mulai), `${sumber.id}-${i}`) + kutipan(k)).join("")
    + selaNaskah(ambil(Infinity), `${sumber.id}-akhir`);
}

function alamatUnduh(k) {
  const alamat = berkasVideo.get(k.id);
  return pakaiServer ? `${alamat}&unduh=true` : alamat;
}

// Windows tidak bisa mengganti file yang sedang diputar, jadi pemutarnya dilepas selama judul ditulis.
let menulisJudul = false;
function lepasPemutar(ya) {
  if (menulisJudul === ya) return;
  menulisJudul = ya;
  if (ya) for (const v of document.querySelectorAll("video")) { v.pause(); v.removeAttribute("src"); v.load(); }
  gambar();
}

function pratinjau(k) {
  const alamat = berkasVideo.get(k.id);
  if (menulisJudul) return `<div class="flex aspect-[9/16] w-full items-center justify-center rounded-[20px] bg-black p-4 text-center text-sm text-white">Judul sedang ditulis ulang</div>`;
  if (alamat) return `<video controls playsinline src="${alamat}" class="aspect-[9/16] w-full rounded-[20px] bg-black"></video>`;
  return `<div class="flex aspect-[9/16] w-full items-center justify-center rounded-[20px] bg-black p-4 text-center text-sm text-white">${pakaiServer ? "Video klip ini sudah diganti atau dihapus" : "Buka lagi folder hasil untuk memutar video"}</div>`;
}

function tindakan(k) {
  if (k.status === "tolak") return `<button type="button" id="kembalikan" data-aksi="status" data-nilai="baru" class="tombol tonal w-full">Kembalikan klip</button>`;
  const setuju = k.status === "setuju";
  const lain = `<div class="mt-3 flex flex-wrap gap-2">
      <button type="button" id="setuju" data-aksi="status" data-nilai="${setuju ? "baru" : "setuju"}" class="tombol teks">${setuju ? "Batalkan persetujuan" : "Setujui saja"}</button>
      <button type="button" id="tolak" data-aksi="status" data-nilai="tolak" class="tombol teks">Tolak</button></div>`;
  if (!S.akun.length) return `<button type="button" data-aksi="buka-akun" class="tombol penuh w-full">${ikon("person_add")}Tambah akun untuk menjadwalkan</button>${lain}`;
  return `<form data-form="jadwal" class="grid gap-4">
      <label class="kolom"><span class="nama">Akun</span><select name="akun" class="isian truncate pr-12">${S.akun.map((a) => `<option value="${esc(a.id)}">${esc(a.nama)}${a.terhubung ? " (YouTube, otomatis)" : `, ${esc(a.platform)}`}</option>`).join("")}</select><span class="ikon pointer-events-none absolute right-4 bottom-3" aria-hidden="true">arrow_drop_down</span></label>
      <label class="kolom"><span class="nama">Waktu</span><input name="waktu" type="datetime-local" required value="${hariKe(1, 19)}" class="isian"></label>
      ${S.akun.some((a) => a.terhubung) ? `<p class="text-sm leading-6 text-on-surface-variant">Akun bertanda otomatis: klip langsung diunggah ke YouTube dan tayang untuk umum pada waktu ini. Caption menjadi judulnya.</p>` : ""}
      <button class="tombol penuh">${ikon("event_available")}${setuju ? "Jadwalkan" : "Setujui dan jadwalkan"}</button>
    </form>${lain}`;
}

const HURUF_JUDUL = 50; // sama dengan proses/momen.py
const PERLU_DIISI = "Judul perlu diisi";
const drafJudul = new Map(); // yang sedang diketik, supaya tidak hilang saat panel digambar ulang
const adaJadwal = (k) => S.jadwal.some((j) => j.klipId === k.id);

function formJudul(k) {
  const judul = k.hook ?? k.judul ?? "";
  if (!pakaiServer) return judul ? `<p class="text-sm break-words text-on-surface-variant">Judul di video: <span class="text-on-surface">${esc(judul)}</span></p>` : "";
  const isi = drafJudul.get(k.id) ?? judul;
  return `<form data-form="judul">
      <label class="kolom"><span class="nama">Judul di video</span><textarea id="judul-klip" name="judul" rows="1" placeholder="${PERLU_DIISI}" autocomplete="off" aria-describedby="hitung-judul" class="isian block field-sizing-content resize-none py-2.5">${esc(isi)}</textarea></label>
      <p id="hitung-judul" class="mt-1.5 text-sm text-on-surface-variant">${hitungJudul(isi)}</p>
      <div class="mt-3 flex flex-wrap gap-2"><button id="simpan-judul" class="tombol teks">Simpan judul</button>
      <button type="button" id="ulang-judul" data-aksi="ulang-judul" class="tombol teks">Buat ulang judul</button></div>
    </form>`;
}

function hitungJudul(teks) {
  const n = teks.trim().length;
  return n > HURUF_JUDUL ? `<span class="font-medium text-error">${n} dari ${HURUF_JUDUL} huruf, terlalu panjang</span>`
    : n ? `${n} dari ${HURUF_JUDUL} huruf` : `<span class="font-medium text-error">${PERLU_DIISI}</span>`;
}

function yakin(teks) {
  const d = $("#dialog-yakin");
  $("#teks-yakin").textContent = teks;
  d.returnValue = "";
  d.showModal();
  return new Promise((selesai) => d.addEventListener("close", () => selesai(d.returnValue === "ya"), { once: true }));
}

// Hanya tulisan di videonya yang dibuat ulang, di laptop, sebagai pekerjaan biasa dengan kemajuan.
async function ubahJudul(sumber, daftar, isian, buat) {
  const terjadwal = daftar.filter(adaJadwal);
  if (terjadwal.length && !await yakin("Klip ini sudah dijadwalkan. Judul di Cliper akan berubah, tetapi video yang sudah dikirim ke YouTube tetap memakai judul lama.")) return;
  try {
    const status = await api("/api/judul", { sumber, isian, buat, setuju: terjadwal.length > 0 });
    for (const k of daftar) drafJudul.delete(k.id);
    tampilProses(status);
    pantauProses();
  } catch (e) { pesan(e.message); }
}

function panel(k, daftar) {
  const i = daftar.indexOf(k);
  const geser = (tujuan, teks, id, gambarIkon) => `<button type="button" id="${id}" class="lapis grid size-10 place-items-center rounded-full border border-outline-variant pointer-coarse:size-12" aria-label="${teks}" ${tujuan ? `data-aksi="loncat" data-id="${esc(tujuan.id)}"` : "disabled"}>${ikon(gambarIkon)}</button>`;
  const jadwal = S.jadwal.filter((j) => j.klipId === k.id);
  return `
    <div class="mx-auto max-w-lg">
      <div class="grid grid-cols-[minmax(0,10rem)_minmax(0,1fr)] gap-4 sm:grid-cols-[12.5rem_minmax(0,1fr)] sm:gap-5">
        ${pratinjau(k)}
        <div class="flex min-w-0 flex-col items-start gap-3">
          <h2 class="text-sm font-medium text-on-surface-variant">Klip ${i + 1} dari ${daftar.length}</h2>
          <p><span class="text-5xl font-extralight tabular-nums">${Math.round(k.durasi)}</span> <span class="text-sm text-on-surface-variant">detik</span></p>
          ${labelStatus(k)}
          <div class="mt-auto flex gap-2">${geser(daftar[i - 1], "Klip sebelumnya", "mundur", "chevron_left")}${geser(daftar[i + 1], "Klip berikutnya", "maju", "chevron_right")}</div>
          ${berkasVideo.has(k.id) ? `<a id="unduh" class="tombol teks" href="${esc(alamatUnduh(k))}" download="${esc(`${k.sumberId}_${k.file}`)}">Unduh klip</a>` : ""}
        </div>
      </div>
      <div class="mt-6 grid gap-6">
        ${formJudul(k)}
        <div><label class="kolom"><span class="nama">Caption</span><textarea id="caption" rows="3" class="isian block py-3">${esc(k.caption)}</textarea></label>
          <button type="button" id="salin" data-aksi="salin" class="tombol teks mt-3">${ikon("content_copy")}Salin caption</button></div>
        ${jadwal.length ? `<ul class="grid gap-1 text-sm">${jadwal.map((j) => `<li><span class="font-semibold">${esc(cariAkun(j.akunId)?.nama ?? "Akun sudah diputus")}</span>, ${j.kirim === "gagal" ? "gagal dikirim" : j.status === "diposting" ? "sudah tayang" : singkat(j.waktu)}</li>`).join("")}</ul>` : ""}
        ${hanyaLihat ? "" : `<div>${tindakan(k)}</div>`}
      </div>
    </div>`;
}

let transkripTerbuka = matchMedia("(min-width: 80rem)").matches;

function halamanKlip() {
  const sumber = S.sumber.find((s) => s.id === sumberAktif);
  if (!sumber && memuat) return kosong("Cliper", "Memuat klip...");
  if (!sumber) return kosong("Belum ada klip", pakaiServer ? "Klik Proses video untuk membuat klip pertama." : "Jalankan main.py, lalu buka folder hasil yang dibuatnya.");
  const daftar = S.klip.filter((k) => k.sumberId === sumber.id).sort((a, b) => a.mulai - b.mulai);
  const k = daftar.find((x) => x.id === klipAktif) || daftar[0];
  if (!k) return kosong("Folder ini tidak berisi klip", "Jalankan main.py lagi, lalu buka folder hasilnya.");
  klipAktif = k.id;
  const pilihan = S.sumber.length > 1
    ? `<label class="tombol teks shrink-0 focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-white">Ganti video<span class="ikon" aria-hidden="true">arrow_drop_down</span><select id="sumber" aria-label="Ganti video" class="absolute inset-0 w-full opacity-0">${S.sumber.map((s) => `<option value="${esc(s.id)}" ${s.id === sumber.id ? "selected" : ""}>${esc(namaTampil(s.nama))}</option>`).join("")}</select></label>` : "";
  const chip = Object.entries(SARINGAN).map(([kunci, [nama, cocok]]) => `<button type="button" id="saring-${kunci}" data-aksi="saring" data-nilai="${kunci}" aria-pressed="${kunci === saringan}" class="saringan">${nama}<span class="tabular-nums">${daftar.filter(cocok).length}</span></button>`).join("");
  const cocok = daftar.filter(SARINGAN[saringan][1]);
  return `
    <div class="flex flex-col gap-4 px-4 pb-6 lg:h-[calc(100dvh-5.25rem)] lg:min-h-[44rem] lg:px-8">
      <div class="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
        <h1 class="min-w-0 flex-1 basis-80 text-2xl leading-tight font-light text-balance break-words lg:text-[34px]">${esc(namaTampil(sumber.nama))}</h1>${pilihan}
      </div>
      <div class="flex flex-wrap items-center gap-2">${chip}${pakaiServer ? `<button type="button" id="ulang-semua-judul" data-aksi="ulang-semua-judul" class="tombol teks md:ml-auto">Buat ulang semua judul</button>` : ""}</div>
      <div class="grid min-h-0 flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_26rem] xl:grid-cols-[minmax(0,1fr)_28rem]">
        <section class="putih min-h-0 rounded-[28px] p-3 max-xl:lg:overflow-y-auto xl:grid xl:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] xl:grid-rows-[minmax(0,1fr)] xl:gap-3" id="terang">
          <ul id="daftar-klip" aria-label="Daftar klip" class="grid content-start gap-1 xl:overflow-y-auto">${cocok.map(barisKlip).join("") || `<li class="p-4 text-on-surface-variant">Tidak ada klip di saringan ini.</li>`}</ul>
          <details id="transkrip" ${transkripTerbuka ? "open" : ""} class="min-h-0 border-outline-variant max-xl:mt-3 max-xl:border-t max-xl:pt-3 xl:flex xl:flex-col xl:border-l xl:pl-3">
            <summary class="flex min-h-12 items-center gap-2 rounded-2xl px-4 text-sm font-semibold">${ikon("unfold_more")}Transkrip</summary>
            <div id="naskah" class="grid gap-4 pt-1 pb-3 xl:h-full xl:overflow-y-auto">${naskah(sumber, daftar)}</div>
          </details>
        </section>
        <aside id="panel" aria-label="Klip terpilih" class="panel min-h-0 p-5 lg:overflow-y-auto">${panel(k, daftar)}</aside>
      </div>
    </div>`;
}

const tanggal = (w) => new Date(w).toLocaleString("id-ID", { weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
const belumTerjadwal = () => S.klip.filter((k) => k.status === "setuju" && !S.jadwal.some((j) => j.klipId === k.id));

function kartuAkun(a) {
  const putus = a.terhubung && a.niche !== "Terhubung";
  const [gambarIkon, status, warna] = !a.terhubung ? ["schedule", "Diunggah sendiri", "bg-surface-high text-on-surface"]
    : putus ? ["error", a.niche, "border border-current text-error"] : ["check_circle", "Terhubung", "bg-white text-[#141923]"];
  const hapus = a.terhubung ? `<button type="button" data-aksi="putuskan" data-id="${esc(a.id)}" class="tombol teks" aria-label="Putuskan akun ${esc(a.nama)}">Putuskan</button>`
    : S.jadwal.some((j) => j.akunId === a.id) ? "" : `<button type="button" data-aksi="hapus-akun" data-id="${esc(a.id)}" class="tombol teks" aria-label="Hapus akun ${esc(a.nama)}">Hapus</button>`;
  return `<li class="panel flex flex-wrap items-center justify-between gap-x-4 gap-y-3 px-5 py-4">
      <div class="min-w-0 break-words"><p class="font-semibold">${esc(a.nama)}</p><p class="text-sm text-on-surface-variant">${esc(a.platform)}${a.terhubung ? "" : `, ${esc(a.niche)}`}</p></div>
      <div class="flex flex-wrap items-center gap-2"><span class="label-status ${warna}">${ikon(gambarIkon)}${esc(status)}</span>${hapus}</div>
    </li>`;
}

// Tujuh kolom di laptop, tujuh baris di HP, jadi tidak perlu digeser ke samping.
function kalender() {
  const hari = Array.from({ length: 7 }, (_, n) => hariKe(n, 0).slice(0, 10));
  return `<ol aria-label="Jadwal tujuh hari" class="putih grid rounded-[28px] p-3 max-lg:divide-y max-lg:divide-outline-variant lg:min-h-80 lg:grid-cols-7 lg:divide-x lg:divide-outline-variant">${hari.map((h, n) => {
    const d = new Date(`${h}T00:00`);
    const isi = S.jadwal.filter((j) => j.waktu.slice(0, 10) === h).sort((x, y) => x.waktu.localeCompare(y.waktu)).map((j) => {
      const warna = j.kirim === "gagal" ? "border border-error text-error" : j.status === "diposting" ? "bg-tertiary-container text-on-tertiary-container" : "bg-primary text-on-primary";
      return `<button type="button" data-aksi="lihat" data-id="${esc(j.klipId)}" class="lapis block min-h-12 w-full min-w-0 rounded-2xl px-3 py-2.5 text-left text-sm leading-5 ${warna}">
          <span class="block font-semibold tabular-nums">${j.waktu.slice(11).replace(":", ".")}${j.kirim === "gagal" ? " gagal dikirim" : j.status === "diposting" ? " tayang" : ""}</span>
          <span class="block break-words">${esc(cariKlip(j.klipId)?.judul || j.judul || PERLU_DIISI)}</span>
          <span class="mt-1 block text-xs break-words">${esc(cariAkun(j.akunId)?.nama ?? "Akun sudah diputus")}</span></button>`;
    }).join("");
    return `<li class="flex min-w-0 gap-4 px-2 py-3 lg:flex-col lg:gap-3" ${n ? "" : `aria-current="date"`}>
        <p class="w-16 shrink-0 lg:w-auto"><span class="block text-xs font-medium text-on-surface-variant">${n ? d.toLocaleDateString("id-ID", { weekday: "long" }) : "Hari ini"}</span><span class="text-3xl font-light tabular-nums">${d.getDate()}</span></p>
        <div class="grid min-w-0 flex-1 content-start gap-2">${isi || `<span class="text-sm text-on-surface-variant max-lg:self-center lg:sr-only">Kosong</span>`}</div>
      </li>`;
  }).join("")}</ol>`;
}

function barisKirim(j) {
  const gagal = j.kirim === "gagal";
  const keadaan = gagal ? `<span class="font-medium text-error">${esc(j.pesan)}</span>`
    : j.kirim === "antre" ? "menunggu giliran diunggah"
    : j.kirim === "mengirim" ? `mengunggah ${j.persen}%`
    : j.status === "diposting" ? "sudah tayang" : `sudah di YouTube, tayang ${tanggal(j.waktu)}`;
  const hapus = (teks) => `<button type="button" data-aksi="hapus-kiriman" data-id="${esc(j.id)}" class="tombol teks">${teks}</button>`;
  return `<li class="flex flex-wrap items-center gap-x-4 gap-y-3 py-4">
      <span class="${gagal ? "text-error" : "text-on-surface-variant"}">${ikon(gagal ? "error" : j.status === "diposting" ? "check_circle" : "schedule")}</span>
      <span class="min-w-0 flex-1 basis-60 break-words"><span class="block">${esc(j.judul)}</span><span class="text-sm text-on-surface-variant">${esc(cariAkun(j.akunId)?.nama ?? "Akun sudah diputus")}, ${keadaan}</span></span>
      <span class="flex flex-wrap gap-1">${j.kirim === "terkirim"
        ? `${hapus("Hapus catatan")}<a class="tombol tonal" target="_blank" rel="noopener" href="https://studio.youtube.com/video/${encodeURIComponent(j.video)}/edit">Buka di YouTube Studio</a>`
        : j.kirim === "mengirim" ? "" : `${hapus("Batalkan")}${gagal ? `<button type="button" data-aksi="ulang-kiriman" data-id="${esc(j.id)}" class="tombol tonal">Coba lagi</button>` : ""}`}</span>
    </li>`;
}

function halamanJadwal() {
  const kini = lokal(new Date());
  const antre = S.jadwal.filter((j) => j.status === "antre" && !j.kirim).sort((a, b) => a.waktu.localeCompare(b.waktu));
  const otomatis = S.jadwal.filter((j) => j.kirim).sort((a, b) => b.waktu.localeCompare(a.waktu));
  const sisa = belumTerjadwal().length;
  const bulan = (n) => new Date(hariKe(n, 0)).toLocaleDateString("id-ID", { day: "numeric", month: "long" });
  const isi = antre.map((j) => {
    const lewat = j.waktu < kini;
    return `<li class="flex flex-wrap items-center gap-x-4 gap-y-3 py-4">
      <span class="${lewat ? "text-error" : "text-on-surface-variant"}">${ikon(lewat ? "error" : "schedule")}</span>
      <span class="min-w-0 flex-1 basis-60"><span class="block">${esc(cariKlip(j.klipId)?.judul || PERLU_DIISI)}</span><span class="text-sm text-on-surface-variant">${esc(cariAkun(j.akunId)?.nama)}, ${tanggal(j.waktu)}${lewat ? `. <span class="font-medium text-error">Waktunya sudah lewat</span>` : ""}</span></span>
      <span class="flex flex-wrap gap-1"><button type="button" data-aksi="batal" data-id="${esc(j.id)}" class="tombol teks">Batalkan</button>
      <button type="button" data-aksi="diposting" data-id="${esc(j.id)}" class="tombol tonal">${ikon("check")}Tandai sudah tayang</button></span>
    </li>`;
  }).join("");
  const bagian = (judul, keterangan, daftar) => `<section class="panel px-5 py-5"><h2 class="text-xl font-light">${judul}</h2>
    <p class="mt-1 text-sm leading-6 text-on-surface-variant">${keterangan}</p>${daftar}</section>`;
  return `<div class="grid gap-4 px-4 pb-6 lg:px-8">
    <div class="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
      <h1 class="text-2xl leading-tight font-light lg:text-[34px]">${bulan(0)} sampai ${bulan(6)}</h1>
      <div class="flex flex-wrap gap-2">
        ${pakaiServer ? `<button type="button" id="hubungkan" data-aksi="hubungkan" class="tombol teks">${ikon("person_add")}Hubungkan YouTube</button>` : ""}
        <button type="button" id="tambah-akun" data-aksi="buka-akun" class="tombol teks">${ikon("person_add")}Tambah akun</button>
        ${sisa && S.akun.length ? `<button type="button" id="bagi" data-aksi="bagi" class="tombol bg-white text-[#141923]">${ikon("shuffle")}Bagikan ${sisa} klip ke akun</button>` : ""}
      </div>
    </div>
    ${S.akun.length ? `<ul aria-label="Akun" class="grid gap-3 md:grid-cols-2 xl:grid-cols-3">${S.akun.map(kartuAkun).join("")}</ul>` : `<p class="panel px-5 py-4">Belum ada akun. Hubungkan YouTube atau tambah akun untuk mulai menjadwalkan.</p>`}
    ${kalender()}
    <div class="grid items-start gap-4 ${otomatis.length ? "xl:grid-cols-2" : ""}">
      ${otomatis.length ? bagian("Dikirim otomatis", "Biarkan Cliper terbuka sampai unggahan selesai. Setelah itu YouTube yang menayangkannya, jadi laptop boleh mati.", `<ul class="mt-2 divide-y divide-outline-variant">${otomatis.map(barisKirim).join("")}</ul>`) : ""}
      ${bagian("Perlu diunggah sendiri", "Untuk akun yang belum terhubung. Unggah klipnya, lalu tandai di sini.", isi ? `<ul class="mt-2 divide-y divide-outline-variant">${isi}</ul>` : `<p class="mt-4">Tidak ada antrean. <a class="font-semibold underline" href="#klip">Tinjau klip</a> lalu jadwalkan.</p>`)}
    </div>
  </div>`;
}

function halamanHasil() {
  const pos = S.jadwal.filter((j) => j.status === "diposting").sort((a, b) => (b.views ?? -1) - (a.views ?? -1));
  if (!pos.length) return kosong("Belum ada hasil", `Klip yang sudah tayang akan muncul di sini, lengkap dengan jumlah views yang kamu isi. Mulai dari <a class="font-semibold text-on-surface underline" href="#jadwal">halaman Jadwal</a>.`);
  const terisi = pos.filter((j) => j.views != null);
  const total = terisi.reduce((n, j) => n + j.views, 0);
  const puncak = Math.max(1, ...terisi.map((j) => j.views));
  const angkaBesar = (nilai, label) => `<li class="panel px-5 py-5"><p class="text-5xl font-extralight tabular-nums">${nilai}</p><p class="mt-2 text-sm text-on-surface-variant">${label}</p></li>`;
  return `<div class="grid gap-4 px-4 pb-6 lg:px-8">
    <h1 class="text-2xl leading-tight font-light lg:text-[34px]">Hasil postingan</h1>
    <ul class="grid gap-4 sm:grid-cols-3">
      ${angkaBesar(terisi.length ? angka(total) : "-", terisi.length ? "views tercatat" : "views belum diisi")}
      ${angkaBesar(pos.length, "postingan tayang")}
      ${angkaBesar(new Set(pos.map((j) => j.akunId)).size, "akun dipakai")}
    </ul>
    <section class="putih rounded-[28px] px-5 py-5 lg:px-7">
      <h2 class="text-xl font-light">Views setiap postingan</h2>
      <p class="mt-1 text-sm text-on-surface-variant">Lihat angkanya di platformnya, lalu isi di sini.</p>
      <ul class="mt-3 divide-y divide-outline-variant">${pos.map((j) => `
        <li class="grid items-center gap-x-8 gap-y-3 py-5 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_9rem]">
          <div class="min-w-0 break-words"><p class="font-semibold">${esc(cariKlip(j.klipId)?.judul || j.judul || PERLU_DIISI)}</p><p class="text-sm text-on-surface-variant">${esc(cariAkun(j.akunId)?.nama ?? "Akun sudah diputus")}, tayang ${singkat(j.waktu)}</p></div>
          <div class="bar" aria-hidden="true"><div style="width:${(j.views || 0) / puncak * 100}%"></div></div>
          <label class="kolom"><span class="nama">Views</span><input type="number" min="0" step="1" inputmode="numeric" data-views="${esc(j.id)}" id="views-${esc(j.id)}" value="${j.views ?? ""}" placeholder="Isi" class="isian tabular-nums"></label>
        </li>`).join("")}</ul>
    </section></div>`;
}

const kosong = (judul, arahan) => `<div class="px-4 pb-6 lg:px-8"><div class="putih rounded-[28px] px-6 py-12 lg:px-10 lg:py-16"><h1 class="text-2xl leading-tight font-light lg:text-[34px]">${judul}</h1><p class="mt-3 max-w-prose leading-7 text-on-surface-variant">${arahan}</p></div></div>`;

let kuota = null; // null selama belum dimuat

const pukul = (detik) => new Date(detik * 1000).toLocaleString("id-ID", { weekday: "long", hour: "2-digit", minute: "2-digit" });
const jumlahKuota = (q, n) => q.satuan === "detik" ? `${angka(Math.round(n / 60))} menit` : `${angka(n)} permintaan`;

function barisKuota(q) {
  const persen = q.habis ? 100 : q.batas ? Math.min(100, q.terpakai / q.batas * 100) : 0;
  const gawat = q.habis || persen >= 80;
  const satuan = q.satuan === "detik" ? "menit" : "permintaan";
  const hitung = (n) => angka(q.satuan === "detik" ? Math.round(n / 60) : n);
  const sisa = q.habis ? 0 : q.batas ? Math.max(0, q.batas - q.terpakai) : null;
  const rincian = [
    q.batas ? `Terpakai ${jumlahKuota(q, q.terpakai)} dari ${jumlahKuota(q, q.batas)}` : "Batasnya belum diisi",
    q.habis ? `bisa dipakai lagi ${pukul(q.habis)}`
      : q.pulih ? `${q.layanan === "Groq" ? "mulai pulih" : "kembali penuh"} ${pukul(q.pulih)}` : "",
  ].filter(Boolean).join(", ");
  return `<li class="min-w-0 py-6">
      <h3 class="text-sm font-medium break-words text-on-surface-variant">${esc(q.nama)}</h3>
      <p class="mt-1 ${gawat ? "text-error" : ""}"><span class="text-6xl font-extralight tabular-nums">${hitung(sisa ?? q.terpakai)}</span> <span class="text-sm">${satuan} ${sisa === null ? "terpakai hari ini" : q.habis ? "tersisa, kuota habis" : "tersisa"}</span></p>
      <div class="bar mt-4 ${gawat ? "gawat" : ""}" role="meter" aria-label="${esc(`${q.layanan} ${q.nama}`)}, terpakai" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(persen)}"><div style="width:${persen}%"></div></div>
      <p class="mt-3 text-sm leading-6 text-on-surface-variant">${rincian}</p>
      ${q.layanan === "Gemini" ? `<form data-form="batas" class="mt-4 flex flex-wrap items-end gap-2"><input type="hidden" name="model" value="${esc(q.kunci)}">
        <label class="kolom min-w-0 flex-1 basis-40"><span class="nama">Batas per hari (RPD)</span><input name="batas" id="batas-${esc(q.kunci)}" type="number" min="1" max="1000000" step="1" inputmode="numeric" required value="${q.batas ?? ""}" class="isian tabular-nums"></label>
        <button class="tombol teks min-h-12">Simpan</button></form>` : ""}
    </li>`;
}

function halamanKuota() {
  if (!pakaiServer) return kosong("Kuota tidak tersedia", "Buka Cliper lewat jalankan.bat di laptop untuk melihat kuota.");
  if (!kuota) return kosong("Kuota", "Memuat...");
  const bagian = (nama, keterangan, gaya) => `<section class="${gaya} min-w-0 rounded-[28px] px-5 pt-6 pb-1 lg:px-7"><h2 class="text-xl font-light">${nama}</h2>
    <p class="mt-1 text-sm leading-6 text-on-surface-variant">${keterangan}</p>
    <ul class="mt-2 divide-y divide-outline-variant">${kuota.filter((q) => q.layanan === nama).map(barisKuota).join("")}</ul></section>`;
  const tautan = (alamat, teks) => `<a class="font-semibold text-on-surface underline" target="_blank" rel="noopener" href="${alamat}">${teks}</a>`;
  return `<div class="grid gap-4 px-4 pb-6 lg:px-8">
    <div><h1 class="text-2xl leading-tight font-light lg:text-[34px]">Kuota</h1>
    <p class="mt-2 max-w-prose text-sm leading-6 text-on-surface-variant">Perkiraan, dihitung dari permintaan yang dikirim Cliper. Pemakaian kunci yang sama di tempat lain tidak ikut terhitung.</p></div>
    <div class="grid items-start gap-4 lg:grid-cols-2">
      ${bagian("Groq", `Mengubah suara jadi teks. Angka resminya ada di ${tautan("https://console.groq.com/settings/limits", "akun Groq")}.`, "putih")}
      ${bagian("Gemini", `Memilih momen dan menulis judul. Google tidak memberi tahu batasnya ke Cliper. Lihat angka RPD setiap model di ${tautan("https://aistudio.google.com/rate-limit", "AI Studio")}, lalu isi di sini.`, "panel")}
    </div></div>`;
}

async function muatKuota() {
  if (!pakaiServer) return;
  try { kuota = await api("/api/kuota"); } catch (e) { return pesan(e.message); }
  // Jangan menghapus angka yang sedang diketik.
  if (location.hash === "#kuota" && !document.activeElement?.closest("[data-form=batas]")) gambar();
  const groq = kuota.filter((q) => q.layanan === "Groq");
  const sisa = Math.max(0, Math.min(...groq.map((q) => q.habis ? 0 : q.batas - q.terpakai)));
  $("#sisa-kuota").hidden = false;
  $("#sisa-kuota").textContent = `Sisa kuota Groq sekitar ${Math.round(sisa / 60)} menit video. Video yang teksnya sudah tersimpan tidak memakai kuota lagi.`;
}

const HALAMAN = { klip: halamanKlip, jadwal: halamanJadwal, hasil: halamanHasil, kuota: halamanKuota };

function gambar() {
  const rute = HALAMAN[location.hash.slice(1)] ? location.hash.slice(1) : "klip";
  const fokus = document.activeElement?.id;
  const gulir = ["#panel", "#daftar-klip", "#naskah", "#terang"].map((s) => [s, $(s)?.scrollTop]);
  $("#isi").innerHTML = HALAMAN[rute]();
  for (const [s, atas] of gulir) if (atas && $(s)) $(s).scrollTop = atas;
  document.querySelectorAll(".menu").forEach((a) => {
    if (a.hash === `#${rute}`) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  if (fokus) document.getElementById(fokus)?.focus({ preventScroll: true });
}

function ubah(teks) {
  simpan();
  gambar();
  if (teks) pesan(teks);
}

function tambahJadwal(klipId, akunId, waktu) {
  S.jadwal.push({ id: idBaru(), klipId, akunId, waktu, status: "antre", views: null });
}

// Menggulir daftar dan transkrip ke klip terpilih, tanpa ikut menggulir halamannya.
function tunjukkanKlip() {
  if (!matchMedia("(min-width: 80rem)").matches) return;
  for (const [wadah, awalan] of [["#daftar-klip", "tanda"], ["#naskah", "kutipan"]]) {
    const kotak = $(wadah), isi = document.getElementById(`${awalan}-${klipAktif}`);
    if (!kotak || !isi) continue;
    const a = isi.getBoundingClientRect(), b = kotak.getBoundingClientRect();
    if (a.top < b.top || a.bottom > b.bottom) kotak.scrollTop += a.top - b.top - 12;
  }
}

const AKSI = {
  pilih(d) {
    klipAktif = d.id;
    gambar();
    tunjukkanKlip();
    // Di layar sempit panel ada di bawah daftar.
    if (!matchMedia("(min-width: 64rem)").matches) $("#panel").scrollIntoView();
  },
  loncat(d) {
    klipAktif = d.id;
    gambar();
    tunjukkanKlip();
  },
  saring(d) { saringan = d.nilai; gambar(); },
  "buka-akun"() { $("#dialog-akun").showModal(); },
  "tutup-proses"() { $("#dialog-proses").close(); },
  "tutup-akun"() { $("#dialog-akun").close(); },
  lihat(d) {
    if (!cariKlip(d.id)) return pesan("Klip ini sudah tidak ada di Cliper.");
    klipAktif = d.id;
    sumberAktif = cariKlip(d.id).sumberId;
    location.hash = "klip";
  },
  status(d) {
    const k = cariKlip(klipAktif);
    if (d.nilai !== "setuju" && S.jadwal.some((j) => j.klipId === k.id && j.status === "antre")) {
      return pesan("Klip ini masih terjadwal. Batalkan jadwalnya dulu.");
    }
    k.status = d.nilai;
    ubah();
  },
  "ulang-judul"() {
    const k = cariKlip(klipAktif);
    ubahJudul(k.sumberId, [k], {}, [k.file]);
  },
  "ulang-semua-judul"() {
    const semua = S.klip.filter((k) => k.sumberId === sumberAktif && berkasVideo.has(k.id));
    const daftar = semua.filter((k) => !adaJadwal(k));
    if (!daftar.length) return pesan("Semua klip di video ini sudah dijadwalkan. Ubah satu per satu bila perlu.");
    ubahJudul(sumberAktif, daftar, {}, daftar.map((k) => k.file));
  },
  async salin() {
    try {
      await navigator.clipboard.writeText(cariKlip(klipAktif).caption);
      pesan("Caption disalin");
    } catch {
      $("#caption").select();
      pesan("Browser menolak menyalin. Tekan Ctrl+C.");
    }
  },
  "hapus-akun"(d) { S.akun = S.akun.filter((a) => a.id !== d.id); ubah("Akun dihapus"); },
  diposting(d) { S.jadwal.find((j) => j.id === d.id).status = "diposting"; ubah("Ditandai sudah tayang. Isi views di halaman Hasil."); },
  batal(d) { S.jadwal = S.jadwal.filter((j) => j.id !== d.id); ubah("Jadwal dibatalkan"); },
  async hubungkan() {
    try { location.href = (await api("/api/youtube/hubungkan", {})).alamat; } catch (e) { pesan(e.message); }
  },
  putuskan: (d) => ubahPosting(`/api/youtube/${encodeURIComponent(d.id)}`, "DELETE", "Akun diputus"),
  "hapus-kiriman": (d) => ubahPosting(`/api/posting/${encodeURIComponent(d.id)}`, "DELETE", "Dihapus dari daftar"),
  "ulang-kiriman": (d) => ubahPosting(`/api/posting/${encodeURIComponent(d.id)}/ulang`, "POST", "Dikirim ulang"),
  async bagi() {
    const daftar = belumTerjadwal();
    // Akun dengan jadwal paling sedikit mendapat giliran lebih dulu.
    const beban = (a) => S.jadwal.filter((j) => j.akunId === a.id).length;
    for (const k of daftar) {
      const akun = [...S.akun].sort((a, b) => beban(a) - beban(b))[0];
      let n = 1;
      while (S.jadwal.some((j) => j.akunId === akun.id && j.waktu.slice(0, 10) === hariKe(n, 19).slice(0, 10))) n++;
      if (!akun.terhubung) tambahJadwal(k.id, akun.id, hariKe(n, 19));
      else try { await kirimKlip(k, akun, hariKe(n, 19)); } catch (e) { return ubah(e.message); }
    }
    ubah(`${daftar.length} klip dijadwalkan`);
  },
};

document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-aksi]");
  if (t) AKSI[t.dataset.aksi](t.dataset);
});

document.addEventListener("toggle", (e) => {
  if (e.target.id === "transkrip") transkripTerbuka = e.target.open;
  const kunci = e.target.dataset?.jeda;
  if (kunci) jedaTerbuka[e.target.open ? "add" : "delete"](kunci);
}, true);

// Judul bisa tampil dua baris, tetapi isinya tetap satu baris: Enter berarti simpan.
document.addEventListener("keydown", (e) => {
  if (e.target.id === "judul-klip" && e.key === "Enter") { e.preventDefault(); e.target.form.requestSubmit(); }
});

document.addEventListener("input", (e) => {
  if (e.target.id === "judul-klip") {
    drafJudul.set(klipAktif, e.target.value);
    $("#hitung-judul").innerHTML = hitungJudul(e.target.value);
  }
  if (e.target.id === "caption") { cariKlip(klipAktif).caption = e.target.value; simpan(); }
});

document.addEventListener("change", (e) => {
  const t = e.target;
  if (t.id === "sumber") { sumberAktif = t.value; klipAktif = null; gambar(); for (const s of ["#daftar-klip", "#naskah", "#terang", "#panel"]) $(s).scrollTop = 0; tunjukkanKlip(); }
  if (t.dataset.views) {
    const n = Math.floor(Number(t.value));
    S.jadwal.find((j) => j.id === t.dataset.views).views = t.value === "" || !(n >= 0) ? null : n;
    ubah("Views disimpan");
  }
});

document.addEventListener("submit", (e) => {
  if (!e.target.dataset.form) return;
  e.preventDefault();
  const f = Object.fromEntries(new FormData(e.target));
  if (e.target.dataset.form === "proses") return mulaiProses(f);
  if (e.target.dataset.form === "judul") {
    const k = cariKlip(klipAktif), judul = f.judul.trim().replace(/\s+/g, " ");
    if (!judul) return pesan("Judulnya masih kosong.");
    if (judul.length > HURUF_JUDUL) return pesan(`Judul paling panjang ${HURUF_JUDUL} huruf.`);
    if (judul === k.hook) return pesan("Judulnya belum berubah.");
    ubahJudul(k.sumberId, [k], { [k.file]: judul }, []);
    return;
  }
  if (e.target.dataset.form === "batas") {
    api("/api/kuota/batas", { model: f.model, batas: Number(f.batas) })
      .then((d) => { kuota = d; gambar(); pesan("Batas disimpan"); }, (salah) => pesan(salah.message));
    return;
  }
  if (e.target.dataset.form === "akun") {
    if (!f.nama.trim() || !f.niche.trim()) return pesan("Isi nama akun dan topiknya.");
    S.akun.push({ id: idBaru(), nama: f.nama.trim(), platform: f.platform, niche: f.niche.trim() });
    e.target.reset();
    $("#dialog-akun").close();
    ubah("Akun ditambahkan");
  } else {
    if (S.jadwal.some((j) => j.klipId === klipAktif && j.akunId === f.akun)) return pesan("Klip ini sudah dijadwalkan ke akun itu.");
    const platform = cariAkun(f.akun).platform;
    const kembar = S.jadwal.some((j) => j.klipId === klipAktif && cariAkun(j.akunId)?.platform === platform);
    if (cariAkun(f.akun).terhubung) {
      const k = cariKlip(klipAktif), tombol = e.target.querySelector("button");
      tombol.disabled = true;
      kirimKlip(k, cariAkun(f.akun), f.waktu).then(
        () => { k.status = "setuju"; ubah("Klip disetujui dan mulai diunggah ke YouTube. Kemajuannya ada di halaman Jadwal."); },
        (salah) => { tombol.disabled = false; pesan(salah.message); });
      return;
    }
    cariKlip(klipAktif).status = "setuju";
    tambahJadwal(klipAktif, f.akun, f.waktu);
    ubah(kembar ? `Dijadwalkan. Klip ini juga ada di akun ${platform} lain, jadi bisa dianggap spam.` : "Klip dijadwalkan");
  }
});

// Membagi ucapan di luar klip menjadi paragraf. Kata milik klip dibuang karena sudah tampil sebagai kutipan.
function susunNaskah(kata, daftar) {
  const milikKlip = new Set();
  for (const d of daftar) {
    const panjang = d.teks.split(" ").length;
    const awal = kata.findIndex((k, i) => Math.abs(k.awal - d.mulai) < 1
      && kata.slice(i, i + panjang).map((x) => x.teks).join(" ") === d.teks);
    if (awal >= 0) for (let i = awal; i < awal + panjang; i++) milikKlip.add(i);
  }
  const hasil = [];
  let isi = [];
  const tutup = () => {
    if (isi.length) hasil.push({ awal: isi[0].awal, teks: isi.map((k) => k.teks).join(" ") });
    isi = [];
  };
  kata.forEach((k, i) => {
    if (milikKlip.has(i)) return tutup();
    isi.push(k);
    if ((isi.length >= 40 && /[.?!]$/.test(k.teks)) || isi.length >= 90) tutup();
  });
  tutup();
  return hasil;
}

// Memasang keluaran main.py. alamat(d) memberi alamat video sebuah klip, atau null.
function pasangHasil(nama, daftar, kata, alamat) {
  if (!Array.isArray(daftar) || !daftar.length) throw new Error("daftar kosong");
  const durasi = Math.max(1, kata.at(-1)?.akhir || 0, ...daftar.map((d) => d.mulai + d.durasi));
  const naskah = susunNaskah(kata, daftar);

  const lama = new Map(S.klip.map((k) => [k.id, k]));
  // main.py menimpa klip_1.mp4 dan seterusnya, jadi alamat lama tidak lagi cocok.
  for (const k of S.klip.filter((x) => x.sumberId === nama && berkasVideo.has(x.id))) {
    URL.revokeObjectURL(berkasVideo.get(k.id));
    berkasVideo.delete(k.id);
  }
  const baru = daftar.map((d) => {
    const id = `${nama}@${d.mulai}+${d.durasi}`;
    const ada = lama.get(id);
    const video = alamat(d);
    if (video) berkasVideo.set(id, video);
    return { ...d, id, sumberId: nama, caption: !ada || ada.caption === ada.judul ? d.judul : ada.caption, status: ada?.status ?? "baru" };
  });
  // Klip lama dari video yang sama dipertahankan hanya bila sudah punya jadwal.
  const idBaruSemua = new Set(baru.map((k) => k.id));
  S.klip = S.klip.filter((k) => !idBaruSemua.has(k.id)
    && (k.sumberId !== nama || S.jadwal.some((j) => j.klipId === k.id))).concat(baru);
  S.sumber = S.sumber.filter((s) => s.id !== nama).concat({ id: nama, nama, durasi, naskah });
  sumberAktif = nama;
  if (!baru.some((k) => k.id === klipAktif)) klipAktif = baru[0].id;
  return baru.length;
}

// Tanpa server: membaca folder buatan main.py

$("#buka").addEventListener("click", () => pakaiServer ? bukaDialogProses() : $("#folder").click());
$("#folder").addEventListener("change", async (e) => {
  const berkas = [...e.target.files];
  e.target.value = "";
  if (!berkas.length) return;
  const daftarBerkas = berkas.filter((b) => b.name === "daftar_klip.json");
  if (daftarBerkas.length !== 1) {
    return pesan(daftarBerkas.length
      ? "Ada beberapa folder hasil di dalamnya. Pilih salah satu saja."
      : "daftar_klip.json tidak ada. Pilih folder hasil_... yang dibuat main.py.");
  }
  try {
    const utama = daftarBerkas[0];
    const jalur = utama.webkitRelativePath.split("/").slice(0, -1).join("/");
    const ambil = (nama) => berkas.find((b) => b.webkitRelativePath === `${jalur}/${nama}`);
    const daftar = JSON.parse(await utama.text());
    const kata = ambil("transkrip.json") ? JSON.parse(await ambil("transkrip.json").text()) : [];
    const n = pasangHasil(jalur.split("/").pop().replace(/^hasil_/, ""), daftar, kata, (d) => {
      const video = ambil(d.file);
      return video ? URL.createObjectURL(video) : null;
    });
    location.hash = "klip";
    ubah(`${n} klip dibuka`);
  } catch {
    pesan("Isi folder tidak bisa dibaca. Jalankan main.py lagi, lalu buka folder hasilnya.");
  }
});

// Dengan server: memproses video langsung dari halaman

async function api(alamat, isi, cara = "POST") {
  let r;
  try {
    r = await fetch(alamat, isi && { method: cara, headers: { "Content-Type": "application/json" }, body: JSON.stringify(isi) });
  } catch {
    throw new Error("Server tidak menjawab. Jalankan lagi jalankan.bat.");
  }
  const d = await r.json().catch(() => null);
  if (!r.ok) throw new Error(typeof d?.detail === "string" ? d.detail : "Permintaan ditolak server.");
  return d;
}

async function muatHasil(nama) {
  const h = await api(`/api/hasil/${encodeURIComponent(nama)}`);
  return pasangHasil(nama, h.daftar, h.kata, (d) => `/hasil/${encodeURIComponent(nama)}/${encodeURIComponent(d.file)}?v=${h.versi}`);
}

async function isiPilihanVideo(terpilih) {
  const daftar = await api("/api/video");
  $("#pilih-video").innerHTML = daftar.length
    ? daftar.map((v) => `<option value="${esc(v.nama)}" ${v.nama === terpilih ? "selected" : ""}>${esc(v.nama)} (${angka(Math.max(1, Math.round(v.ukuran / 1e6)))} MB)</option>`).join("")
    : `<option value="">Belum ada video</option>`;
}

const formProses = $("[data-form=proses]");
const ISIAN = "cliper-isian"; // isian terakhir, supaya tidak hilang saat proses gagal atau halaman dimuat ulang

function galatProses(teks) {
  $("#galat-proses").textContent = teks;
  $("#galat-proses").hidden = !teks;
  if (teks) $("#galat-proses").scrollIntoView({ block: "nearest" });
}

// Kolom sumber yang tidak dipilih dimatikan, jadi tidak ikut diwajibkan atau dikirim.
function pilihSumber() {
  for (const nama of ["file", "tautan"]) {
    const kolom = $(`#sumber-${nama}`);
    kolom.hidden = kolom.disabled = formProses.elements.sumber.value !== nama;
  }
}

function simpanIsian() {
  const f = formProses.elements;
  try {
    localStorage.setItem(ISIAN, JSON.stringify({ sumber: f.sumber.value, tautan: f.tautan.value, jumlah: f.jumlah.value, bahasa: f.bahasa.value, mode: f.mode.value }));
  } catch { /* hanya pelengkap */ }
}

formProses.addEventListener("input", (e) => {
  if (e.target.name === "sumber") pilihSumber();
  galatProses("");
  simpanIsian();
});
try {
  const isian = JSON.parse(localStorage.getItem(ISIAN)) || {};
  for (const nama of ["sumber", "tautan", "jumlah", "bahasa", "mode"]) if (isian[nama]) formProses.elements[nama].value = isian[nama];
} catch { /* isian rusak: pakai bawaan */ }
pilihSumber();

async function bukaDialogProses(galat = "") {
  try {
    await isiPilihanVideo($("#pilih-video").value);
    if (!$("#dialog-proses").open) $("#dialog-proses").showModal();
    galatProses(galat);
    muatKuota();
  } catch (e) { pesan(e.message); }
}

$("#unggah").addEventListener("click", () => $("#berkas-video").click());
$("#berkas-video").addEventListener("change", (e) => {
  const berkas = e.target.files[0];
  e.target.value = "";
  if (!berkas) return;
  const tombol = $("#unggah");
  const selesai = (galat) => {
    tombol.disabled = $("#mulai-proses").disabled = false;
    tombol.textContent = "Unggah video baru";
    galatProses(galat);
    if (!galat) pesan("Video diunggah dan sudah terpilih");
  };
  galatProses("");
  tombol.disabled = $("#mulai-proses").disabled = true;
  tombol.textContent = "Mengunggah...";
  // fetch belum bisa melaporkan kemajuan unggahan.
  const x = new XMLHttpRequest();
  x.open("PUT", `/api/video/${encodeURIComponent(berkas.name)}`);
  x.upload.onprogress = (p) => { if (p.lengthComputable) tombol.textContent = `Mengunggah ${Math.round(p.loaded / p.total * 100)}%`; };
  x.onerror = () => selesai("Unggahan terputus. Pastikan server masih berjalan.");
  x.onload = async () => {
    let d = null;
    try { d = JSON.parse(x.responseText); } catch { /* jawaban bukan JSON */ }
    if (x.status !== 200) return selesai(d?.detail || "Video tidak bisa diunggah.");
    try { await isiPilihanVideo(d.nama); selesai(""); } catch (salah) { selesai(salah.message); }
  };
  x.send(berkas);
});

async function mulaiProses(f) {
  try {
    const status = await api("/api/proses", {
      video: f.video || "", tautan: f.tautan || "", jumlah: Number(f.jumlah), bahasa: f.bahasa, mode: f.mode,
    });
    simpanIsian();
    dariTautan = Boolean(f.tautan);
    $("#dialog-proses").close();
    tampilProses(status);
    pantauProses();
  } catch (e) { galatProses(e.message); }
}

let dariTautan = false; // tahap unduh hanya ditampilkan bila memang ada
function langkahProses(p) {
  if (p.tahap === "unduh") dariTautan = true;
  const langkah = p.jenis === "judul" ? [["Membuat judul", ["mulai", "judul"]], ["Menulis di video", ["tulis", "selesai"]]] : [
    ...(dariTautan ? [["Mengunduh video", ["unduh"]]] : []),
    ["Membuat transkrip", ["model", "audio", "teks"]], ["Memilih momen", ["momen", "judul"]], ["Membuat klip", ["wajah", "potong", "selesai"]]];
  const kini = langkah.findIndex(([, tahap]) => tahap.includes(p.tahap));
  return langkah.map(([nama], n) => `<li class="label-status ${n === kini ? "bg-white text-[#141923]" : n < kini ? "bg-surface-high text-on-surface" : "border border-outline-variant text-on-surface-variant"}" ${n === kini ? `aria-current="step"` : ""}>${n < kini ? ikon("check") : ""}${nama}${n < kini ? `<span class="sr-only"> selesai</span>` : ""}</li>`).join("");
}

function tampilProses(p) {
  $("#proses").hidden = false;
  $("#buka").disabled = p.jalan;
  lepasPemutar(p.jalan && p.jenis === "judul");
  const batang = $("#proses-batang");
  batang.hidden = $("#proses-tahap").hidden = !p.jalan;
  if (p.jalan) $("#proses-tahap").innerHTML = langkahProses(p);
  const tombol = $("#proses-tombol");
  tombol.textContent = p.jalan ? "Batalkan" : p.gagal ? "Perbaiki dan coba lagi" : "Tutup";
  tombol.onclick = p.jalan
    ? async () => { try { await api("/api/proses/batal", {}); } catch (e) { pesan(e.message); } }
    : () => { $("#proses").hidden = true; if (p.gagal) bukaDialogProses(p.pesan); };
  if (!p.jalan) {
    $("#proses-teks").textContent = p.pesan;
    return;
  }
  const klip = `Membuat klip ${Math.min(p.selesai + 1, p.jumlah)} dari ${p.jumlah}`;
  const tahap = {
    mulai: "Bersiap",
    unduh: `Mengunduh video, ${p.persen}%`,
    model: "Mengunduh model suara, sekitar 480 MB. Hanya sekali",
    audio: "Membuat transkrip, mengambil suara",
    teks: `Membuat transkrip, ${p.persen}%`,
    momen: "Memilih momen",
    judul: "Membuat judul",
    tulis: `Menulis judul di ${klip.replace("Membuat ", "")}`,
    wajah: `${klip}, mencari wajah`,
    potong: klip,
    selesai: "Menyimpan hasil",
  }[p.tahap] || "Memproses";
  $("#proses-teks").textContent = `${tahap}${p.pesan ? `. ${p.pesan}` : ""}${p.nama ? `. ${namaTampil(p.nama)}` : ""}`;
  if (["unduh", "teks"].includes(p.tahap)) batang.value = p.persen;
  else if (["wajah", "potong", "tulis"].includes(p.tahap)) batang.value = p.selesai / p.jumlah * 100;
  else batang.removeAttribute("value");
}

async function pantauProses() {
  try {
    const p = await api("/api/proses");
    if (p.jalan) {
      tampilProses(p);
      setTimeout(pantauProses, 1000);
      return;
    }
    $("#buka").disabled = false;
    $("#proses").hidden = true;
    lepasPemutar(false);
    if (p.akhir === "batal") return pesan("Proses dibatalkan");
    if (p.akhir === "gagal") return tampilProses({ jalan: false, gagal: p.jenis !== "judul", pesan: p.galat });
    const n = await muatHasil(p.hasil);
    location.hash = "klip";
    ubah(p.jenis === "judul" ? "Judul diperbarui" : `${n} klip selesai dibuat`);
    if (p.catatan.length) tampilProses({ jalan: false, pesan: p.catatan.join(" ") });
  } catch (e) {
    tampilProses({ jalan: false, pesan: e.message });
  }
}

// Akun yang terhubung dan kiriman otomatis disimpan server; di sini hanya salinannya.
function pasangPosting(p) {
  const kini = lokal(new Date());
  const lama = new Map(S.jadwal.map((j) => [j.id, j]));
  S.akun = S.akun.filter((a) => !a.terhubung).concat(p.akun.map((a) => ({
    id: a.id, nama: a.nama, platform: "YouTube Shorts", terhubung: true,
    niche: a.putus ? "Izin berakhir, hubungkan lagi" : "Terhubung",
  })));
  S.jadwal = S.jadwal.filter((j) => !j.kirim).concat(p.antrean.map((d) => {
    const waktu = lokal(new Date(d.waktu));
    return {
      id: d.id, klipId: d.klip, akunId: d.kanal, waktu, judul: d.judul, kirim: d.status,
      persen: d.persen, pesan: d.pesan, video: d.video, views: lama.get(d.id)?.views ?? null,
      status: d.status === "terkirim" && waktu <= kini ? "diposting" : "antre",
    };
  }));
  simpan();
  if (p.antrean.some((d) => ["antre", "mengirim"].includes(d.status))) pantauPosting();
}

let tundaPosting;
function pantauPosting() {
  clearTimeout(tundaPosting);
  tundaPosting = setTimeout(async () => {
    const keadaan = () => S.jadwal.map((j) => j.kirim).join();
    const dulu = keadaan();
    try { pasangPosting(await api("/api/posting")); } catch { return pantauPosting(); }
    // Di halaman klip, menggambar ulang akan menghentikan video yang sedang ditonton.
    if (location.hash === "#jadwal" || dulu !== keadaan()) gambar();
  }, 2000);
}

async function ubahPosting(alamat, cara, teks) {
  try { pasangPosting(await api(alamat, {}, cara)); ubah(teks); } catch (e) { pesan(e.message); }
}

async function kirimKlip(k, akun, waktu) {
  if (!berkasVideo.has(k.id)) throw new Error("Video klip ini sudah diganti atau dihapus, jadi tidak bisa dikirim.");
  pasangPosting(await api("/api/posting", {
    klip: k.id, sumber: k.sumberId, berkas: k.file, kanal: akun.id, caption: k.caption, waktu: new Date(waktu).toISOString(),
  }));
}

// Web online tidak punya server.py, jadi klip dibaca dari folder tayang/ yang ikut di-deploy.
async function muatTayangan() {
  let semua;
  try { semua = await api("tayang/daftar.json"); } catch { return; }
  if (!Array.isArray(semua) || !semua.length) return;
  hanyaLihat = true;
  document.body.classList.add("hanya-lihat");
  if (location.hash) location.hash = "klip";
  // Klip yang sudah diturunkan dari web tidak boleh tersisa di browser penonton.
  const ada = new Set(semua.map((h) => h.nama));
  S.sumber = S.sumber.filter((x) => ada.has(x.id));
  S.klip = S.klip.filter((k) => ada.has(k.sumberId));
  for (const h of semua) {
    pasangHasil(h.nama, h.daftar, h.kata, (d) => `tayang/${encodeURIComponent(h.folder ?? h.nama)}/${encodeURIComponent(d.file)}?v=${h.versi}`);
  }
  simpan();
  gambar();
}

async function sambungServer() {
  if (!location.protocol.startsWith("http")) return;
  try {
    await api("/api/video");
  } catch {
    memuat = false;
    await muatTayangan();
    return gambar();
  }
  memuat = false;
  pakaiServer = true;
  $("#buka .ikon").textContent = "movie";
  $("#buka span:last-child").textContent = "Proses video";
  try {
    for (const nama of await api("/api/hasil")) await muatHasil(nama);
    pasangPosting(await api("/api/posting"));
    if ((await api("/api/proses")).jalan) pantauProses();
  } catch (e) { pesan(e.message); }
  gambar();
  if (location.hash === "#kuota") muatKuota();
}

const kabar = new URLSearchParams(location.search).get("kabar");
if (kabar) {
  pesan(kabar);
  history.replaceState(null, "", location.pathname + location.hash);
}
window.addEventListener("hashchange", () => { gambar(); window.scrollTo(0, 0); if (location.hash === "#kuota") muatKuota(); });
setInterval(() => { if (location.hash === "#kuota" && !document.hidden) muatKuota(); }, 15000);
gambar();
sambungServer();
