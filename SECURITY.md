# Keamanan

GitClaim menulis ulang history git dan bisa force-push, jadi celah keamanan di sini bisa merusak repo
orang.

## Melaporkan celah

Jangan buka issue publik untuk celah keamanan. Laporkan secara privat lewat tab **Security** di repo ini,
lalu pilih **Report a vulnerability** (GitHub private vulnerability reporting).

Sertakan:

- versi GitClaim (`gitclaim --version`), versi git, dan sistem operasi;
- langkah untuk mereproduksi, idealnya dengan repo contoh kecil;
- dampaknya: data apa yang bisa hilang, bocor, atau dijalankan.

## Versi yang didukung

Perbaikan keamanan hanya dibuat untuk versi terbaru di branch `main`.

## Yang termasuk lingkup

- Kehilangan data: rewrite, restore, atau push yang menghapus commit tanpa backup atau tanpa konfirmasi.
- Isi commit atau config yang bisa menjalankan perintah, atau mengubah tampilan terminal.
- Hook `commit-msg` atau `pre-push` yang bisa disalahgunakan.

Commit yang memang kehilangan signature GPG/SSH setelah rewrite bukan celah; itu sudah diperingatkan
oleh `doctor` dan `rewrite`.
