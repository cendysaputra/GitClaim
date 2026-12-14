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
pytest
```

Atau sekaligus: `make check`. CI menjalankan hal yang sama di Linux, Windows, dan macOS.

## Menambah pola tool AI

1. Tambahkan section `[tools.<nama>]` di `gitclaim/patterns.toml`
   (format: [docs/patterns.md](docs/patterns.md)).
2. Tambahkan test di `tests/test_detect.py` dengan identitas atau baris pesan yang
   benar-benar dipakai tool itu, plus satu contoh yang **tidak** boleh cocok.
3. Catat di `CHANGELOG.md` bagian `Unreleased`.

## Menambah perintah atau opsi

- Sebut perintah baru di `README.md` dan `docs/README.en.md`; `tests/test_docs.py` gagal kalau lupa.
- Key config baru masuk ke `KEYS` dan `TEMPLATE` di `gitclaim/config.py`, plus daftar key di README.
- Tab completion dibuat otomatis dari parser (`gitclaim/completion.py`), tidak perlu diubah manual.
- Catat di `CHANGELOG.md` bagian `Unreleased`.

## Test

Test membuat repo git sementara (fixture `repo` di `tests/conftest.py`) dan tidak
pernah menyentuh repo ini. Jangan jalankan `gitclaim rewrite` di working copy GitClaim
sendiri saat mencoba-coba; pakai repo uji.

## Gaya commit

[Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`,
`docs:`, `test:`, `refactor:`, `ci:`, `chore:`.
