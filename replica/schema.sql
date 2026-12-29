-- Cliper: satu pengguna, jadi belum ada kolom pemilik. Kalau login dibuat, tambahkan user_id.
-- Tabel YouTube Studio dan AI Shorts dibuat saat fiturnya dikerjakan.
-- Hanya server Cliper yang mengakses database. RLS menyala tanpa policy,
-- sehingga kunci publik Supabase tidak bisa membaca atau mengubah apa pun.

create function set_diubah() returns trigger language plpgsql as $$
begin
  new.updated_at = now();
  return new;
end $$;

create table video (
  id uuid primary key default gen_random_uuid(),
  nama text not null,
  berkas text unique,
  ukuran bigint check (ukuran > 0),
  durasi numeric check (durasi > 0),
  tautan text, -- terisi bila video diambil dari tautan
  bahasa text not null default 'id',
  kata jsonb not null default '[]',
  status text not null default 'mengunggah' check (status in ('mengunggah','siap','gagal')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on video (created_at desc);

create table pekerjaan (
  id uuid primary key default gen_random_uuid(),
  video_id uuid not null references video(id) on delete cascade,
  jenis text not null check (jenis in ('proses','render')),
  pilihan jsonb not null default '{}',
  tahap smallint not null default 0 check (tahap between 0 and 3),
  persen smallint not null default 0 check (persen between 0 and 100),
  status text not null default 'antre'
    check (status in ('antre','jalan','selesai','gagal','batal')),
  pesan text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on pekerjaan (video_id);
-- Laptop hanya kuat memproses satu video dalam satu waktu.
create unique index satu_pekerjaan_aktif on pekerjaan ((true))
  where status in ('antre','jalan');

create table klip (
  id uuid primary key default gen_random_uuid(),
  video_id uuid not null references video(id) on delete cascade,
  berkas text not null unique,
  judul text not null,
  hook text not null default '',
  caption text not null default '',
  segmen jsonb not null, -- [{"awal": 24.4, "akhir": 47.8}]
  durasi numeric not null check (durasi > 0),
  skor numeric not null default 0,
  mode text not null default 'blur' check (mode in ('blur','crop','wajah')),
  status text not null default 'baru' check (status in ('baru','setuju','tolak')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on klip (video_id, created_at);

create table akun (
  id uuid primary key default gen_random_uuid(),
  nama text not null,
  platform text not null,
  niche text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table jadwal (
  id uuid primary key default gen_random_uuid(),
  klip_id uuid not null references klip(id) on delete cascade,
  -- Akun yang masih punya riwayat posting tidak boleh terhapus diam-diam.
  akun_id uuid not null references akun(id) on delete restrict,
  waktu timestamptz not null,
  status text not null default 'antre'
    check (status in ('antre','mengirim','diposting','gagal')),
  id_luar text unique, -- nomor kiriman dari layanan posting
  views integer check (views >= 0),
  pesan text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (klip_id, akun_id)
);
create index on jadwal (akun_id);
create index on jadwal (status, waktu);

create trigger diubah before update on video for each row execute function set_diubah();
create trigger diubah before update on pekerjaan for each row execute function set_diubah();
create trigger diubah before update on klip for each row execute function set_diubah();
create trigger diubah before update on akun for each row execute function set_diubah();
create trigger diubah before update on jadwal for each row execute function set_diubah();

alter table video enable row level security;
alter table pekerjaan enable row level security;
alter table klip enable row level security;
alter table akun enable row level security;
alter table jadwal enable row level security;
