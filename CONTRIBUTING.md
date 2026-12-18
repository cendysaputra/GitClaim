# Kontribusi

## Setup

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
```

Butuh Python 3.11+ dan git 2.36+.

## Sebelum commit

```bash
ruff check .
mypy
pytest -n auto   # paralel lewat pytest-xdist; `pytest` biasa juga jalan
```

Atau sekaligus: `make check`. CI menjalankan hal yang sama di Linux, Windows, dan macOS.
CI juga menjalankan `bandit -q -r gitclaim` dan `pip-audit .`; keduanya ada di `make security`.

## Peta kode

| File | Isi |
| --- | --- |
| `gitclaim/cli.py` | parser argparse dan satu fungsi `cmd_*` per perintah |
| `gitclaim/detect.py` | pola, deteksi jejak AI, dan pembersihan pesan (tanpa git) |
| `gitclaim/report.py` | format laporan: JSON, CSV, markdown, diff pesan, `terminal_safe()` |
| `gitclaim/gitutil.py` | pemanggilan git dan pembacaan commit/tag |
| `gitclaim/rewrite.py` | rewrite lewat git-filter-repo |
| `gitclaim/backup.py` | backup, verify, dan restore refs |
| `gitclaim/doctor.py` | pemeriksaan sebelum rewrite |
| `gitclaim/push.py` | rencana `push`, flag porcelain, dan URL remote yang aman dicetak |
| `gitclaim/message.py` | baca/tulis pesan commit (byte non-UTF-8 aman) dan garis gunting `git commit -v` |
| `gitclaim/argparse_id.py` | teks bawaan argparse (usage, error, bantuan) dalam bahasa Indonesia |
| `gitclaim/config.py`, `dates.py`, `hook.py`, `mailmap.py`, `completion.py` | fitur pendukung |

## Menambah pola tool AI

1. Tambahkan section `[tools.<nama>]` di `gitclaim/patterns.toml`
   (format: [docs/patterns.md](docs/patterns.md)).
2. Tambahkan test di `tests/test_tools.py` (satu fungsi per tool) dengan identitas atau
   baris pesan yang benar-benar dipakai tool itu, plus satu contoh yang **tidak** boleh cocok.
   Kasus pembersihan pesan yang lebih umum masuk ke `tests/test_detect_edges.py`.
   Kalau polanya memakai kata umum (mis. nama tool yang juga kata biasa), tambahkan kalimat manusia
   yang mirip ke `HUMAN_LINES` di file yang sama supaya tidak ikut terhapus.
3. Tambahkan baris di tabel "Tool yang dikenali" di `README.md` dan namanya di "Recognised tools"
   di `docs/README.en.md`; `tests/test_docs.py` gagal kalau lupa.
4. Catat di `CHANGELOG.md` bagian `Unreleased`.

## Menambah perintah atau opsi

- Sebut perintah baru di `README.md` dan `docs/README.en.md`; `tests/test_docs.py` gagal kalau lupa.
- Key config baru masuk ke `KEYS` dan `TEMPLATE` di `gitclaim/config.py`, plus daftar key di README.
- Tab completion dibuat otomatis dari parser (`gitclaim/completion.py`), tidak perlu diubah manual.
- Teks dari commit atau tag (subject, identitas, trailer, nama tag) yang dicetak ke terminal lewat `terminal_safe()`, dan output untuk script lewat `emit_json()`.
- Catat di `CHANGELOG.md` bagian `Unreleased`.

## Test

Test membuat repo git sementara (fixture `repo` di `tests/conftest.py`) dan tidak
pernah menyentuh repo ini. Jangan jalankan `gitclaim rewrite` di working copy GitClaim
sendiri saat mencoba-coba; pakai repo uji.

## Gaya commit

[Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`,
`docs:`, `test:`, `refactor:`, `ci:`, `chore:`.
