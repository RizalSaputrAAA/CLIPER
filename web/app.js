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

function labelStatus(k) {
  const j = S.jadwal.filter((x) => x.klipId === k.id);
  if (j.some((x) => x.kirim === "gagal")) return `<span class="label-status ml-auto border border-current">${ikon("error")}Gagal dikirim</span>`;
  const tayang = j.filter((x) => x.status === "diposting").length;
  const antre = j.filter((x) => x.status === "antre").sort((a, b) => a.waktu.localeCompare(b.waktu));
  const [gambarIkon, teks, warna] = antre.length ? ["schedule", singkat(antre[0].waktu), "bg-secondary-container text-on-surface"]
    : tayang ? ["check_circle", `Tayang di ${tayang} akun`, "bg-tertiary-container text-on-tertiary-container"]
    : k.status === "setuju" ? ["check", namaStatus.setuju, "bg-surface-high text-on-surface"]
    : k.status === "tolak" ? ["close", namaStatus.tolak, "border border-current"]
    : ["visibility", namaStatus.baru, "border border-current"];
  return `<span class="label-status ml-auto ${warna}">${ikon(gambarIkon)}${teks}</span>`;
}

// Halaman klip

const jedaTerbuka = new Set();
let saringan = "semua";
const SARINGAN = {
  semua: ["Semua", () => true],
  baru: ["Belum ditinjau", (k) => k.status === "baru"],
  terjadwal: ["Terjadwal", terjadwal],
};

const paragraf = (p) => `<p class="px-4 leading-7 break-words text-on-surface-variant sm:px-5"><span class="mr-3 text-sm font-medium tabular-nums">${jam(p.awal)}</span>${esc(p.teks)}</p>`;

function kartu(k) {
  const aktif = k.id === klipAktif;
  return `<button type="button" id="tanda-${esc(k.id)}" data-aksi="pilih" data-id="${esc(k.id)}" aria-pressed="${aktif}"
      class="lapis block w-full min-w-0 rounded-2xl p-4 text-left sm:p-5 ${aktif ? "bg-primary-container text-on-primary-container" : "bg-surface-mid"} ${k.status === "tolak" ? "ditolak" : ""}">
      <span class="block text-lg leading-7 break-words ${k.status === "tolak" ? "line-through opacity-75" : ""}">${esc(k.teks)}</span>
      <span class="mt-4 flex flex-wrap items-center gap-3 text-sm"><span class="font-medium tabular-nums">${jam(k.mulai)}</span><span>${Math.round(k.durasi)} detik</span>${labelStatus(k)}</span>
    </button>`;
}

// Hanya paragraf yang menempel ke klip yang tampil, supaya video panjang tetap mudah dibaca.
function selaNaskah(isi, kunci) {
  if (isi.length <= 3) return isi.map(paragraf).join("");
  const tengah = isi.slice(1, -1);
  return `${paragraf(isi[0])}
    <details data-jeda="${esc(kunci)}" ${jedaTerbuka.has(kunci) ? "open" : ""}>
      <summary class="tombol teks ml-1 list-none sm:ml-2">${ikon("unfold_more")}Bagian ${jam(tengah[0].awal)} sampai ${jam(isi.at(-1).awal)}</summary>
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
  return daftar.map((k, i) => selaNaskah(ambil(k.mulai), `${sumber.id}-${i}`) + kartu(k)).join("")
    + selaNaskah(ambil(Infinity), `${sumber.id}-akhir`);
}

function alamatUnduh(k) {
  const alamat = berkasVideo.get(k.id);
  return pakaiServer ? `${alamat}&unduh=true` : alamat;
}

function pratinjau(k) {
  const alamat = berkasVideo.get(k.id);
  if (alamat) return `<video controls playsinline src="${alamat}" class="mx-auto aspect-[9/16] w-52 rounded-xl bg-on-surface"></video>`;
  const kata = k.teks.split(" ").slice(0, 4);
  return `<div class="mx-auto flex aspect-[9/16] w-52 flex-col justify-end rounded-xl bg-on-surface p-4 text-center text-white">
      <p class="mb-14 text-xl leading-tight font-medium">${kata.map((w, i) => i === 1 ? `<span class="text-primary-container">${esc(w)}</span>` : esc(w)).join(" ")}</p>
      <p class="text-sm">${pakaiServer ? "Video klip ini sudah diganti atau dihapus" : "Buka lagi folder hasil untuk memutar video"}</p>
    </div>`;
}

function tindakan(k) {
  if (k.status === "tolak") return `<button type="button" id="kembalikan" data-aksi="status" data-nilai="baru" class="tombol tonal mt-5 w-full">Kembalikan klip</button>`;
  const setuju = k.status === "setuju";
  const lain = `<div class="mt-2 flex flex-wrap justify-center gap-1">
      <button type="button" id="setuju" data-aksi="status" data-nilai="${setuju ? "baru" : "setuju"}" class="tombol teks">${setuju ? "Batalkan persetujuan" : "Setujui saja"}</button>
      <button type="button" id="tolak" data-aksi="status" data-nilai="tolak" class="tombol teks">Tolak</button></div>`;
  if (!S.akun.length) return `<button type="button" data-aksi="buka-akun" class="tombol penuh mt-5 w-full">${ikon("person_add")}Tambah akun untuk menjadwalkan</button>${lain}`;
  return `<form data-form="jadwal" class="mt-6 grid gap-5">
      <label class="kolom"><span class="nama">Akun</span><select name="akun" class="isian truncate pr-12">${S.akun.map((a) => `<option value="${esc(a.id)}">${esc(a.nama)}, ${esc(a.platform)}${a.terhubung ? " (otomatis)" : ""}</option>`).join("")}</select><span class="ikon pointer-events-none absolute top-4 right-3" aria-hidden="true">arrow_drop_down</span></label>
      <label class="kolom"><span class="nama">Waktu</span><input name="waktu" type="datetime-local" required value="${hariKe(1, 19)}" class="isian"></label>
      ${S.akun.some((a) => a.terhubung) ? `<p class="px-3 text-sm text-on-surface-variant">Akun bertanda otomatis: klip langsung diunggah ke YouTube dan tayang untuk umum pada waktu ini. Caption menjadi judulnya.</p>` : ""}
      <button class="tombol penuh">${ikon("event_available")}${setuju ? "Jadwalkan" : "Setujui dan jadwalkan"}</button>
    </form>${lain}`;
}

function panel(k, daftar) {
  const i = daftar.indexOf(k);
  const geser = (tujuan, teks, id, gambarIkon) => `<button type="button" id="${id}" class="lapis grid size-10 place-items-center rounded-full pointer-coarse:size-12" aria-label="${teks}" ${tujuan ? `data-aksi="loncat" data-id="${esc(tujuan.id)}"` : "disabled"}>${ikon(gambarIkon)}</button>`;
  const jadwal = S.jadwal.filter((j) => j.klipId === k.id);
  return `
    <div class="mx-auto max-w-md">
      <div class="flex items-center justify-between">
        <h2 class="text-[22px]">Klip ${i + 1} dari ${daftar.length}</h2>
        <div class="flex gap-1">${geser(daftar[i - 1], "Klip sebelumnya", "mundur", "chevron_left")}${geser(daftar[i + 1], "Klip berikutnya", "maju", "chevron_right")}</div>
      </div>
      <div class="mt-3">${pratinjau(k)}</div>
      ${k.hook ? `<p class="mt-4 px-3 text-sm break-words text-on-surface-variant">Tulisan di video: <span class="text-on-surface">${esc(k.hook)}</span></p>` : ""}
      <label class="kolom mt-6"><span class="nama">Caption</span><textarea id="caption" rows="3" class="isian py-4">${esc(k.caption)}</textarea></label>
      <div class="flex flex-wrap items-center gap-1"><button type="button" id="salin" data-aksi="salin" class="tombol teks">${ikon("content_copy")}Salin caption</button>
      ${berkasVideo.has(k.id) ? `<a id="unduh" class="tombol teks" href="${esc(alamatUnduh(k))}" download="${esc(`${k.sumberId}_${k.file}`)}">Unduh klip</a>` : ""}</div>
      ${jadwal.length ? `<ul class="mt-2 px-3 text-sm">${jadwal.map((j) => `<li class="py-0.5"><span class="font-medium">${esc(cariAkun(j.akunId)?.nama)}</span>, ${j.kirim === "gagal" ? "gagal dikirim" : j.status === "diposting" ? "sudah tayang" : singkat(j.waktu)}</li>`).join("")}</ul>` : ""}
      ${tindakan(k)}
    </div>`;
}

function halamanKlip() {
  const sumber = S.sumber.find((s) => s.id === sumberAktif);
  if (!sumber) return kosong("Belum ada klip", pakaiServer ? "Klik Proses video untuk membuat klip pertama." : "Jalankan main.py, lalu buka folder hasil yang dibuatnya.");
  const daftar = S.klip.filter((k) => k.sumberId === sumber.id).sort((a, b) => a.mulai - b.mulai);
  const k = daftar.find((x) => x.id === klipAktif) || daftar[0];
  if (!k) return kosong("Folder ini tidak berisi klip", "Jalankan main.py lagi, lalu buka folder hasilnya.");
  klipAktif = k.id;
  const judul = S.sumber.length > 1
    ? `<h1 class="sr-only">${esc(sumber.nama)}</h1><label class="kolom"><span class="nama">Video</span><select id="sumber" class="isian truncate pr-12">${S.sumber.map((s) => `<option value="${esc(s.id)}" ${s.id === sumber.id ? "selected" : ""}>${esc(s.nama)}</option>`).join("")}</select><span class="ikon pointer-events-none absolute top-4 right-3" aria-hidden="true">arrow_drop_down</span></label>`
    : `<h1 class="text-[28px] leading-9 break-words">${esc(sumber.nama)}</h1>`;
  const chip = Object.entries(SARINGAN).map(([kunci, [nama, cocok]]) => {
    const aktif = kunci === saringan;
    return `<button type="button" id="saring-${kunci}" data-aksi="saring" data-nilai="${kunci}" aria-pressed="${aktif}" class="lapis label-status pointer-coarse:min-h-12 ${aktif ? "bg-secondary-container" : "border border-outline-variant text-on-surface-variant"}">${aktif ? ikon("check") : ""}${nama} ${daftar.filter(cocok).length}</button>`;
  }).join("");
  const cocok = daftar.filter(SARINGAN[saringan][1]);
  const isi = saringan === "semua" ? naskah(sumber, daftar)
    : cocok.map(kartu).join("") || `<p class="px-4 text-on-surface-variant sm:px-5">Tidak ada klip di saringan ini.</p>`;
  return `
    <div class="grid lg:grid-cols-[minmax(0,1fr)_25rem]">
      <section class="px-4 py-6 lg:px-10" aria-label="Naskah video">
        <div class="mx-auto max-w-2xl">${judul}
          <div class="mt-4 mb-6 flex flex-wrap gap-2">${chip}</div>
          <div class="grid gap-5">${isi}</div>
        </div>
      </section>
      <aside id="panel" aria-label="Klip terpilih" style="--latar: var(--color-surface-low)" class="bg-surface-low px-4 py-6 lg:sticky lg:top-0 lg:h-screen lg:overflow-y-auto lg:px-6">${panel(k, daftar)}</aside>
    </div>`;
}

const tanggal = (w) => new Date(w).toLocaleString("id-ID", { weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
const belumTerjadwal = () => S.klip.filter((k) => k.status === "setuju" && !S.jadwal.some((j) => j.klipId === k.id));

function kalender() {
  const hari = Array.from({ length: 7 }, (_, n) => hariKe(n, 0).slice(0, 10));
  const kepala = hari.map((h, n) => {
    const d = new Date(`${h}T00:00`);
    return `<th scope="col" class="py-3 text-center text-xs font-medium text-on-surface-variant" ${n ? "" : `aria-current="date"`}>${d.toLocaleDateString("id-ID", { weekday: "short" })}
      <span class="mx-auto mt-1 grid size-10 place-items-center rounded-full text-[22px] font-normal ${n ? "text-on-surface" : "bg-primary text-on-primary"}">${d.getDate()}</span></th>`;
  }).join("");
  const baris = S.akun.map((a) => `
    <tr class="border-t border-outline-variant align-top">
      <th scope="row" class="h-28 p-4 text-left font-normal"><span class="block font-medium">${esc(a.nama)}</span><span class="block text-sm text-on-surface-variant">${esc(a.platform)}</span><span class="block text-sm text-on-surface-variant">${esc(a.niche)}</span>
        ${a.terhubung ? `<button type="button" data-aksi="putuskan" data-id="${esc(a.id)}" class="tombol teks -ml-3" aria-label="Putuskan akun ${esc(a.nama)}">Putuskan</button>` : S.jadwal.some((j) => j.akunId === a.id) ? "" : `<button type="button" data-aksi="hapus-akun" data-id="${esc(a.id)}" class="tombol teks -ml-3" aria-label="Hapus akun ${esc(a.nama)}">Hapus</button>`}</th>
      ${hari.map((h) => `<td class="border-l border-outline-variant p-1">${S.jadwal
        .filter((j) => j.akunId === a.id && j.waktu.slice(0, 10) === h)
        .sort((x, y) => x.waktu.localeCompare(y.waktu))
        .map((j) => {
          const tayang = j.status === "diposting";
          return `<button type="button" data-aksi="lihat" data-id="${esc(j.klipId)}" class="lapis mb-1 block min-h-12 w-full rounded-lg p-2 text-left text-sm leading-5 ${tayang ? "bg-tertiary-container text-on-tertiary-container" : "bg-secondary-container"}">
            <span class="block font-medium">${j.waktu.slice(11).replace(":", ".")}${tayang ? " tayang" : ""}</span><span class="line-clamp-3">${esc(cariKlip(j.klipId)?.judul ?? j.judul)}</span></button>`;
        }).join("")}</td>`).join("")}
    </tr>`).join("");
  return `<div class="mt-6 overflow-x-auto rounded-2xl bg-surface-low" tabindex="0" role="region" aria-label="Jadwal tujuh hari per akun">
    <table class="w-full min-w-[64rem] table-fixed border-collapse">
      <thead><tr><th scope="col" class="w-52 p-4 text-left align-bottom text-xs font-medium text-on-surface-variant">Akun</th>${kepala}</tr></thead>
      <tbody>${baris}</tbody>
    </table></div>`;
}

function barisKirim(j) {
  const gagal = j.kirim === "gagal";
  const keadaan = gagal ? `<span class="font-medium text-error">${esc(j.pesan)}</span>`
    : j.kirim === "antre" ? "menunggu giliran diunggah"
    : j.kirim === "mengirim" ? `mengunggah ${j.persen}%`
    : j.status === "diposting" ? "sudah tayang" : `sudah di YouTube, tayang ${tanggal(j.waktu)}`;
  const hapus = (teks) => `<button type="button" data-aksi="hapus-kiriman" data-id="${esc(j.id)}" class="tombol teks">${teks}</button>`;
  return `<li class="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl bg-surface-low px-4 py-3">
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
    return `<li class="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl bg-surface-low px-4 py-3">
      <span class="${lewat ? "text-error" : "text-on-surface-variant"}">${ikon(lewat ? "error" : "schedule")}</span>
      <span class="min-w-0 flex-1 basis-60"><span class="block">${esc(cariKlip(j.klipId)?.judul)}</span><span class="text-sm text-on-surface-variant">${esc(cariAkun(j.akunId)?.nama)}, ${tanggal(j.waktu)}${lewat ? `. <span class="font-medium text-error">Waktunya sudah lewat</span>` : ""}</span></span>
      <span class="flex flex-wrap gap-1"><button type="button" data-aksi="batal" data-id="${esc(j.id)}" class="tombol teks">Batalkan</button>
      <button type="button" data-aksi="diposting" data-id="${esc(j.id)}" class="tombol tonal">${ikon("check")}Tandai sudah tayang</button></span>
    </li>`;
  }).join("");
  return `<div class="px-4 py-6 lg:px-10">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h1 class="text-[28px] leading-9">${bulan(0)} sampai ${bulan(6)}</h1>
      <div class="flex flex-wrap gap-2">
        ${pakaiServer ? `<button type="button" id="hubungkan" data-aksi="hubungkan" class="tombol tonal">${ikon("person_add")}Hubungkan YouTube</button>` : ""}
        <button type="button" id="tambah-akun" data-aksi="buka-akun" class="tombol tonal">${ikon("person_add")}Tambah akun</button>
        ${sisa && S.akun.length ? `<button type="button" id="bagi" data-aksi="bagi" class="tombol penuh">${ikon("shuffle")}Bagikan ${sisa} klip ke akun</button>` : ""}
      </div>
    </div>
    ${S.akun.length ? kalender() : `<p class="mt-6">Belum ada akun. Tambah akun pertama untuk mulai menjadwalkan.</p>`}
    ${otomatis.length ? `<h2 class="mt-8 text-[22px]">Dikirim otomatis</h2>
    <p class="mt-1 mb-4 text-sm text-on-surface-variant">Biarkan Cliper terbuka sampai unggahan selesai. Setelah itu YouTube yang menayangkannya, jadi laptop boleh mati.</p>
    <ul class="grid gap-2">${otomatis.map(barisKirim).join("")}</ul>` : ""}
    <h2 class="mt-8 text-[22px]">Perlu diunggah sendiri</h2>
    <p class="mt-1 mb-4 text-sm text-on-surface-variant">Untuk akun yang belum terhubung. Unggah klipnya, lalu tandai di sini.</p>
    ${isi ? `<ul class="grid gap-2">${isi}</ul>` : `<p>Tidak ada antrean. <a class="font-medium text-primary underline" href="#klip">Tinjau klip</a> lalu jadwalkan.</p>`}
  </div>`;
}

function halamanHasil() {
  const pos = S.jadwal.filter((j) => j.status === "diposting").sort((a, b) => (b.views ?? -1) - (a.views ?? -1));
  if (!pos.length) return kosong("Belum ada hasil", "Tandai klip sebagai sudah tayang di halaman Jadwal, lalu isi jumlah views di sini.");
  const puncak = Math.max(1, ...pos.map((j) => j.views || 0));
  return `<div class="px-4 py-6 lg:px-10">
    <h1 class="text-[28px] leading-9">${angka(pos.reduce((n, j) => n + (j.views || 0), 0))} views dari ${pos.length} postingan</h1>
    <p class="mt-1 text-sm text-on-surface-variant">Isi angkanya sendiri sampai akun tersambung.</p>
    <ul class="mt-6 divide-y divide-outline-variant rounded-2xl bg-surface-low px-4" style="--latar: var(--color-surface-low)">${pos.map((j) => `
      <li class="grid items-center gap-x-8 gap-y-3 py-5 md:grid-cols-[1fr_1fr_9rem]">
        <div class="min-w-0"><p>${esc(cariKlip(j.klipId)?.judul ?? j.judul)}</p><p class="text-sm text-on-surface-variant">${esc(cariAkun(j.akunId)?.nama)}, ${esc(cariAkun(j.akunId)?.platform)}</p></div>
        <div class="h-3 rounded-full bg-surface-high" aria-hidden="true"><div class="h-full rounded-full bg-primary" style="width:${(j.views || 0) / puncak * 100}%"></div></div>
        <label class="kolom"><span class="nama">Views</span><input type="number" min="0" step="1" data-views="${esc(j.id)}" id="views-${esc(j.id)}" value="${j.views ?? ""}" class="isian tabular-nums"></label>
      </li>`).join("")}</ul></div>`;
}

const kosong = (judul, arahan) => `<div class="px-4 py-6 lg:px-10"><h1 class="text-[28px] leading-9">${judul}</h1><p class="mt-2 max-w-prose">${arahan}</p></div>`;

const HALAMAN = { klip: halamanKlip, jadwal: halamanJadwal, hasil: halamanHasil };

function gambar() {
  const rute = HALAMAN[location.hash.slice(1)] ? location.hash.slice(1) : "klip";
  const fokus = document.activeElement?.id;
  const gulir = $("#panel")?.scrollTop;
  $("#isi").innerHTML = HALAMAN[rute]();
  if (gulir && $("#panel")) $("#panel").scrollTop = gulir;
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

const AKSI = {
  pilih(d) {
    klipAktif = d.id;
    gambar();
    // Di layar sempit panel ada di bawah naskah.
    if (!matchMedia("(min-width: 64rem)").matches) $("#panel").scrollIntoView();
  },
  loncat(d) {
    klipAktif = d.id;
    gambar();
    if (matchMedia("(min-width: 64rem)").matches) document.getElementById(`tanda-${d.id}`)?.scrollIntoView({ block: "center" });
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
  const kunci = e.target.dataset?.jeda;
  if (kunci) jedaTerbuka[e.target.open ? "add" : "delete"](kunci);
}, true);

document.addEventListener("input", (e) => {
  if (e.target.id === "caption") { cariKlip(klipAktif).caption = e.target.value; simpan(); }
});

document.addEventListener("change", (e) => {
  const t = e.target;
  if (t.id === "sumber") { sumberAktif = t.value; klipAktif = null; gambar(); }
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
    return { ...d, id, sumberId: nama, caption: ada?.caption ?? d.judul, status: ada?.status ?? "baru" };
  });
  // Klip lama dari video yang sama dipertahankan hanya bila sudah punya jadwal.
  const idBaruSemua = new Set(baru.map((k) => k.id));
  S.klip = S.klip.filter((k) => !idBaruSemua.has(k.id)
    && (k.sumberId !== nama || S.jadwal.some((j) => j.klipId === k.id))).concat(baru);
  S.sumber = S.sumber.filter((s) => s.id !== nama).concat({ id: nama, nama, durasi, naskah });
  sumberAktif = nama;
  klipAktif = baru[0].id;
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

async function bukaDialogProses() {
  try {
    await isiPilihanVideo($("#pilih-video").value);
    $("#dialog-proses").showModal();
  } catch (e) { pesan(e.message); }
}

$("#unggah").addEventListener("click", () => $("#berkas-video").click());
$("#berkas-video").addEventListener("change", (e) => {
  const berkas = e.target.files[0];
  e.target.value = "";
  if (!berkas) return;
  const tombol = $("#unggah");
  const selesai = (teks) => {
    tombol.disabled = $("#mulai-proses").disabled = false;
    tombol.textContent = "Unggah video lain";
    pesan(teks);
  };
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
    try { await isiPilihanVideo(d.nama); selesai("Video diunggah"); } catch (salah) { selesai(salah.message); }
  };
  x.send(berkas);
});

$("#ambil-tautan").addEventListener("click", async () => {
  const kolom = $("#tautan");
  if (!kolom.value.trim()) { pesan("Tempel tautan YouTube dulu."); return kolom.focus(); }
  try {
    const status = await api("/api/video/tautan", { tautan: kolom.value });
    kolom.value = "";
    $("#dialog-proses").close();
    tampilProses(status);
    pantauProses();
  } catch (e) { pesan(e.message); }
});
$("#tautan").addEventListener("keydown", (e) => {
  // Enter di kolom ini berarti ambil video, bukan mulai memproses video yang terpilih.
  if (e.key === "Enter") { e.preventDefault(); $("#ambil-tautan").click(); }
});

async function mulaiProses(f) {
  try {
    const status = await api("/api/proses", { ...f, jumlah: Number(f.jumlah) });
    $("#dialog-proses").close();
    tampilProses(status);
    pantauProses();
  } catch (e) { pesan(e.message); }
}

function tampilProses(p) {
  $("#proses").hidden = false;
  $("#buka").disabled = p.jalan;
  const batang = $("#proses-batang");
  batang.hidden = !p.jalan;
  const tombol = $("#proses-tombol");
  tombol.textContent = p.jalan ? "Batalkan" : "Tutup";
  tombol.onclick = p.jalan
    ? async () => { try { await api("/api/proses/batal", {}); } catch (e) { pesan(e.message); } }
    : () => { $("#proses").hidden = true; };
  if (!p.jalan) {
    $("#proses-teks").textContent = p.pesan;
    return;
  }
  const klip = `klip ${Math.min(p.selesai + 1, p.jumlah)} dari ${p.jumlah}`;
  const tahap = {
    mulai: "bersiap",
    unduh: `mengambil video dari YouTube, ${p.persen}%`,
    model: "mengunduh model suara, sekitar 480 MB. Hanya sekali",
    audio: "mengambil suara dari video",
    teks: `mengubah suara jadi teks, ${p.persen}%`,
    momen: "memilih momen",
    wajah: `mencari wajah di ${klip}`,
    potong: `memotong ${klip}`,
    selesai: "menyimpan hasil",
  }[p.tahap] || "memproses";
  $("#proses-teks").textContent = `${p.video ? `${p.video}: ` : ""}${tahap}${p.pesan ? `. ${p.pesan}` : ""}`;
  if (["unduh", "teks"].includes(p.tahap)) batang.value = p.persen;
  else if (["wajah", "potong"].includes(p.tahap)) batang.value = p.selesai / p.jumlah * 100;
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
    if (p.akhir === "batal") return pesan("Proses dibatalkan");
    if (p.akhir === "gagal") return tampilProses({ jalan: false, pesan: `${p.video ? `${p.video} gagal diproses. ` : ""}${p.galat}` });
    if (p.jenis === "unduh") {
      await isiPilihanVideo(p.hasil);
      pesan("Video sudah diambil. Atur pilihannya, lalu mulai proses.");
      if (!$("#dialog-proses").open) $("#dialog-proses").showModal();
      return;
    }
    const n = await muatHasil(p.video);
    location.hash = "klip";
    ubah(`${n} klip selesai dibuat`);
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
  for (const h of semua) {
    pasangHasil(h.nama, h.daftar, h.kata, (d) => `tayang/${encodeURIComponent(h.nama)}/${encodeURIComponent(d.file)}?v=${h.versi}`);
  }
  simpan();
  gambar();
}

async function sambungServer() {
  if (!location.protocol.startsWith("http")) return;
  try {
    await api("/api/video");
  } catch { return muatTayangan(); }
  pakaiServer = true;
  $("#buka .ikon").textContent = "movie";
  $("#buka span:last-child").textContent = "Proses video";
  try {
    for (const nama of await api("/api/hasil")) await muatHasil(nama);
    pasangPosting(await api("/api/posting"));
    if ((await api("/api/proses")).jalan) pantauProses();
  } catch (e) { pesan(e.message); }
  gambar();
}

const kabar = new URLSearchParams(location.search).get("kabar");
if (kabar) {
  pesan(kabar);
  history.replaceState(null, "", location.pathname + location.hash);
}
window.addEventListener("hashchange", () => { gambar(); window.scrollTo(0, 0); });
gambar();
sambungServer();
