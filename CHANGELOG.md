# Changelog

Format mengikuti [Keep a Changelog](https://keepachangelog.com/), versi mengikuti [SemVer](https://semver.org/).

## [Unreleased]

### Added

- Trailer lain (`Signed-off-by`, `Reviewed-by`, `Helped-by`, dll) dengan identitas AI ikut dihapus.
- Prefix subject AI (`aider: `) dibuang.
- Pola baru: Lovable, Factory Droid, link task Codex.
- Tag annotated: tagger AI dan trailer AI di pesan tag ikut di-rewrite; `--no-tags` untuk melewatinya.
- `scan --json` memuat `kind`, author, committer, dan tag.
- Pesan error yang jelas untuk file pola yang hilang, rusak, atau berisi regex tidak valid.
- CI GitHub Actions: lint (ruff) dan test di Linux, Windows, macOS.

### Fixed

- Pesan yang isinya cuma trailer AI tidak lagi kembali ke trailer itu sendiri.
- Baris kosong hanya dirapikan di titik penghapusan; spasi lain di pesan tidak diubah.
- Pesan commit dengan line ending CRLF dibersihkan dengan benar.

## [0.1.0]

### Added

- Perintah `scan`, `rewrite`, `restore`, `push`.
- Deteksi author/committer AI, trailer `Co-authored-by` AI, dan baris atribusi AI di pesan commit.
- Backup otomatis (refs + bundle) sebelum rewrite.
