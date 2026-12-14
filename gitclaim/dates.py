"""Parsing tanggal untuk --since dan --until."""

from __future__ import annotations

import re
import time
from datetime import datetime, timedelta

DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RELATIVE_RE = re.compile(r"^(\d+)\s*([hdwy])$", re.IGNORECASE)
UNIT_SECONDS = {"h": 3600, "d": 86400, "w": 7 * 86400, "y": 365 * 86400}  # y = 365 hari, tanpa kabisat


def parse_since(value: str, now: float | None = None) -> int:
    """Tanggal ISO (2026-01-31, 2026-01-31T09:00, 2026-01-31 09:00+07:00), @unix, atau relatif
    (12h, 30d, 2w, 1y: jam/hari/minggu/tahun ke belakang dari sekarang) → unix timestamp.

    Tanggal tanpa zona waktu dianggap waktu lokal.
    """
    value = value.strip()
    if value.startswith("@") and value[1:].isdigit():
        return int(value[1:])
    rel = RELATIVE_RE.match(value)
    if rel:
        now = time.time() if now is None else now
        return int(now) - int(rel.group(1)) * UNIT_SECONDS[rel.group(2).lower()]
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError(
            f"Tanggal '{value}' tidak dikenali. Contoh: 2026-01-31, 2026-01-31T09:00+07:00, 30d, atau 1y"
        ) from None
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return int(dt.timestamp())


def parse_until(value: str, now: float | None = None) -> int:
    """Seperti parse_since, tapi tanggal tanpa jam (2026-01-31) berarti sampai akhir hari itu.

    Hasilnya batas atas inklusif: commit pada detik terakhir hari itu masih ikut.
    """
    stripped = value.strip()
    if DATE_ONLY_RE.match(stripped):
        start = datetime.fromisoformat(stripped).astimezone()
        end = (start.replace(tzinfo=None) + timedelta(days=1)).astimezone()
        return int(end.timestamp()) - 1
    return parse_since(value, now)
