"""Pesan bawaan argparse dalam bahasa Indonesia, supaya error dan bantuan tidak campur bahasa.

argparse mengambil teksnya lewat `argparse._` (gettext). Teks yang tidak ada di sini tetap tampil
apa adanya, jadi versi Python yang mengubah sebagian pesan hanya kembali ke bahasa Inggris.
"""

from __future__ import annotations

import argparse

MESSAGES = {
    "usage: ": "pemakaian: ",
    "%(prog)s: error: %(message)s\n": "%(prog)s: kesalahan: %(message)s\n",
    "%(prog)s: warning: %(message)s\n": "%(prog)s: peringatan: %(message)s\n",
    "positional arguments": "argumen",
    "options": "opsi",
    "show this help message and exit": "tampilkan bantuan ini lalu keluar",
    "the following arguments are required: %s": "argumen ini wajib diisi: %s",
    "one of the arguments %s is required": "salah satu dari %s wajib diisi",
    "unrecognized arguments: %s": "argumen tidak dikenal: %s",
    "invalid choice: %(value)r (choose from %(choices)s)": "pilihan tidak dikenal: %(value)r (pilih dari %(choices)s)",
    "invalid %(type)s value: %(value)r": "nilai %(type)s tidak valid: %(value)r",
    "argument %(argument_name)s: %(message)s": "argumen %(argument_name)s: %(message)s",
    "not allowed with argument %s": "tidak bisa dipakai bersama %s",
    "expected one argument": "butuh satu nilai",
    "expected at least one argument": "butuh paling sedikit satu nilai",
    "expected at most one argument": "butuh paling banyak satu nilai",
    "ambiguous option: %(option)s could match %(matches)s": "opsi %(option)s ambigu, bisa berarti %(matches)s",
    "ignored explicit argument %r": "nilai %r diabaikan karena opsi ini tidak memakai nilai",
    "can't open '%(filename)s': %(error)s": "tidak bisa membuka '%(filename)s': %(error)s",
}


def translate(message: str) -> str:
    return MESSAGES.get(message, message)


def install() -> None:
    """Pasang terjemahan; aman dipanggil berkali-kali."""
    setattr(argparse, "_", translate)  # noqa: B010 - argparse tidak mendeklarasikan `_` untuk type checker
