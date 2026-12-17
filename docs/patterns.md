# Format file pola

GitClaim mendeteksi jejak AI dari file TOML. Pola bawaan ada di
[`gitclaim/patterns.toml`](../gitclaim/patterns.toml); file tambahan dipasang lewat
`--patterns file.toml` atau key `patterns` di `.gitclaim.toml`. Pola dari semua file
digabung, tidak saling menimpa.

Semua nilai adalah regex Python yang dicocokkan secara case-insensitive. Tulis dengan
string kutip tunggal (`'...'`) supaya backslash tidak perlu di-escape dua kali.

## Section

### `[tools.<nama>]`

Satu section per tool AI. Nama tool dipakai di output `scan`, di `--only` / `--exclude`,
dan di `gitclaim patterns`.

| Key | Dicocokkan ke | Efek |
| --- | --- | --- |
| `identities` | `"Nama <email>"` author, committer, tagger, dan nilai trailer | author/committer/tagger diganti identitas kamu; trailer dihapus |
| `message_lines` | setiap baris pesan commit atau tag | baris dihapus utuh |
| `subject_prefixes` | awal baris pertama pesan | bagian yang cocok dibuang, sisa subject tetap |
| `trailer_keys` | nama trailer (tidak peka huruf besar) | ditambahkan ke daftar trailer yang boleh dihapus kalau nilainya identitas AI, untuk semua tool |

### `[ai]`

- `trailer_keys`: nama trailer yang boleh dihapus kalau nilainya identitas AI
  (misalnya `Co-authored-by`, `Signed-off-by`). Perbandingan tidak peka huruf besar.
- `identities`, `message_lines`, `subject_prefixes` di section ini tetap didukung
  (format lama) dan muncul dengan nama tool `lainnya`.

### `[bots]`

- `identities`: bot non-AI seperti dependabot. Hanya diproses dengan `--include-bots`.

## Tips

- Pakai `^` dan `<` untuk mengunci nama: `'^copilot <'` cocok dengan author bernama
  persis "Copilot", tapi tidak dengan "Copilot Fan".
- Escape titik di email: `'noreply@anthropic\.com'`.
- Untuk `message_lines`, tulis pola satu baris lengkap (`'^\s*...\s*$'`) supaya tidak
  menghapus baris yang kebetulan menyebut nama tool.
- Untuk bot GitHub, kunci ke login lengkapnya termasuk `[bot]`: `'sourcery-ai\[bot\]'`.
  Substring seperti `'copilot-pull-request-reviewer'` juga cocok dengan login lain yang lebih panjang.
- Cek satu identitas atau baris dengan `gitclaim patterns --patterns file.toml --match "Nama <email>"`.
  Exit code 0 kalau cocok, 1 kalau tidak.
- Cek semua author di repo sekaligus:
  `git log --format="%an <%ae>" | sort -u | gitclaim patterns --patterns file.toml --match -`.
  Baris yang cocok diberi tanda ✓ beserta alasannya.
- Cek hasilnya dulu dengan `gitclaim patterns` dan `gitclaim scan` sebelum rewrite.

Contoh lengkap: [`examples/patterns.toml`](../examples/patterns.toml).
