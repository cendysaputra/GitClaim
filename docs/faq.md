# Pertanyaan yang sering muncul

## Apakah isi kode ikut berubah?

Tidak. GitClaim hanya mengubah metadata: author, committer, tagger, dan pesan commit atau tag.
Isi file di setiap commit tetap sama persis, jadi `git diff` antara versi lama dan baru kosong.

## Kenapa hash commit berubah?

Hash commit dihitung dari metadata dan commit induknya. Begitu satu commit diubah, hash commit itu
dan semua commit sesudahnya ikut berubah. Karena itu collaborator perlu clone ulang atau rebase
setelah kamu push.

## Bagaimana kalau hasilnya salah?

Setiap `rewrite` membuat backup dulu. `gitclaim restore` mengembalikan semua branch dan tag ke
backup terbaru, dan `gitclaim restore --dry-run` menunjukkan apa yang akan berubah sebelum dijalankan.
Kalau sesudah rewrite kamu sempat commit lagi, restore berhenti dan menyebut commit itu supaya tidak ikut hilang.
Backup juga disimpan sebagai bundle di `.git/gitclaim/`, jadi tetap bisa dipulihkan walaupun
refs `refs/gitclaim/` terhapus.

## Apakah backup ikut ter-push ke GitHub?

Tidak kalau kamu memakai `gitclaim push` atau `git push` biasa, karena keduanya hanya mengirim branch dan tag.
`git push --mirror`, remote dengan `mirror = true`, atau refspec push `refs/*` ikut mengirim
`refs/gitclaim/`, termasuk backup yang masih berisi history lama dengan jejak AI-nya. `gitclaim doctor`
memperingatkan remote seperti itu. Kalau sudah yakin dengan hasil rewrite, hapus backup dulu
(`gitclaim backup prune --keep 0`) sebelum push mirror.

## Saya belum yakin. Bisa lihat dulu tanpa mengubah apa pun?

Bisa. `gitclaim scan` hanya membaca, `gitclaim rewrite --dry-run` menampilkan sebelum dan sesudah
untuk setiap commit, dan `gitclaim show REV` menampilkan perubahan untuk satu commit.

## History tidak boleh diubah. Ada pilihan lain?

Pakai `gitclaim mailmap --write`. File `.mailmap` memetakan identitas AI ke kamu di `git log`,
`git shortlog`, dan `git blame`, tanpa mengubah commit. Trailer di pesan commit tetap ada.

## Commit saya ditandatangani (GPG/SSH). Apa yang terjadi?

Signature hilang dari commit yang di-rewrite, karena isinya berubah. `gitclaim doctor`
memperingatkan kalau ada commit ber-signature di repo. Kalau signature penting, batasi rewrite
dengan `--range` atau `--since`, atau pakai `.mailmap`.

## Rewrite menolak karena HEAD detached. Kenapa?

HEAD sedang menunjuk commit yang tidak dipegang branch atau tag mana pun (misalnya commit yang dibuat
setelah `git checkout <sha>`). Commit seperti itu tidak ikut di-rewrite maupun di-backup, jadi gitclaim
berhenti supaya tidak ada yang tertinggal diam-diam. Buat branch dulu dengan `git switch -c NAMA`, atau
batasi rewrite ke branch tertentu dengan `--range`.

## Repo saya bare (mirror server, `git clone --bare`). Bisa di-rewrite?

`scan` dan `mailmap` (tanpa `--write`) jalan di repo bare, tapi `rewrite` dan `restore` butuh working tree.
Clone dulu ke folder biasa, rewrite di sana, lalu push balik dengan `gitclaim push`.

## Rewrite menolak karena repo memakai SHA-256.

Repo yang dibuat dengan `git init --object-format=sha256` memakai hash 64 karakter. git-filter-repo,
yang dipakai gitclaim untuk rewrite, baru mendukung hash SHA-1, jadi `rewrite` menolak sebelum membuat
backup. `scan`, `show`, dan `mailmap` tetap bisa dipakai untuk melihat jejaknya. `gitclaim doctor`
menampilkan format hash repo kamu.

## Sudah di-push, tapi GitHub masih menampilkan AI di Contributors.

Sidebar Contributors di-cache oleh GitHub dan bisa butuh waktu untuk update. Commit dari pull request
juga tersimpan di `refs/pull/*`, yang tidak bisa dihapus dari sisi kamu. Fork dan clone orang lain
tetap menyimpan history lama.

## Bagaimana supaya commit baru tidak membawa jejak AI lagi?

Pasang hook: `gitclaim hook install`. Mode bawaan membersihkan pesan otomatis; `--mode check`
menolak commit-nya. Untuk framework pre-commit tersedia hook `gitclaim-clean-msg` dan
`gitclaim-check-msg`.

Kalau gitclaim nanti di-uninstall atau venv-nya dihapus, hook tidak memblokir commit. Jalankan
`gitclaim hook status` untuk melihat apakah hook perlu dipasang ulang.

## Tool AI yang saya pakai tidak terdeteksi.

Tambahkan polanya di file TOML dan pakai lewat `--patterns` atau key `patterns` di `.gitclaim.toml`.
Formatnya dijelaskan di [patterns.md](patterns.md). Cek hasilnya dengan
`gitclaim patterns --match "Nama <email>"`.

## Saya cuma mau membersihkan satu tool, misalnya Claude.

Pakai `--only claude` (huruf besar/kecil tidak masalah). Footer `🤖 Generated with [Claude Code]`
ikut dihitung sebagai `claude`. Kelompok `umum` hanya untuk baris atribusi yang tidak menyebut tool tertentu,
jadi tambahkan `--only claude,umum` kalau baris seperti itu juga mau dibersihkan.

## Bot seperti dependabot ikut dihapus?

Tidak, kecuali kamu memakai `--include-bots`. Bot non-AI dilewati secara bawaan.

## Apakah boleh menghapus atribusi AI?

Itu tergantung aturan repo, kantor, atau komunitas tempat kamu berkontribusi. Beberapa proyek
mewajibkan disclosure penggunaan AI. Cek aturannya dulu sebelum menghapus atribusi.
