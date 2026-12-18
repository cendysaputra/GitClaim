# GitClaim

[![CI](https://github.com/cendysaputra/GitClaim/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/cendysaputra/GitClaim/actions/workflows/ci.yml)
[![CodeQL](https://github.com/cendysaputra/GitClaim/actions/workflows/codeql.yml/badge.svg?branch=main)](https://github.com/cendysaputra/GitClaim/actions/workflows/codeql.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[English](docs/README.en.md)

CLI buat menghapus jejak AI contributor (Claude, Copilot, Devin, Cursor, Aider, Jules, Codex, dll) dari history git. Kepemilikan commit-nya dialihkan ke kamu.

Isi kode **tidak diubah** dan commit **tidak dihapus**. Yang diubah cuma metadata:

- Author/committer AI diganti jadi identitas kamu (`git config user.name/email`).
- Trailer milik AI (`Co-authored-by:`, `Signed-off-by:`, `Reviewed-by:`, dll) dihapus. Trailer manusia tetap dipertahankan.
- Prefix subject seperti `aider: ` dibuang, sisa subject-nya tetap.
- Tag annotated ikut dibersihkan: tagger AI diganti, trailer AI di pesan tag dihapus.
- Baris seperti `🤖 Generated with [Claude Code]` dan `Claude-Session:` dihapus.
- Bot non-AI (dependabot, github-actions) dilewati, kecuali kamu pakai `--include-bots`.

## Tool yang dikenali

| Nama (`--only`) | Tool |
| --- | --- |
| `aider` | Aider |
| `amazon-q` | Amazon Q Developer |
| `amp` | Amp |
| `augment` | Augment Code |
| `claude` | Claude Code |
| `cline` | Cline |
| `codegen` | Codegen |
| `coderabbit` | CodeRabbit |
| `codex` | OpenAI Codex |
| `cody` | Sourcegraph Cody |
| `copilot` | GitHub Copilot coding agent dan code review |
| `crush` | Crush (Charm) |
| `cursor` | Cursor Agent |
| `devin` | Devin |
| `ellipsis` | Ellipsis |
| `factory` | Factory Droid |
| `gemini` | Gemini Code Assist |
| `goose` | goose (Block) |
| `greptile` | Greptile |
| `jules` | Google Jules |
| `junie` | JetBrains Junie |
| `kilo-code` | Kilo Code |
| `kiro` | Kiro |
| `lovable` | Lovable |
| `mentat` | Mentat |
| `opencode` | opencode |
| `openhands` | OpenHands |
| `qodo` | Qodo Merge |
| `qwen-code` | Qwen Code |
| `roo-code` | Roo Code |
| `sourcery` | Sourcery |
| `sweep` | Sweep |
| `tabnine` | Tabnine |
| `trae` | Trae |
| `v0` | v0 (Vercel) |
| `warp` | Warp Agent |
| `windsurf` | Windsurf |
| `umum` | Baris atribusi umum (`🤖 Generated with ...`, `Generated-by: ...`) yang tidak menyebut tool tertentu |

Bot review (CodeRabbit, Sourcery, Greptile, Ellipsis, Qodo Merge, Copilot) jarang membuat commit sendiri, tapi suggestion mereka yang di-accept lewat GitHub menambahkan trailer `Co-authored-by` atas nama bot. Trailer itu ikut dihapus.

Tool lain bisa ditambahkan lewat file pola sendiri, lihat [docs/patterns.md](docs/patterns.md).
Untuk mengecek apakah sebuah identitas atau baris pesan dikenali: `gitclaim patterns --match "Nama <email>"`. Banyak baris sekaligus: `git log --format="%an <%ae>" | sort -u | gitclaim patterns --match -`.

## Install

```bash
pip install git+https://github.com/cendysaputra/GitClaim
```

Butuh Python 3.11+ dan git 2.36+.

Karena ini aplikasi CLI, [pipx](https://pipx.pypa.io/) lebih rapi: dependency-nya terpisah dari Python sistem.

```bash
pipx install git+https://github.com/cendysaputra/GitClaim
```

## Pakai

Daftar lengkap perintah dan opsinya ada di [docs/commands.md](docs/commands.md).

```bash
gitclaim scan                 # lapor saja, read-only
gitclaim rewrite --dry-run    # tampilkan before/after (--json untuk script)
gitclaim rewrite              # backup otomatis lalu rewrite
gitclaim push                 # force-push (--force-with-lease), pakai konfirmasi
gitclaim restore              # balik ke backup terakhir (--list untuk lihat semua)
```

Sebelum rewrite pertama, cek dulu lingkungannya:

```bash
gitclaim doctor
```

`rewrite --dry-run` tetap jalan di working tree yang belum bersih (atau saat merge/rebase belum selesai, shallow clone, worktree lain). Rencananya tetap ditampilkan, plus peringatan tentang apa yang nanti membuat rewrite sungguhan ditolak.

`doctor` memeriksa versi git, git-filter-repo, identitas pengganti (tidak boleh cocok dengan pola AI), operasi git yang belum selesai, working tree, HEAD detached di commit lepas, format hash (SHA-256 belum didukung git-filter-repo), shallow clone, dan file config (juga saat `--no-config` dipakai, jadi config yang rusak bisa ketahuan). Exit code 1 kalau ada yang harus dibereskan. Hook commit-msg, remote, commit ber-signature (signature-nya hilang kalau di-rewrite), dan kondisi backup terbaru juga dicek, tapi hanya sebagai peringatan. `doctor --quiet` hanya menampilkan masalah dan peringatan, `--json` untuk script.

Opsi umum:

- `--range main~20..main`: batasi rentang commit. Default-nya semua branch dan tag lokal. Nama branch boleh diulang: `--range main --range dev`. Setelah rewrite dengan `--range`, gitclaim menyebut kalau branch atau tag lain masih memegang commit lama dengan jejak AI.
- `--since 2026-01-01`: hanya commit/tag sejak tanggal itu (tanggal committer/tagger). History sebelum tanggal itu, termasuk hash-nya, tidak berubah. Bisa juga umur relatif: `--since 30d`, `2w`, `12h`, `1y` (365 hari), `"2 minggu lalu"` (satuan jam, hari, minggu, tahun), atau `today`/`hari-ini` dan `yesterday`/`kemarin` (mulai jam 00:00 hari itu).
- `--until 2026-06-30`: hanya commit/tag sampai tanggal itu. Tanggal tanpa jam berarti sampai akhir hari itu. Gabungkan dengan `--since` untuk satu rentang waktu.
- `--name` / `--email`: identitas pengganti.
- `--color auto|always|never`: warna output (taruh sebelum nama perintah, mis. `gitclaim --color never scan`). `NO_COLOR` juga dihormati.
- `--patterns file.toml`: pola tambahan. Formatnya dijelaskan di [docs/patterns.md](docs/patterns.md).
- `--include-bots`: ikut proses bot non-AI.
- `--no-tags`: jangan ubah tagger/pesan tag annotated.
- `--identities-only`: hanya ganti author/committer/tagger AI; trailer dan baris atribusi di pesan dibiarkan.
- `--messages-only`: hanya bersihkan pesan; author/committer AI dibiarkan.
- `--only claude,copilot` / `--exclude devin`: batasi ke tool tertentu. Daftar nama tool: `gitclaim patterns` (atau `gitclaim patterns --tools` untuk namanya saja).

## Scan

```bash
gitclaim scan                     # detail per commit
gitclaim scan --summary           # ringkasan per tool
gitclaim scan --format json       # untuk diproses script (--json juga bisa)
gitclaim scan --format markdown   # tabel, enak ditempel di PR atau issue
gitclaim scan --format csv        # untuk spreadsheet
gitclaim scan --summary --format json   # ringkasan per tool dalam JSON
gitclaim scan --format markdown -o laporan.md   # simpan laporan ke file (tanpa kode warna)
gitclaim scan --check --quiet     # cuma exit code
gitclaim scan --check             # exit 1 kalau ada jejak AI, untuk CI
gitclaim scan --since today       # hanya commit hari ini (juga: yesterday, 7d)
```

Di CSV, sel yang diawali `=`, `+`, `-`, atau `@` diberi `'` di depannya supaya spreadsheet tidak menjalankannya sebagai rumus.

Untuk satu commit saja, `show` menampilkan apa yang akan diubah, termasuk diff pesannya:

```bash
gitclaim show HEAD~3              # default HEAD; boleh beberapa commit; --json untuk script
```

Contoh workflow GitHub Actions yang mengecek setiap pull request: [examples/github-actions.yml](examples/github-actions.yml). Untuk merge request GitLab: [examples/gitlab-ci.yml](examples/gitlab-ci.yml).

## Backup dan restore

Setiap `rewrite` membuat backup dulu: semua ref disalin ke `refs/gitclaim/backup/<waktu>/` dan satu file bundle disimpan di `.git/gitclaim/`.

```bash
gitclaim backup list              # daftar backup dan umurnya (--json untuk script)
gitclaim backup show 20261214-103000  # ref apa saja yang disimpan (--json)
gitclaim backup verify            # cek bundle dan objek di setiap backup masih utuh (--json)
gitclaim backup create            # backup manual, mis. sebelum pakai tool history lain
gitclaim restore                  # balik ke backup terbaru
gitclaim restore 20261214-103000  # balik ke backup tertentu
gitclaim restore --dry-run --json # rencana restore untuk script
gitclaim backup prune --keep 3    # sisakan 3 backup terbaru (bertanya dulu; --yes untuk script)
gitclaim backup prune --older-than 30d  # hanya hapus yang lebih tua dari 30 hari
gitclaim backup drop 20261214-103000
```

Restore hanya mengubah branch dan tag yang ada di backup. Branch atau tag yang dibuat setelah backup dibiarkan, dan namanya disebut di output. Kalau di branch itu ada commit baru sesudah backup, restore menampilkannya dan berhenti; simpan dulu ke branch lain atau pakai `--yes`.

Commit baru dikenali dari isinya, bukan tanggalnya: rewrite mencatat ujung branch sesudahnya di `refs/gitclaim/after/<waktu>/`, jadi commit hasil fetch yang bertanggal lebih tua tetap terlihat. Backup tidak ikut `git push` biasa, tapi ikut `git push --mirror`; `gitclaim doctor` memperingatkan remote mirror.

## Push

```bash
gitclaim push                     # branch aktif ke origin, --force-with-lease
gitclaim push --all --tags        # semua branch lokal dan tag
gitclaim push --dry-run           # cek dulu tanpa mengirim
gitclaim push --dry-run --json    # hasil cek untuk script
gitclaim push --remote upstream --branch main --branch dev
```

Sebelum konfirmasi, `push` menampilkan tiap ref dengan keterangannya (baru, fast-forward, ditimpa, sudah sama, ditolak). Kalau ada yang akan ditolak, biasanya karena remote sudah berubah sejak fetch terakhir, push dibatalkan sebelum mengirim apa pun. Dengan `--dry-run` berhenti di situ, dan exit code-nya 1 kalau ada yang akan ditolak.

## Commit baru

Supaya commit berikutnya tidak membawa atribusi AI lagi, pasang hook `commit-msg`:

```bash
gitclaim hook install     # --force kalau sudah ada hook lain (disimpan jadi .bak)
gitclaim hook install --mode check   # tolak commit-nya, bukan dibersihkan otomatis
gitclaim hook status      # --json untuk script
gitclaim hook show        # lihat isi hook tanpa memasangnya
gitclaim hook uninstall   # hook lama dari .bak dikembalikan (cadangan lama tidak pernah ditimpa)
```

Kalau pakai [pre-commit](https://pre-commit.com):

```yaml
- repo: https://github.com/cendysaputra/GitClaim
  rev: main
  hooks:
    - id: gitclaim-clean-msg   # atau gitclaim-check-msg untuk menolak saja
    - id: gitclaim-scan        # pre-push: tolak push kalau history masih ada jejak AI
```

`gitclaim-clean-msg` membersihkan pesan commit, sedangkan `gitclaim-check-msg` hanya menolak commit yang pesannya masih memuat atribusi AI tanpa mengubahnya.

Kalau history memang tidak di-rewrite, pakai `gitclaim-mailmap-check` sebagai ganti `gitclaim-scan`: push ditolak hanya kalau ada identitas AI yang belum dipetakan di `.mailmap`.

`gitclaim-scan` dan `gitclaim-mailmap-check` jalan di stage `pre-push`, jadi pasang dengan `pre-commit install --hook-type pre-push`.

`gitclaim clean-msg FILE` (atau `-` untuk stdin) bisa juga dipakai langsung dari script lain. `--diff` menampilkan baris yang akan dihapus tanpa mengubah file.

## Tanpa rewrite: .mailmap

Kalau history tidak boleh diubah, `.mailmap` bisa memetakan identitas AI ke kamu. Ini cuma memengaruhi tampilan `git log`, `git shortlog` dan `git blame`; commit dan trailer tetap apa adanya.

```bash
gitclaim mailmap          # tampilkan entri
gitclaim mailmap --write  # tambahkan ke .mailmap di root repo
gitclaim mailmap --check  # exit 1 kalau ada identitas AI yang belum dipetakan (untuk CI)
gitclaim mailmap --json   # identitas AI, pemetaannya, dan apakah sudah ada di .mailmap
```

## Tab completion

```bash
eval "$(gitclaim completion bash)"   # taruh di ~/.bashrc
eval "$(gitclaim completion zsh)"    # atau di ~/.zshrc
gitclaim completion fish > ~/.config/fish/completions/gitclaim.fish
```

Selain perintah dan opsi, nama backup ikut dilengkapi di `restore` dan `backup show|verify|drop`.

## Config

Opsi yang sering dipakai bisa disimpan di file TOML, supaya tidak perlu diketik ulang:

- `.gitclaim.toml` di root repo
- config user: `~/.config/gitclaim/config.toml` (atau `$XDG_CONFIG_HOME`, `%APPDATA%` di Windows)

Config repo menimpa config user, dan opsi command line menimpa keduanya.

`GITCLAIM_CONFIG=path/ke/config.toml` memakai file lain sebagai config user (berguna di CI), dan `gitclaim --no-config ...` mengabaikan semua file config.

```bash
gitclaim config init          # buat .gitclaim.toml dari template
gitclaim config init --user   # buat config user
gitclaim config show          # nilai yang sedang berlaku (--json untuk script)
gitclaim config get since    # satu nilai saja (exit 1 kalau belum di-set)
gitclaim config path          # lokasi file yang dibaca
```

Key yang dikenal: `name`, `email`, `patterns`, `include_bots`, `only`, `exclude`, `no_tags`, `identities_only`, `messages_only`, `since`, `until`, `color` (`auto`, `always`, atau `never`; `--color` di command line tetap menang).

## Exit code

| Kode | Arti |
| --- | --- |
| 0 | Beres, atau tidak ada temuan |
| 1 | Ada jejak AI (`scan --check`, `clean-msg --check` atau `--diff`, `mailmap --check`), `doctor` menemukan masalah, `backup verify` menemukan backup rusak, `push --dry-run` menemukan ref yang akan ditolak, atau konfirmasi dibatalkan |
| 2 | Error: argumen salah, bukan repo git, pola tidak valid, repo belum siap di-rewrite, dll |
| 130 | Dihentikan dengan Ctrl+C |

## Perlu diketahui

- Rewrite mengubah hash commit yang diubah **dan semua commit sesudahnya**. Collaborator harus clone ulang atau rebase.
- Signature GPG/SSH pada commit yang di-rewrite akan hilang.
- `git notes` dan entri `git stash` tidak ikut di-rewrite; keduanya tetap menempel di commit lama. `rewrite` memperingatkan kalau ada.
- HEAD yang detached ikut dipindah ke versi barunya setelah rewrite, dan dikembalikan lagi oleh `restore`. Kalau HEAD ada di commit yang tidak dipegang branch atau tag mana pun, rewrite menolak jalan sampai kamu membuat branch (`git switch -c NAMA`), karena commit itu tidak akan ikut di-rewrite maupun di-backup. Dengan `--range` commit itu memang di luar cakupan, jadi rewrite tetap jalan dan HEAD dibiarkan.
- Tag annotated yang menunjuk ke tree atau blob (bukan commit) tidak bisa di-rewrite git-filter-repo. `rewrite` tidak memasukkannya ke rencana, menyebut namanya, dan menghitungnya terpisah di ringkasan akhir (exit code 1). Buat ulang tag seperti itu manual kalau pesannya perlu dibersihkan.
- Repo dengan hash SHA-256 (`git init --object-format=sha256`) belum bisa di-rewrite karena git-filter-repo baru mendukung SHA-1. `scan`, `show`, dan `mailmap` tetap jalan; `rewrite` menolak sebelum membuat backup.
- GitHub menyimpan commit PR di `refs/pull/*` yang tidak bisa kamu hapus sendiri. Commit lama dari PR masih bisa diakses lewat URL PR-nya.
- Sidebar Contributors di GitHub di-cache, jadi update-nya bisa butuh waktu.
- Fork dan clone milik orang lain tetap menyimpan history lama.
- Cek aturan repo atau kantor kamu soal disclosure penggunaan AI sebelum menghapus atribusinya.

Pertanyaan lain dijawab di [docs/faq.md](docs/faq.md).

## Dev

```bash
pip install -e '.[dev]'
make check   # ruff, mypy, pytest
```

Detailnya di [CONTRIBUTING.md](CONTRIBUTING.md). Celah keamanan dilaporkan secara privat, lihat [SECURITY.md](SECURITY.md).

## Lisensi

[MIT](LICENSE) © 2026 Cendy Saputra
