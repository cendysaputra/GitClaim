"""Parsing tanggal untuk --since."""

from __future__ import annotations

from datetime import datetime


def parse_since(value: str) -> int:
    """Tanggal ISO (2026-01-31, 2026-01-31T09:00, 2026-01-31 09:00+07:00) atau @unix → unix timestamp.

    Tanggal tanpa zona waktu dianggap waktu lokal.
    """
    value = value.strip()
    if value.startswith("@") and value[1:].isdigit():
        return int(value[1:])
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError(f"Tanggal '{value}' tidak dikenali. Contoh: 2026-01-31 atau 2026-01-31T09:00+07:00") from None
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return int(dt.timestamp())
