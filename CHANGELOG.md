# Changelog

Format mengikuti [Keep a Changelog](https://keepachangelog.com/), versi mengikuti [SemVer](https://semver.org/).

## [Unreleased]

### Added

- `rewrite --range` menyebut berapa commit dengan jejak AI yang masih dipegang branch atau tag di luar range.
- `restore` memperingatkan kalau branch yang dikembalikan sedang di-checkout di worktree lain dan isi file-nya berbeda, karena working tree di sana tidak ikut berubah.
- `doctor` menyebut kalau branch yang sedang dipakai belum punya commit.
- `doctor` menampilkan format hash repo; SHA-256 ditandai karena belum bisa di-rewrite.
- `backup create` memperingatkan kalau HEAD ada di commit lepas yang tidak ikut tersimpan.
- `scan` menyarankan membuat branch dulu kalau jejak AI ada di commit lepas di HEAD.
- `restore --dry-run` menyebut ke mana HEAD yang detached akan dipindah; JSON-nya memuat `detached_head`.
- `--since`, `--until`, dan `--older-than` menerima umur dalam kata: `"2 minggu lalu"`, `"3 hari"`, `"12 jam yang lalu"`, `"1 tahun"`.
- `doctor` mengecek HEAD: detached di commit yang tidak dipegang branch atau tag dianggap masalah, karena rewrite akan menolaknya.
- Pesan bawaan argparse (pemakaian, error, judul bantuan) ikut berbahasa Indonesia.
- `backup verify` ikut mengecek commit di catatan sesudah rewrite, jadi backup yang tidak lagi bisa mengenali kerja baru ketahuan.
- `restore --dry-run` menyebut cara commit baru dikenali (`new_work_by` di JSON) dan memperingatkan kalau backup dibuat versi lama yang hanya bisa memakai tanggal.
- `backup show` menampilkan tip hasil rewrite kalau berbeda dari isi backup.
- `docs/commands.md`: referensi semua perintah dan opsi.
- Tab completion melengkapi nama backup di `restore` dan `backup show|verify|drop`.
- `trailer_keys` boleh ditulis di section `[tools.<nama>]`, tidak cuma di `[ai]`.
- Tabel `scan --format markdown` punya kolom tanggal.
- `rewrite --dry-run` tetap menampilkan rencana di working tree yang belum bersih (juga saat merge/rebase belum selesai, shallow clone, atau worktree lain) dan memperingatkan apa yang akan menolak rewrite sungguhan.
- `rewrite` memperingatkan kalau ada `git notes` atau entri stash, karena keduanya tetap menempel di commit lama.
- CI ikut memindai kode (bandit) dan dependency (pip-audit); Dependabot mengusulkan update pip dan GitHub Actions tiap minggu; CodeQL memindai kode tiap push dan tiap Senin.
- `SECURITY.md`: cara melaporkan celah secara privat.
- Lisensi MIT (`LICENSE`), juga tercatat di metadata paket.
- `push` menampilkan rencana tiap ref sebelum minta konfirmasi, dan batal sebelum mengirim kalau ada ref yang akan ditolak.
- `doctor` mengecek file config user dan repo; `gitclaim --no-config doctor` bisa dipakai untuk menemukan config yang rusak.
- `push --dry-run --json`: status tiap ref (baru, fast-forward, ditimpa, sudah sama, ditolak) untuk script.
- `push --dry-run` menyebut ref yang akan ditolak remote beserta alasannya, dengan exit code 1.
- Hook pre-commit `gitclaim-mailmap-check` (pre-push) untuk repo yang memakai `.mailmap` alih-alih rewrite.
- `doctor` memperingatkan kalau ada commit ber-signature (GPG/SSH) di repo, karena signature-nya hilang kalau commit itu di-rewrite.
- Trailer lain (`Signed-off-by`, `Reviewed-by`, `Helped-by`, dll) dengan identitas AI ikut dihapus.
- Prefix subject AI (`aider: `) dibuang.
- Pola baru: Lovable, Factory Droid, link task Codex, Amp (trailer dan link thread), CodeRabbit.
- Bot review AI (Sourcery, Greptile, Ellipsis, Qodo Merge, Copilot code review): trailer `Co-authored-by` dari suggestion yang di-accept ikut dihapus.
- Tag annotated: tagger AI dan trailer AI di pesan tag ikut di-rewrite; `--no-tags` untuk melewatinya.
- `scan --json` memuat `kind`, author, committer, dan tag.
- Pesan error yang jelas untuk file pola yang hilang, rusak, atau berisi regex tidak valid.
- CI GitHub Actions: lint (ruff) dan test di Linux, Windows, macOS.
- `scan --format markdown`, `scan --summary` (ringkasan per tool) dan `scan --check` untuk CI.
- `--only` / `--exclude` untuk membatasi tool AI yang diproses; pola dikelompokkan per tool.
- `gitclaim patterns` menampilkan pola yang aktif; `--json` dan `--match TEKS` untuk mengecek satu identitas atau baris.
- `gitclaim backup list|create|show|prune|drop` untuk mengelola backup; `list --json` dan `prune --dry-run`.
- `gitclaim push --all`, `--dry-run`, dan pengecekan remote.
- File config `.gitclaim.toml` (repo) dan config user, plus `gitclaim config show|path|init` (`show --json`).
- `gitclaim mailmap` sebagai alternatif tanpa rewrite, dengan `--check` untuk CI.
- `--color auto|always|never`, `--no-config`, dan variabel `GITCLAIM_CONFIG`.
- Salah ketik nama tool (`--only`) atau key config dijawab dengan saran nama yang paling mirip.
- `gitclaim completion bash|zsh|fish` untuk tab completion.
- `gitclaim clean-msg` dan `gitclaim hook install|uninstall|status` untuk membersihkan commit baru; `hook status` menyebut mode-nya.
- Hook untuk framework pre-commit (`gitclaim-clean-msg`, `gitclaim-check-msg`, dan `gitclaim-scan` untuk pre-push).
- `gitclaim doctor` untuk mengecek kesiapan sebelum rewrite, termasuk repo yang belum punya commit; baris pertamanya versi gitclaim.
- `scan --format csv`, `scan --summary --format json`, `scan --quiet`, dan `rewrite --summary`.
- `--range` boleh diulang untuk beberapa branch.
- `hook install --mode check` untuk menolak commit, bukan membersihkannya.
- `--identities-only` dan `--messages-only` (juga sebagai key config).
- `--since TANGGAL` untuk membatasi scan dan rewrite ke commit/tag terbaru, juga umur relatif (`30d`, `2w`, `12h`, `1y`).
- `restore --dry-run`, dan restore dari bundle kalau refs backup terhapus.
- `doctor --json`; `doctor` juga mengecek worktree lain dan hook commit-msg.
- `FORCE_COLOR` dan `TERM=dumb` dihormati untuk output berwarna.
- `gitclaim show REV` menampilkan perubahan untuk satu commit, termasuk diff pesannya (`--json` juga ada).
- `patterns --tools` mencetak nama tool saja, satu per baris.
- `hook status --json`.
- `clean-msg --diff` untuk melihat baris yang akan dihapus tanpa mengubah file.
- `hook show` mencetak isi hook yang akan dipasang tanpa memasangnya.
- `config get KEY` untuk membaca satu nilai config dari script.
- `patterns --match -` mengecek banyak baris dari stdin sekaligus.
- `show` menerima beberapa commit sekaligus (`--json` jadi list).
- `--since`/`--until` menerima `today`, `yesterday`, `hari-ini`, dan `kemarin`.
- `--json` untuk `restore --dry-run`, `backup show`, `backup verify`, dan `mailmap`.
- `doctor --quiet` hanya menampilkan masalah dan peringatan.
- Key config `color` untuk mode warna default.
- `backup list` menampilkan umur setiap backup; `--json` memuat `created_at`.
- `backup prune --older-than` hanya menghapus backup yang lebih tua dari umur atau tanggal tertentu.
- `scan --json` dan `--format csv` memuat tanggal commit/tag (UTC).
- Pola baru: opencode, Crush, Warp Agent, Qwen Code, v0, Codegen, Mentat, JetBrains Junie, Augment Code, dan baris atribusi Windsurf, Cline, Roo Code, Kilo Code, Tabnine, Kiro, goose, Cody, Trae.
- Contoh CI: `examples/github-actions.yml` dan `examples/gitlab-ci.yml` untuk mengecek pull/merge request.
- `scan --output FILE` menulis laporan ke file.
- `gitclaim backup verify` mengecek bundle dan commit di setiap backup masih utuh.
- `rewrite --dry-run --json` mencetak rencana rewrite untuk script.
- `restore` menampilkan sha lama dan baru untuk setiap ref yang dikembalikan.
- `doctor` menyebut remote yang ada dan mengecek backup terbaru masih bisa dipakai (peringatan, bukan error).
- `--until TANGGAL` (juga key config `until`) sebagai batas atas `--since`.

### Fixed

- Baris AI di baris pertama pesan yang diawali BOM UTF-8 (disimpan editor Windows) kini dikenali `clean-msg` dan hook commit-msg. BOM-nya tetap dipertahankan.
- Kalau baris pertama pesan yang dihapus, tidak ada lagi baris kosong yang tersisa sebelum subject.
- Branch yang berupa symref ke branch lain (`git symbolic-ref refs/heads/alias refs/heads/main`) tidak lagi ikut disimpan di backup, jadi `restore` tidak gagal karena `main` diperbarui dua kali. Backup lama yang masih menyimpannya juga bisa di-restore, dan symref-nya tetap utuh.
- `push --all` tidak lagi mendorong branch symref sebagai branch baru di remote.
- `rewrite` dan `restore` selesai normal saat HEAD ada di branch orphan yang belum punya commit. Sebelumnya `rewrite` berhenti dengan exit 2 sebelum mencatat hasilnya, sehingga `restore` berikutnya menganggap commit hasil rewrite sebagai kerja baru.
- Tag annotated ke tree/blob tidak lagi dijanjikan ikut di-rewrite: `rewrite` menyebutnya terpisah, tidak memasukkannya ke rencana atau `--json`, dan git-filter-repo tidak lagi mencetak peringatan mentah untuk tag ke blob atau tree.
- `backup verify` (dan `doctor`) tidak lagi menganggap backup rusak hanya karena repo punya tag ke tree atau blob.
- `rewrite` di repo SHA-256 tidak lagi berhenti dengan traceback di tengah jalan; sekarang ditolak sebelum backup dibuat.
- `git am` yang belum selesai disebut sebagai `am` dengan saran `git am --abort`, bukan `git rebase --abort`.
- Dijalankan dari dalam `.git` atau di repo bare, `rewrite`, `restore`, dan `doctor` menjelaskan bahwa perintahnya butuh working tree, bukan menampilkan error mentah git.
- `restore` mengembalikan HEAD yang detached ke commit sebelum rewrite; sebelumnya HEAD tertinggal di commit hasil rewrite.
- `scan` tanpa `--range` ikut memindai commit lepas di HEAD yang detached.
- `rewrite` menolak jalan kalau HEAD detached di commit yang tidak ada di branch atau tag mana pun. Sebelumnya commit itu dilewati diam-diam (tetap membawa jejak AI, tidak masuk backup) padahal hasilnya bilang sisa jejak 0. Dengan `--range` rewrite tetap jalan karena commit itu memang di luar cakupan.
- `.mailmap`: `#` di tengah nama dianggap bagian nama (seperti git), dan entri yang dikomentari tidak lagi dihitung.
- Teks bantuan `--version` dan `-h` sekarang berbahasa Indonesia seperti opsi lain.
- `push --branch X` menolak branch yang tidak ada secara lokal dan menyebut branch yang ada.
- Menjalankan gitclaim di luar repo git sekarang memberi pesan jelas, bukan error mentah dari git.
- `--only` dan `--exclude` yang tidak menyisakan satu tool pun sekarang ditolak dengan pesan jelas.
- Footer `🤖 Generated with [Claude Code](...)` sekarang dicatat sebagai `claude`, bukan `umum`, jadi `--only claude` dan `--exclude claude` berlaku untuknya. Bentuk tanpa tautan (`Generated with Claude Code`) juga dikenali.
- `hook install` menulis path Python dengan kutip tunggal, jadi `$` atau backtick di path tidak dijalankan shell.
- `hook install --force` tidak lagi menimpa cadangan `.bak` yang lama; hook berikutnya disimpan sebagai `.bak.1`, `.bak.2`, dan seterusnya.
- `restore` tidak lagi diam-diam melepas commit yang dibuat setelah backup (misalnya kerja baru sesudah rewrite). Commit itu ditampilkan dan restore berhenti, kecuali pakai `--yes`. `--dry-run --json` mencantumkannya di `new_work`.
- Commit baru itu dikenali dari keterjangkauannya, bukan tanggal: commit yang tanggalnya lebih tua dari backup (hasil fetch, `GIT_COMMITTER_DATE`) atau dibuat di detik yang sama tidak lagi lolos. Tiap backup dan rewrite mencatat ujung ref sesudahnya di `refs/gitclaim/after/`, dan `backup drop`/`prune` ikut menghapusnya.
- `rewrite` dan `mailmap` menolak `--name`/`--email` yang memuat `<`, `>` atau baris baru, karena karakter itu merusak header commit dan baris .mailmap.
- Laporan markdown menampilkan nama tag apa adanya di dalam blok kode (dulu `v1&x` tampil sebagai `v1&amp;x`).
- `config show` setelah `config init` tidak lagi bilang "tidak ada config"; sekarang menunjuk file yang belum punya key aktif.
- `backup list` menulis ukuran bundle kecil dalam byte (dulu `0 KB`), dan yang besar dalam MB.
- `--range` dengan nama branch, tag, atau commit yang salah ketik dijawab dengan pesan yang jelas, bukan error mentah dari git.
- HEAD yang detached ikut dipindah ke commit hasil rewrite; sebelumnya tertinggal di commit lama yang masih ada jejak AI-nya.
- `push` menyembunyikan token di URL remote (`https://token@host/...`) sebelum mencetaknya.
- `clean-msg` mengenali garis gunting `git commit -v` saat `core.commentChar` (atau `core.commentString`) bukan `#`.
- Baris "Completely finished after ..." dari git-filter-repo tidak lagi muncul di tengah ringkasan rewrite.
- `rewrite` mengecek git-filter-repo dan versi git sebelum minta konfirmasi, bukan sesudah kamu menjawab "ya".
- `restore` menolak jalan saat merge, rebase, atau cherry-pick belum selesai; bisect yang belum selesai diarahkan ke `git bisect reset` (bukan `--abort` yang tidak ada).
- Path pola di config yang memakai `~/` mengarah ke folder home, dan path absolut dipakai persis seperti ditulis.
- Objek yang hilang saat membaca commit dilaporkan sebagai error git yang jelas, bukan `IndexError`.
- Hook dipasang di folder yang benar kalau `core.hooksPath` memakai `~/` (sebelumnya jadi folder bernama `~` di dalam repo).
- `.mailmap` yang bukan UTF-8 bisa dibaca; `mailmap --write` hanya menambah baris di akhir tanpa mengubah isi lama, CRLF, atau komentar.
- `mailmap --check` mengenali entri yang sudah ada walaupun spasi, huruf besar/kecil email, atau komentarnya beda, dan entri tanpa nama commit.
- Identitas di rencana `rewrite --dry-run` dan baris dari `patterns --match -` ikut dibersihkan dari karakter kontrol.
- `clean-msg` dengan file yang tidak ada (atau folder) memberi pesan error dan exit code 2, bukan traceback.
- `clean-msg` membawa byte non-UTF-8 apa adanya (repo dengan `i18n.commitEncoding` lain), baik dari file maupun stdin, dan tidak lagi mengubah akhir baris LF jadi CRLF di Windows.
- `restore NAMA` di repo yang belum punya backup sekarang error, tidak lagi diam-diam selesai dengan exit 0.
- Output yang di-pipe ke perintah yang berhenti duluan (mis. `gitclaim scan | head`) tidak lagi berakhir dengan traceback `BrokenPipeError`.
- `backup verify` (dan cek backup di `doctor`) tidak lagi menganggap backup rusak hanya karena repo punya tag annotated.
- Karakter kontrol (escape ANSI dan sejenisnya) di subject, isi pesan, identitas, dan nama tag tidak lagi dikirim ke terminal oleh `scan`, `show`, `rewrite --dry-run`, `mailmap`, dan `clean-msg`; JSON, CSV, dan file hasil rewrite tetap berisi teks aslinya.
- `scan --format csv` memberi tanda `'` di depan sel yang diawali `=`, `+`, `-`, atau `@`, supaya subject commit tidak dijalankan sebagai rumus saat dibuka di Excel atau Google Sheets.
- `push` yang ditolak karena remote sudah berubah (`--force-with-lease`) sekarang dijelaskan dengan pesan yang bisa dipahami, bukan error mentah dari git.
- `push --dry-run` juga menampilkan branch yang hanya fast-forward, dan setiap ref diberi keterangan (baru, ditimpa, sudah sama, ditolak).
- `scan --format markdown` menampilkan `Nama <email>` apa adanya, bukan sebagai tag HTML.
- Ringkasan `scan` (teks dan markdown) ikut menyebut jumlah tag annotated yang ada jejak AI.
- `--until` yang lebih awal dari `--since` ditolak dengan pesan yang jelas.
- Pesan yang isinya cuma trailer AI tidak lagi kembali ke trailer itu sendiri.
- Baris kosong hanya dirapikan di titik penghapusan; spasi lain di pesan tidak diubah.
- Pesan commit dengan line ending CRLF dibersihkan dengan benar.
- Rewrite ditolak saat merge/rebase belum selesai dan di shallow clone.
- Backup dalam detik yang sama tidak saling menimpa.
- Konsol non-UTF-8 (Windows lama) tidak lagi crash saat mencetak simbol.
- Subject panjang dipotong dengan `…`.
- Urutan backup kronologis, jadi `restore` tanpa argumen benar-benar memakai backup terbaru.
- `backup prune --keep` menolak angka negatif (sebelumnya menghapus semua backup).
- `push --dry-run --tags` ikut mengecek tag dan menampilkan ref yang akan di-push.
- Rewrite ditolak kalau ada branch yang sedang di-checkout di worktree lain.
- `patterns` dan `config` bisa dijalankan di luar repo git.
- Repo tanpa commit memberi pesan yang jelas, bukan teks bantuan `git rev-list`.
- `restore --list` menampilkan jumlah ref dan ukuran bundle seperti `backup list`, dan `restore` menyebut branch/tag yang dibuat setelah backup (tidak diubah).
- `restore` mengubah semua ref dalam satu transaksi; kalau satu ref gagal, tidak ada yang berubah.
- Hook `commit-msg` tidak lagi memblokir semua commit kalau venv tempat gitclaim dipasang sudah dihapus; `doctor` juga memberi tahu.
- Pola reviewer Copilot tidak lagi menangkap nama lain yang hanya mirip.
- File config yang bukan UTF-8 atau tidak bisa dibaca memberi pesan jelas, bukan traceback.
- Nilai kosong di config (`name = ""`) dan `--name ""`/`--email ""` ditolak, tidak lagi diam-diam diganti git config.
- `backup show`, `verify` dan `drop` menyebut backup yang ada kalau namanya salah, sama seperti `restore`.
- Hook `commit-msg` juga tidak memblokir commit kalau Python-nya masih ada tetapi gitclaim sudah di-uninstall dari sana; hook memakai `gitclaim` di PATH atau memberi peringatan.

### Changed

- `doctor` menandai identitas yang memuat `<`, `>` atau baris baru sebagai belum siap.
- Tab-completion bash, zsh dan fish juga melengkapi opsi aksi backup, mis. `backup prune --keep`.
- `doctor` memperingatkan remote yang ikut mem-push `refs/gitclaim/` (mirror atau refspec `refs/*`), karena backup masih berisi history lama.
- `hook status` dan `doctor` memberi tahu kalau gitclaim sudah tidak terpasang di Python yang dipakai hook.
- `backup prune` sekarang menampilkan backup yang akan dihapus dan bertanya dulu, sama seperti `backup drop`. Script perlu menambahkan `--yes`.
- Nama tool di `--only`, `--exclude`, dan config tidak lagi peka huruf besar/kecil (`--only Claude` sama dengan `--only claude`).
- Opsi bersama dikelompokkan: tiap perintah hanya menerima opsi yang dipakainya. Misalnya `clean-msg --range` atau `patterns --since` sekarang ditolak, padahal dulu diterima lalu diam-diam diabaikan.
- Test berjalan paralel (pytest-xdist) di CI dan `make test`; ruff juga melarang import di dalam fungsi.
- Kode `push` dan baca/tulis pesan commit dipindah ke modul `gitclaim/push.py` dan `gitclaim/message.py`.
- Exit code 2 untuk error; 1 hanya untuk temuan (`--check`, `doctor`) atau konfirmasi yang dibatalkan.
- Tag annotated dibaca dengan satu proses git, dan backup dibuat/dihapus dalam satu transaksi ref: lebih cepat di repo dengan banyak tag.
- mypy jalan dalam mode strict; aturan ruff diperluas (simplify, pytest-style, performa).
- CI juga menguji Python 3.14, memakai action versi Node 24, dan menyimpan wheel hasil build sebagai artifact.
- `make check` menjalankan ruff, mypy, dan pytest; ruff dan build masuk ke extra `dev`.

## [0.1.0]

### Added

- Perintah `scan`, `rewrite`, `restore`, `push`.
- Deteksi author/committer AI, trailer `Co-authored-by` AI, dan baris atribusi AI di pesan commit.
- Backup otomatis (refs + bundle) sebelum rewrite.
