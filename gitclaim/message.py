"""Baca/tulis pesan commit untuk `clean-msg` dan hook commit-msg, tanpa merusak byte non-UTF-8."""

from __future__ import annotations

import re
import sys
from pathlib import Path

AUTO_COMMENT_CHARS = "#;@!$%^&|:"  # kandidat git untuk core.commentChar=auto


def scissors_re(comment: str = "#") -> re.Pattern[str]:
    """Garis gunting `git commit -v` untuk karakter komentar `comment` (nilai core.commentString/commentChar)."""
    prefix = f"[{re.escape(AUTO_COMMENT_CHARS)}]" if comment == "auto" else re.escape(comment)
    return re.compile(rf"^{prefix} -+ >8 -+\r?$", re.MULTILINE)


def split_scissors(text: str, comment: str = "#") -> tuple[str, str]:
    """(pesan, sisa mulai garis gunting). Sisa kosong kalau tidak ada garis gunting."""
    m = scissors_re(comment).search(text)
    return (text[: m.start()], text[m.start():]) if m else (text, "")


def read_file(path: Path) -> str:
    """Isi file pesan. Repo dengan i18n.commitEncoding lain (mis. latin-1) menulis pesan yang bukan UTF-8;
    byte seperti itu dibawa apa adanya (surrogateescape) supaya file yang ditulis ulang tetap sama persis.
    """
    return path.read_bytes().decode("utf-8", errors="surrogateescape")


def write_file(path: Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8", errors="surrogateescape"))


def read_stdin() -> str:
    """Pesan dari stdin, dibaca sebagai byte supaya pesan non-UTF-8 tidak membuat UnicodeDecodeError."""
    buffer = getattr(sys.stdin, "buffer", None)
    if buffer is None:  # stdin diganti objek teks (mis. di test)
        return sys.stdin.read()
    data: bytes = buffer.read()
    return data.decode("utf-8", errors="surrogateescape")


def write_stdout(text: str) -> None:
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is None:
        sys.stdout.write(text)
        return
    sys.stdout.flush()
    buffer.write(text.encode("utf-8", errors="surrogateescape"))
    buffer.flush()
