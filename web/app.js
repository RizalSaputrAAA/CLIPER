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

function dataContoh() {
  const klip = [
    ["Kenapa warung kopi yang ramai tetap bisa bangkrut?", 74, 31.4, 6.1, "Kenapa warung kopi yang ramai tetap bisa bangkrut? Karena ramai belum tentu untung. Banyak pemilik menghitung uang masuk, tapi lupa menghitung sewa, gaji, dan bahan yang terbuang.", "setuju"],
    ["3 kesalahan waktu menentukan harga jual", 312, 28.2, 5.4, "3 kesalahan waktu menentukan harga jual. Pertama, cuma ikut harga tetangga. Kedua, tenaga sendiri tidak dihitung. Ketiga, takut menaikkan harga padahal bahan sudah naik.", "setuju"],
    ["Jangan pinjam modal sebelum tahu angka ini", 655, 34.8, 4.7, "Jangan pinjam modal sebelum tahu angka ini. Hitung dulu berapa gelas yang harus terjual setiap hari supaya cicilan aman. Kalau angkanya tidak masuk akal, tunda dulu.", "baru"],
    ["Gimana cara dapat pelanggan pertama?", 948, 26.5, 4.2, "Gimana cara dapat pelanggan pertama? Mulai dari orang yang lewat setiap hari. Sapa, kasih coba, lalu ingat namanya.", "baru"],
  ].map(([judul, mulai, durasi, skor, teks, status], i) => ({
    id: `c${i + 1}`, sumberId: "contoh", file: `klip_${i + 1}.mp4`,
    judul, caption: judul, mulai, durasi, skor, teks, status,
  }));
  return {
    contoh: true,
    sumber: [{
      id: "contoh", nama: "obrolan-warung-kopi", durasi: 1230,
      naskah: [
        { awal: 48, teks: "Selamat datang lagi di obrolan warung. Hari ini kita duduk bareng pemilik kedai yang sudah jalan enam tahun. Langsung saja ya, ada satu hal yang sering ditanyakan orang." },
        { awal: 106, teks: "Dulu saya juga begitu. Setiap malam laci penuh, rasanya aman. Begitu akhir bulan dicek, ternyata sisanya hampir tidak ada." },
        { awal: 341, teks: "Saya sendiri baru berani menaikkan harga setelah dua tahun. Ternyata pelanggan tetap datang, karena yang mereka cari bukan cuma murah." },
        { awal: 975, teks: "Oke, itu dulu obrolan kita. Sampai jumpa di episode berikutnya." },
      ],
    }],
    klip,
    akun: [
      { id: "a1", nama: "Hitung Untung", platform: "YouTube Shorts", niche: "Keuangan usaha kecil" },
      { id: "a2", nama: "Cerita Warung", platform: "Instagram Reels", niche: "Kisah pemilik usaha" },
      { id: "a3", nama: "Modal Berani", platform: "TikTok", niche: "Tips memulai usaha" },
    ],
    jadwal: [
      { id: "j1", klipId: "c1", akunId: "a1", waktu: hariKe(-1, 19), status: "diposting", views: 1840 },
      { id: "j2", klipId: "c1", akunId: "a3", waktu: hariKe(-1, 20), status: "diposting", views: 3120 },
      { id: "j3", klipId: "c2", akunId: "a2", waktu: hariKe(1, 19), status: "antre", views: null },
    ],
  };
}

function muat() {
  try {
    const d = JSON.parse(localStorage.getItem(KUNCI));
    if (d && Array.isArray(d.klip) && Array.isArray(d.sumber)) {
      if (d.contoh) d.sumber = dataContoh().sumber;
      return d;
    }
  } catch { /* data rusak: mulai dari contoh */ }
  return dataContoh();
}

let S = muat();
let sumberAktif = S.sumber[0]?.id;
let klipAktif = S.klip.find((k) => k.sumberId === sumberAktif)?.id;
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
  $("#pesan").style.opacity = 1;
  clearTimeout(tundaPesan);
  tundaPesan = setTimeout(() => { $("#pesan").style.opacity = 0; }, 4500);
}

const cariKlip = (id) => S.klip.find((k) => k.id === id);
const cariAkun = (id) => S.akun.find((a) => a.id === id);
const namaStatus = { baru: "Belum ditinjau", setuju: "Disetujui", tolak: "Ditolak" };

function keterangan(k) {
  const j = S.jadwal.filter((x) => x.klipId === k.id);
  const tayang = j.filter((x) => x.status === "diposting").length;
  const antre = j.filter((x) => x.status === "antre").sort((a, b) => a.waktu.localeCompare(b.waktu));
  if (antre.length) return `Terjadwal ${tanggal(antre[0].waktu)}`;
  return tayang ? `Tayang di ${tayang} akun` : namaStatus[k.status];
}

// Halaman klip

const jedaTerbuka = new Set();

function paragraf(p) {
  return `<span class="pt-0.5 text-right text-sm leading-loose tabular-nums text-secondary">${jam(p.awal)}</span><p class="min-w-0 break-words">${esc(p.teks)}</p>`;
}

function kutipan(k, nomor) {
  return `<span class="pt-0.5 text-right text-sm leading-loose font-bold tabular-nums">${jam(k.mulai)}</span>
    <div class="min-w-0 scroll-mt-24 break-words" id="kutipan-${esc(k.id)}">
      <p><mark role="button" tabindex="0" id="tanda-${esc(k.id)}" data-aksi="pilih" data-id="${esc(k.id)}" aria-pressed="${k.id === klipAktif}" class="${k.status === "tolak" ? "ditolak" : ""}">${esc(k.teks)}</mark></p>
      <p class="text-sm ${k.status === "baru" ? "text-secondary" : "font-semibold"}">Klip ${nomor}, ${Math.round(k.durasi)} detik. ${keterangan(k)}.</p>
    </div>`;
}

// Hanya paragraf yang menempel ke klip yang tampil, supaya video panjang tetap mudah dibaca.
function selaNaskah(isi, kunci) {
  if (isi.length <= 3) return isi.map(paragraf).join("");
  const tengah = isi.slice(1, -1);
  return `${paragraf(isi[0])}
    <details class="col-span-2" data-jeda="${esc(kunci)}" ${jedaTerbuka.has(kunci) ? "open" : ""}>
      <summary class="btn btn-sm ml-18">Bagian ${jam(tengah[0].awal)} sampai ${jam(isi.at(-1).awal)}</summary>
      <div class="mt-6 grid grid-cols-[3.5rem_minmax(0,1fr)] gap-x-4 gap-y-6">${tengah.map(paragraf).join("")}</div>
    </details>
    ${paragraf(isi.at(-1))}`;
}

function naskah(sumber, daftar) {
  const sisa = [...(sumber.naskah || [])];
  const ambil = (batas) => {
    const n = sisa.findIndex((p) => p.awal >= batas);
    return sisa.splice(0, n < 0 ? sisa.length : n);
  };
  return daftar.map((k, i) => selaNaskah(ambil(k.mulai), `${sumber.id}-${i}`) + kutipan(k, i + 1)).join("")
    + selaNaskah(ambil(Infinity), `${sumber.id}-akhir`);
}

function pratinjau(k) {
  const alamat = berkasVideo.get(k.id);
  if (alamat) return `<video controls playsinline src="${alamat}" class="mx-auto aspect-[9/16] w-52 rounded-box bg-neutral"></video>`;
  const kata = k.teks.split(" ").slice(0, 4);
  return `<div class="mx-auto flex aspect-[9/16] w-52 flex-col justify-end rounded-box bg-neutral p-4 text-center text-neutral-content">
      <p class="mb-14 text-xl font-bold leading-tight">${kata.map((w, i) => i === 1 ? `<span class="text-primary">${esc(w)}</span>` : esc(w)).join(" ")}</p>
      <p class="text-sm">${S.contoh ? "Klip contoh, tanpa video" : "Buka lagi folder hasil untuk memutar video"}</p>
    </div>`;
}

function tindakan(k) {
  if (k.status === "tolak") return `<button type="button" id="kembalikan" data-aksi="status" data-nilai="baru" class="btn mt-5 w-full">Kembalikan klip</button>`;
  const setuju = k.status === "setuju";
  const lain = `${setuju
    ? `<button type="button" id="setuju" data-aksi="status" data-nilai="baru" class="btn btn-ghost">Batalkan persetujuan</button>`
    : `<button type="button" id="setuju" data-aksi="status" data-nilai="setuju" class="btn btn-ghost">Setujui saja</button>`}
    <button type="button" id="tolak" data-aksi="status" data-nilai="tolak" class="btn btn-ghost">Tolak</button>`;
  if (!S.akun.length) {
    return `<button type="button" data-aksi="buka-akun" class="btn btn-primary mt-5 w-full">Tambah akun untuk menjadwalkan</button><div class="mt-2 flex justify-center gap-1">${lain}</div>`;
  }
  return `<form data-form="jadwal" class="mt-4 grid gap-4">
      <label class="font-semibold">Akun<select name="akun" class="select mt-2 w-full font-normal">${S.akun.map((a) => `<option value="${esc(a.id)}">${esc(a.nama)}, ${esc(a.platform)}</option>`).join("")}</select></label>
      <label class="font-semibold">Waktu<input name="waktu" type="datetime-local" required value="${hariKe(1, 19)}" class="input mt-2 w-full font-normal"></label>
      <button class="btn btn-primary">${setuju ? "Jadwalkan" : "Setujui dan jadwalkan"}</button>
    </form>
    <div class="mt-2 flex justify-center gap-1">${lain}</div>`;
}

function panel(k, daftar) {
  const i = daftar.indexOf(k);
  const geser = (tujuan, teks, id) => `<button type="button" id="${id}" class="btn btn-ghost btn-sm" ${tujuan ? `data-aksi="loncat" data-id="${esc(tujuan.id)}"` : "disabled"}>${teks}</button>`;
  const jadwal = S.jadwal.filter((j) => j.klipId === k.id);
  return `
    <div class="mx-auto max-w-md">
      <div class="flex items-center justify-between">
        ${geser(daftar[i - 1], "Sebelumnya", "mundur")}
        <h2 class="font-bold">Klip ${i + 1} dari ${daftar.length}</h2>
        ${geser(daftar[i + 1], "Berikutnya", "maju")}
      </div>
      <div class="mt-4">${pratinjau(k)}</div>
      <div class="mt-5 flex items-center justify-between"><label class="font-semibold" for="caption">Caption</label>
        <button type="button" id="salin" data-aksi="salin" class="btn btn-ghost btn-sm">Salin</button></div>
      <textarea id="caption" rows="3" class="textarea mt-1 w-full text-base">${esc(k.caption)}</textarea>
      ${jadwal.length ? `<ul class="mt-4 text-sm">${jadwal.map((j) => `<li class="py-0.5"><span class="font-semibold">${esc(cariAkun(j.akunId)?.nama)}</span>, ${j.status === "diposting" ? "sudah tayang" : tanggal(j.waktu)}</li>`).join("")}</ul>` : ""}
      ${tindakan(k)}
    </div>`;
}

function halamanKlip() {
  const sumber = S.sumber.find((s) => s.id === sumberAktif);
  if (!sumber) return kosong("Belum ada klip", "Jalankan main.py, lalu buka folder hasil yang dibuatnya.");
  const daftar = S.klip.filter((k) => k.sumberId === sumber.id).sort((a, b) => a.mulai - b.mulai);
  const k = daftar.find((x) => x.id === klipAktif) || daftar[0];
  if (!k) return kosong("Folder ini tidak berisi klip", "Jalankan main.py lagi, lalu buka folder hasilnya.");
  klipAktif = k.id;
  const belum = daftar.filter((x) => x.status === "baru").length;
  const judul = S.sumber.length > 1
    ? `<h1 class="sr-only">${esc(sumber.nama)}</h1><select id="sumber" aria-label="Pilih video" class="select w-auto max-w-full text-lg font-bold">${S.sumber.map((s) => `<option value="${esc(s.id)}" ${s.id === sumber.id ? "selected" : ""}>${esc(s.nama)}</option>`).join("")}</select>`
    : `<h1 class="min-w-0 text-xl font-bold break-words">${esc(sumber.nama)}</h1>`;
  return `
    <div class="grid lg:grid-cols-[minmax(0,1fr)_25rem]">
      <section class="px-4 py-8 lg:px-8" aria-label="Naskah video">
        <div class="mx-auto max-w-3xl">
          <div class="flex flex-wrap items-baseline justify-between gap-3 sm:pl-18">${judul}
            <p class="text-secondary">${Math.max(1, Math.round(sumber.durasi / 60))} menit, ${daftar.length} klip, ${belum ? `${belum} belum ditinjau` : "semua sudah ditinjau"}</p></div>
          <div class="mt-6 grid grid-cols-[3.5rem_minmax(0,1fr)] gap-x-4 gap-y-6 text-lg leading-loose">${naskah(sumber, daftar)}</div>
        </div>
      </section>
      <aside id="panel" aria-label="Klip terpilih" class="bg-base-200 px-4 py-6 lg:sticky lg:top-16 lg:h-[calc(100vh-4rem)] lg:overflow-y-auto lg:px-8">${panel(k, daftar)}</aside>
    </div>`;
}

const tanggal = (w) => new Date(w).toLocaleString("id-ID", { weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
const belumTerjadwal = () => S.klip.filter((k) => k.status === "setuju" && !S.jadwal.some((j) => j.klipId === k.id));

function trek() {
  const hari = Array.from({ length: 7 }, (_, n) => hariKe(n, 0).slice(0, 10));
  const kepala = hari.map((h, n) => {
    const d = new Date(`${h}T00:00`);
    return `<th scope="col">${n ? `${d.toLocaleDateString("id-ID", { weekday: "short" })} ${d.getDate()}` : "Hari ini"}</th>`;
  }).join("");
  const baris = S.akun.map((a) => `
    <tr class="align-top">
      <th scope="row" class="h-28 pl-0"><span class="block font-bold">${esc(a.nama)}</span><span class="block font-normal text-secondary">${esc(a.platform)}</span><span class="block text-sm font-normal text-secondary">${esc(a.niche)}</span>
        ${S.jadwal.some((j) => j.akunId === a.id) ? "" : `<button type="button" data-aksi="hapus-akun" data-id="${esc(a.id)}" class="btn btn-ghost btn-sm -ml-3" aria-label="Hapus akun ${esc(a.nama)}">Hapus</button>`}</th>
      ${hari.map((h) => `<td class="p-1.5">${S.jadwal
        .filter((j) => j.akunId === a.id && j.waktu.slice(0, 10) === h)
        .sort((x, y) => x.waktu.localeCompare(y.waktu))
        .map((j) => {
          const tayang = j.status === "diposting";
          return `<button type="button" data-aksi="lihat" data-id="${esc(j.klipId)}" class="mb-1 min-h-11 w-full cursor-pointer rounded-field p-2 text-left text-sm leading-snug hover:bg-primary ${tayang ? "bg-base-200 text-secondary hover:text-base-content" : "bg-accent"}">
            <span class="block font-bold">${j.waktu.slice(11).replace(":", ".")}${tayang ? " tayang" : ""}</span><span class="line-clamp-3">${esc(cariKlip(j.klipId)?.judul)}</span></button>`;
        }).join("")}</td>`).join("")}
    </tr>`).join("");
  return `<div class="mt-6 overflow-x-auto" tabindex="0" role="region" aria-label="Jadwal tujuh hari per akun">
    <table class="table min-w-[64rem] table-fixed text-base">
      <thead><tr class="text-base-content"><th scope="col" class="w-48 pl-0">Akun</th>${kepala}</tr></thead>
      <tbody>${baris}</tbody>
    </table></div>`;
}

function halamanJadwal() {
  const kini = lokal(new Date());
  const antre = S.jadwal.filter((j) => j.status === "antre").sort((a, b) => a.waktu.localeCompare(b.waktu));
  const sisa = belumTerjadwal().length;
  const bulan = (n) => new Date(hariKe(n, 0)).toLocaleDateString("id-ID", { day: "numeric", month: "long" });
  const isi = antre.map((j) => `
    <li class="flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-base-300 py-3">
      <span class="basis-72 ${j.waktu < kini ? "text-error" : ""}">${tanggal(j.waktu)}${j.waktu < kini ? `<span class="block font-semibold">Waktunya sudah lewat</span>` : ""}</span>
      <span class="min-w-0 flex-1 basis-60"><span class="block font-semibold">${esc(cariKlip(j.klipId)?.judul)}</span><span class="text-secondary">${esc(cariAkun(j.akunId)?.nama)}, ${esc(cariAkun(j.akunId)?.platform)}</span></span>
      <span class="flex gap-1"><button type="button" data-aksi="diposting" data-id="${esc(j.id)}" class="btn">Tandai sudah tayang</button>
      <button type="button" data-aksi="batal" data-id="${esc(j.id)}" class="btn btn-ghost">Batalkan</button></span>
    </li>`).join("");
  return `<div class="px-4 py-8 lg:px-8">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h1 class="text-xl font-bold">${bulan(0)} sampai ${bulan(6)}</h1>
      <div class="flex flex-wrap gap-2">
        <button type="button" id="tambah-akun" data-aksi="buka-akun" class="btn">Tambah akun</button>
        ${sisa && S.akun.length ? `<button type="button" id="bagi" data-aksi="bagi" class="btn btn-primary">Bagikan ${sisa} klip ke akun</button>` : ""}
      </div>
    </div>
    ${S.akun.length ? trek() : `<p class="mt-6">Belum ada akun. Tambah akun pertama untuk mulai menjadwalkan.</p>`}
    <h2 class="mt-10 text-lg font-bold">Perlu diunggah</h2>
    <p class="mt-1 mb-4 max-w-prose text-secondary">Posting otomatis belum tersambung. Unggah klipnya sendiri, lalu tandai di sini.</p>
    ${isi ? `<ul class="border-b border-base-300">${isi}</ul>` : `<p>Tidak ada antrean. <a class="link" href="#klip">Tinjau klip</a> lalu jadwalkan.</p>`}
  </div>`;
}

function halamanHasil() {
  const pos = S.jadwal.filter((j) => j.status === "diposting").sort((a, b) => (b.views ?? -1) - (a.views ?? -1));
  if (!pos.length) return kosong("Belum ada hasil", "Tandai klip sebagai sudah tayang di halaman Jadwal, lalu isi jumlah views di sini.");
  const puncak = Math.max(1, ...pos.map((j) => j.views || 0));
  return `<div class="px-4 py-8 lg:px-8">
    <h1 class="text-xl font-bold">${angka(pos.reduce((n, j) => n + (j.views || 0), 0))} views dari ${pos.length} postingan</h1>
    <p class="mt-1 text-secondary">Isi angkanya sendiri sampai akun tersambung.</p>
    <ul class="mt-6 border-b border-base-300">${pos.map((j) => `
      <li class="grid items-center gap-x-8 gap-y-3 border-t border-base-300 py-4 md:grid-cols-[1fr_1fr_9rem]">
        <div class="min-w-0"><p class="font-semibold">${esc(cariKlip(j.klipId)?.judul)}</p><p class="text-secondary">${esc(cariAkun(j.akunId)?.nama)}, ${esc(cariAkun(j.akunId)?.platform)}</p></div>
        <div class="h-4" aria-hidden="true"><div class="h-full bg-neutral" style="width:${(j.views || 0) / puncak * 100}%"></div></div>
        <label class="text-sm text-secondary">Views<input type="number" min="0" step="1" data-views="${esc(j.id)}" id="views-${esc(j.id)}" value="${j.views ?? ""}" class="input mt-1 w-full text-base tabular-nums text-base-content"></label>
      </li>`).join("")}</ul></div>`;
}

const kosong = (judul, arahan) => `<div class="px-4 py-8 lg:px-8"><h1 class="text-xl font-bold">${judul}</h1><p class="mt-2 max-w-prose">${arahan}</p></div>`;

const HALAMAN = { klip: halamanKlip, jadwal: halamanJadwal, hasil: halamanHasil };

function gambar() {
  const rute = HALAMAN[location.hash.slice(1)] ? location.hash.slice(1) : "klip";
  const fokus = document.activeElement?.id;
  const tanda = S.contoh ? `<p class="border-b border-base-300 px-4 py-2 text-sm lg:px-8">Ini data contoh. Buka folder hasil untuk menggantinya dengan klip Anda.</p>` : "";
  const gulir = $("#panel")?.scrollTop;
  $("#isi").innerHTML = tanda + HALAMAN[rute]();
  if (gulir && $("#panel")) $("#panel").scrollTop = gulir;
  document.querySelectorAll(".tab").forEach((a) => {
    const aktif = a.hash === `#${rute}`;
    a.classList.toggle("tab-active", aktif);
    a.classList.toggle("font-bold", aktif);
    if (aktif) a.setAttribute("aria-current", "page");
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
    if (matchMedia("(min-width: 64rem)").matches) document.getElementById(`kutipan-${d.id}`).scrollIntoView({ block: "center" });
  },
  "buka-akun"() { $("#dialog-akun").showModal(); },
  "tutup-akun"() { $("#dialog-akun").close(); },
  lihat(d) {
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
  bagi() {
    const daftar = belumTerjadwal();
    // Akun dengan jadwal paling sedikit mendapat giliran lebih dulu.
    const beban = (a) => S.jadwal.filter((j) => j.akunId === a.id).length;
    for (const k of daftar) {
      const akun = [...S.akun].sort((a, b) => beban(a) - beban(b))[0];
      let n = 1;
      while (S.jadwal.some((j) => j.akunId === akun.id && j.waktu.slice(0, 10) === hariKe(n, 19).slice(0, 10))) n++;
      tambahJadwal(k.id, akun.id, hariKe(n, 19));
    }
    ubah(`${daftar.length} klip dijadwalkan`);
  },
};

document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-aksi]");
  if (t) AKSI[t.dataset.aksi](t.dataset);
});

document.addEventListener("keydown", (e) => {
  if (e.target.matches("mark") && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); e.target.click(); }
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

// Membaca folder buatan main.py

$("#buka").addEventListener("click", () => $("#folder").click());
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
    if (!Array.isArray(daftar) || !daftar.length) throw new Error("daftar kosong");
    const kata = ambil("transkrip.json") ? JSON.parse(await ambil("transkrip.json").text()) : [];

    const nama = jalur.split("/").pop().replace(/^hasil_/, "");
    const durasi = Math.max(1, kata.at(-1)?.akhir || 0, ...daftar.map((d) => d.mulai + d.durasi));
    const naskah = susunNaskah(kata, daftar);

    if (S.contoh) S = { contoh: false, sumber: [], klip: [], akun: [], jadwal: [] };
    const lama = new Map(S.klip.map((k) => [k.id, k]));
    const baru = daftar.map((d) => {
      const id = `${nama}@${d.mulai}+${d.durasi}`;
      const ada = lama.get(id);
      if (berkasVideo.has(id)) URL.revokeObjectURL(berkasVideo.get(id));
      berkasVideo.delete(id);
      const video = ambil(d.file);
      if (video) berkasVideo.set(id, URL.createObjectURL(video));
      return { ...d, id, sumberId: nama, caption: ada?.caption ?? d.judul, status: ada?.status ?? "baru" };
    });
    // Klip lama dari video yang sama dipertahankan hanya bila sudah punya jadwal.
    const idBaruSemua = new Set(baru.map((k) => k.id));
    S.klip = S.klip.filter((k) => !idBaruSemua.has(k.id)
      && (k.sumberId !== nama || S.jadwal.some((j) => j.klipId === k.id))).concat(baru);
    S.sumber = S.sumber.filter((s) => s.id !== nama).concat({ id: nama, nama, durasi, naskah });
    sumberAktif = nama;
    klipAktif = baru[0].id;
    location.hash = "klip";
    ubah(`${baru.length} klip dibuka`);
  } catch {
    pesan("Isi folder tidak bisa dibaca. Jalankan main.py lagi, lalu buka folder hasilnya.");
  }
});

window.addEventListener("hashchange", () => { gambar(); window.scrollTo(0, 0); });
gambar();
