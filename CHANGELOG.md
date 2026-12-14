# Changelog

Format mengikuti [Keep a Changelog](https://keepachangelog.com/), versi mengikuti [SemVer](https://semver.org/).

## [Unreleased]

### Added

- CI GitHub Actions: lint (ruff) dan test di Linux, Windows, macOS.

## [0.1.0]

### Added

- Perintah `scan`, `rewrite`, `restore`, `push`.
- Deteksi author/committer AI, trailer `Co-authored-by` AI, dan baris atribusi AI di pesan commit.
- Backup otomatis (refs + bundle) sebelum rewrite.
