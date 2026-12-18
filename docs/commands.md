# Referensi perintah

Daftar lengkap perintah dan opsi `gitclaim`. Ringkasan dan contoh pemakaian ada di
[README](../README.md); `gitclaim <perintah> --help` menampilkan teks yang sama di terminal.

## Opsi global

Ditulis sebelum nama perintah, mis. `gitclaim --no-config scan`.

| Opsi | Keterangan |
| --- | --- |
| `--version` | tampilkan versi gitclaim lalu keluar |
| `--no-config` | abaikan .gitclaim.toml dan config user |
| `--color` `{auto,always,never}` | warna output (default auto: hanya di terminal, NO_COLOR dihormati) |

## Opsi bersama

Beberapa kelompok opsi dipakai lebih dari satu perintah. Tiap perintah di bawah menyebut kelompok
yang diterimanya; opsi dari kelompok lain ditolak.

### Pola

Dipakai `scan`, `show`, `rewrite`, `mailmap`, `clean-msg`, `doctor`, dan `patterns`.

| Opsi | Keterangan |
| --- | --- |
| `--patterns` `PATTERNS` | file .toml pola tambahan (bisa berkali-kali) |
| `--include-bots` | ikut proses bot non-AI (dependabot, github-actions, dll) |
| `--only` `TOOL` | hanya proses tool ini (koma atau berkali-kali), mis. --only claude,copilot |
| `--exclude` `TOOL` | lewati tool ini |

Nama tool tidak peka huruf besar/kecil. Kalau `--only` dan `--exclude` tidak menyisakan satu tool pun, perintah berhenti dengan pesan, bukan diam-diam tidak mendeteksi apa-apa.

### Rentang

Dipakai `scan`, `rewrite`, dan `mailmap`. `--no-tags` hanya untuk `scan` dan `rewrite`.

| Opsi | Keterangan |
| --- | --- |
| `--range` `REV` | batasi ke rev-range (mis. main~20..main) atau ke branch tertentu; nama branch boleh berkali-kali, mis. --range main --range dev (default: semua branch & tag lokal) |
| `--since` `TANGGAL` | hanya commit/tag sejak tanggal ini: ISO 8601 (2026-01-31), @unix, umur relatif (12h, 30d, 2w, 1y, atau "2 minggu lalu"), atau today/yesterday (hari-ini/kemarin) |
| `--until` `TANGGAL` | hanya commit/tag sampai tanggal ini (inklusif); tanggal tanpa jam berarti sampai akhir hari itu |
| `--no-tags` | jangan ubah tagger/pesan tag annotated (target tag tetap ikut commit baru) |

### Bagian yang diubah

Dipakai `scan`, `show`, dan `rewrite`. Keduanya tidak bisa dipakai bersamaan.

| Opsi | Keterangan |
| --- | --- |
| `--identities-only` | hanya ganti author/committer/tagger AI, pesan commit tidak disentuh |
| `--messages-only` | hanya bersihkan pesan (trailer, baris, prefix), identitas tidak diganti |

### Identitas

Dipakai `scan`, `show`, `rewrite`, `mailmap`, dan `doctor`.

| Opsi | Keterangan |
| --- | --- |
| `--name` `NAME` | nama pengganti (default: git config user.name) |
| `--email` `EMAIL` | email pengganti (default: git config user.email) |

## `scan`

Lapor commit yang ada jejak AI (read-only).

Opsi bersama: [pola](#pola), [rentang](#rentang), [bagian yang diubah](#bagian-yang-diubah), [identitas](#identitas).

| Argumen / opsi | Keterangan |
| --- | --- |
| `--format` `{text,json,markdown,csv}` | format output |
| `--json` | sama dengan --format json |
| `--summary` | ringkasan per tool AI saja |
| `--check` | exit code 1 kalau ada jejak AI (untuk CI) |
| `-o`, `--output` `FILE` | tulis laporan ke file, bukan ke layar |
| `-q`, `--quiet` | tanpa output; pakai bersama --check |

## `show`

Tampilkan perubahan untuk satu commit (read-only).

Opsi bersama: [pola](#pola), [bagian yang diubah](#bagian-yang-diubah), [identitas](#identitas).

| Argumen / opsi | Keterangan |
| --- | --- |
| `REV` | commit yang dicek, boleh lebih dari satu (default: HEAD) |
| `--json` | output dalam format JSON |

## `rewrite`

Rewrite history lokal (dengan backup).

Opsi bersama: [pola](#pola), [rentang](#rentang), [bagian yang diubah](#bagian-yang-diubah), [identitas](#identitas).

| Argumen / opsi | Keterangan |
| --- | --- |
| `--dry-run` | tampilkan perubahan saja |
| `--json` | rencana --dry-run dalam format JSON |
| `--summary` | ringkasan per tool, bukan daftar per commit |
| `-y`, `--yes` | lewati konfirmasi |

## `restore`

Kembalikan refs dari backup.

| Argumen / opsi | Keterangan |
| --- | --- |
| `BACKUP` | timestamp backup (default: terbaru) |
| `--list` | daftar backup yang ada lalu keluar |
| `--dry-run` | tampilkan ref yang akan berubah tanpa mengubahnya |
| `--json` | rencana --dry-run dalam format JSON |
| `-y`, `--yes` | tetap kembalikan walau ada commit baru setelah backup yang akan lepas dari branch |

Kalau ada commit yang dibuat setelah backup (misalnya kerja baru sesudah rewrite), `restore` menampilkannya dan berhenti. Simpan dulu ke branch lain (`git branch simpanan`), atau pakai `--yes` kalau memang mau dilepas. Commit itu tetap bisa dicari lewat `git reflog`. Yang dihitung adalah commit yang tidak ada di backup maupun di hasil rewrite-nya (dicatat di `refs/gitclaim/after/<nama>`), bukan tanggalnya, jadi commit hasil fetch yang bertanggal lebih tua juga ikut terlihat. Backup dari versi lama yang belum punya catatan itu masih memakai waktu commit; `restore --dry-run` memberi tahu kalau itu yang terjadi, dan `--dry-run --json` memuat `new_work_by` (`reachability` atau `date`).

Kalau HEAD sedang detached di commit hasil rewrite, `restore` memindahkannya kembali ke commit asalnya. `--dry-run` menyebut commit tujuannya, dan `--dry-run --json` memuatnya di `detached_head` (`null` kalau tidak ada yang dipindah).

Branch yang sedang di-checkout di worktree lain ikut dikembalikan, tapi file di worktree itu tidak berubah. Kalau isi file-nya memang berbeda, `restore` (juga `--dry-run`) menyebut branch dan path worktree-nya, supaya kamu bisa menyamakannya di sana dengan `git reset --hard`.

Branch yang berupa symref ke branch lain tidak disimpan di backup; ia ikut branch tujuannya. `push --all` juga melewatinya.

## `mailmap`

Buat .mailmap (tanpa rewrite history).

Opsi bersama: [pola](#pola), [rentang](#rentang) (tanpa `--no-tags`), [identitas](#identitas).

| Argumen / opsi | Keterangan |
| --- | --- |
| `--write` | tulis/tambahkan ke .mailmap di root repo |
| `--check` | exit 1 kalau ada identitas AI yang belum dipetakan |
| `--json` | identitas AI dan pemetaannya dalam format JSON |

## `clean-msg`

Bersihkan satu pesan commit (file atau - untuk stdin).

Opsi bersama: [pola](#pola).

| Argumen / opsi | Keterangan |
| --- | --- |
| `FILE` | file pesan commit, mis. .git/COMMIT_EDITMSG, atau - untuk stdin |
| `--check` | jangan ubah file, exit 1 kalau ada jejak AI |
| `--diff` | tampilkan baris yang akan dihapus tanpa mengubah file |

## `hook`

Pasang/lepas hook commit-msg untuk commit baru.

| Argumen / opsi | Keterangan |
| --- | --- |
| `install`, `uninstall`, `status`, `show` | show: cetak isi hook yang akan dipasang tanpa memasangnya |
| `--mode` `{check,clean}` | clean: bersihkan pesan otomatis (default); check: tolak commit-nya |
| `--force` | ganti hook commit-msg lain (disimpan sebagai .bak) |
| `--json` | status dalam format JSON |

Cadangan lama tidak pernah ditimpa: `--force` kedua menyimpan hook berikutnya sebagai `commit-msg.bak.1`, lalu `.bak.2`, dan seterusnya. `uninstall` mengembalikan `commit-msg.bak`, yaitu hook paling awal.

Hook menyimpan path Python yang dipakai saat `install`. Kalau Python itu sudah dihapus atau gitclaim di-uninstall darinya, hook memakai `gitclaim` di PATH atau hanya memberi peringatan, jadi commit tidak pernah terblokir. `hook status` dan `doctor` memberi tahu kalau hook perlu dipasang ulang; `hook status --json` memuat `python_missing` dan `python_lacks_gitclaim`.

## `doctor`

Cek apakah lingkungan siap untuk rewrite.

Opsi bersama: [pola](#pola), [identitas](#identitas).

| Argumen / opsi | Keterangan |
| --- | --- |
| `--json` | output dalam format JSON |
| `-q`, `--quiet` | hanya tampilkan masalah dan peringatan |

Yang dicek: versi gitclaim dan git, git-filter-repo, identitas, commit, operasi git yang belum selesai, working tree, HEAD yang detached di commit lepas, format hash (SHA-256 belum didukung), clone shallow, worktree lain, hook commit-msg, remote, file config, signature, backup terbaru, dan remote mirror yang ikut mem-push `refs/gitclaim/`. Hanya masalah fatal yang membuat exit 1; sisanya peringatan.

## `patterns`

Tampilkan pola deteksi yang aktif.

Opsi bersama: [pola](#pola).

| Argumen / opsi | Keterangan |
| --- | --- |
| `--json` | output dalam format JSON |
| `--tools` | nama tool saja, satu per baris (untuk script) |
| `--match` `TEKS` | cek apakah identitas ('Nama <email>'), trailer, atau baris pesan cocok dengan pola; - untuk banyak baris dari stdin |

## `config`

Lihat atau buat file config.

| Argumen / opsi | Keterangan |
| --- | --- |
| `show`, `get`, `path`, `init` |  |
| `KEY` | key untuk `config get` |
| `--user` | init di config user, bukan repo |
| `--json` | show dalam format JSON |

## `backup`

Kelola backup (list, create, show, verify, prune, drop).

| Argumen / opsi | Keterangan |
| --- | --- |
| `list` | aksi |
| `list` `--json` | output dalam format JSON |
| `create` | aksi |
| `show` | aksi |
| `show` `BACKUP` | timestamp backup |
| `show` `--json` | output dalam format JSON |
| `verify` | aksi |
| `verify` `BACKUP` | timestamp backup (default: semua) |
| `verify` `--json` | masalah per backup dalam format JSON |
| `prune` | aksi |
| `prune` `--keep` `KEEP` | jumlah backup terbaru yang disisakan (default 3) |
| `prune` `--dry-run` | tampilkan backup yang akan dihapus saja |
| `prune` `--older-than` `TANGGAL` | hanya hapus backup yang lebih tua dari ini (mis. 30d atau 2026-01-01) |
| `prune` `-y`, `--yes` | lewati konfirmasi; tanpa ini prune menampilkan daftarnya lalu bertanya dulu |
| `drop` | aksi |
| `drop` `BACKUP` | timestamp backup |
| `drop` `-y`, `--yes` | lewati konfirmasi |

`list --json` memberi per backup: `name`, `created_at`, `refs` (isi backup), `after` (ujung ref sesudah backup atau rewrite-nya, `null` untuk backup dari versi lama), `bundle`, dan `bundle_bytes`. `drop` dan `prune` menghapus refs backup, catatan `after`, dan bundle-nya sekaligus.

## `completion`

Cetak script tab-completion shell.

| Argumen / opsi | Keterangan |
| --- | --- |
| `bash`, `zsh`, `fish` | shell tujuan |

## `push`

Force-push hasil rewrite.

| Argumen / opsi | Keterangan |
| --- | --- |
| `--remote` `REMOTE` | remote tujuan (default: origin) |
| `--branch` `BRANCH` | branch yang di-push (default: branch aktif) |
| `--all` | push semua branch lokal |
| `--dry-run` | cek push tanpa benar-benar mengirim |
| `--tags` | ikut force-push semua tag |
| `--json` | hasil --dry-run dalam format JSON |
| `-y`, `--yes` | lewati konfirmasi |
