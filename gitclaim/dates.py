"""Parsing tanggal untuk --since dan --until."""

from __future__ import annotations

import re
import time
from datetime import datetime, timedelta

DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RELATIVE_RE = re.compile(r"^(\d+)\s*([hdwy])$", re.IGNORECASE)
# "2 minggu", "3 hari lalu", "12 jam yang lalu": sama dengan 2w, 3d, 12h
RELATIVE_ID_RE = re.compile(r"^(\d+)\s*(jam|hari|minggu|tahun)(?:\s+(?:yang\s+)?lalu)?$", re.IGNORECASE)
ID_UNITS = {"jam": "h", "hari": "d", "minggu": "w", "tahun": "y"}
UNIT_SECONDS = {"h": 3600, "d": 86400, "w": 7 * 86400, "y": 365 * 86400}  # y = 365 hari, tanpa kabisat
DAY_WORDS = {"today": 0, "hari-ini": 0, "yesterday": 1, "kemarin": 1}  # berapa hari ke belakang


def _day_start(days_ago: int, now: float | None) -> datetime:
    """Awal hari (00:00 waktu lokal) `days_ago` hari sebelum `now`."""
    today = datetime.fromtimestamp(time.time() if now is None else now).date()
    return datetime.combine(today - timedelta(days=days_ago), datetime.min.time()).astimezone()


def parse_since(value: str, now: float | None = None) -> int:
    """Tanggal ISO (2026-01-31, 2026-01-31T09:00, 2026-01-31 09:00+07:00), @unix, atau relatif
    (12h, 30d, 2w, 1y, atau "2 minggu lalu": jam/hari/minggu/tahun ke belakang dari sekarang), atau today/yesterday
    (juga hari-ini/kemarin: awal hari itu) → unix timestamp.

    Tanggal tanpa zona waktu dianggap waktu lokal.
    """
    value = value.strip()
    if value.lower() in DAY_WORDS:
        return int(_day_start(DAY_WORDS[value.lower()], now).timestamp())
    if value.startswith("@") and value[1:].isdigit():
        return int(value[1:])
    if rel := RELATIVE_RE.match(value):
        count, unit = rel.group(1), rel.group(2).lower()
    elif rel_id := RELATIVE_ID_RE.match(value):
        count, unit = rel_id.group(1), ID_UNITS[rel_id.group(2).lower()]
    else:
        count = unit = ""
    if count:
        now = time.time() if now is None else now
        return int(now) - int(count) * UNIT_SECONDS[unit]
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError(
            f"Tanggal '{value}' tidak dikenali. Contoh: 2026-01-31, 2026-01-31T09:00+07:00, 30d, 2w, "
            "\"2 minggu lalu\", kemarin, atau @1767225600 (satuan relatif: jam, hari, minggu, tahun)"
        ) from None
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return int(dt.timestamp())


def parse_until(value: str, now: float | None = None) -> int:
    """Seperti parse_since, tapi tanggal tanpa jam (2026-01-31) berarti sampai akhir hari itu.

    Hasilnya batas atas inklusif: commit pada detik terakhir hari itu masih ikut.
    """
    stripped = value.strip()
    if stripped.lower() in DAY_WORDS:
        end = _day_start(DAY_WORDS[stripped.lower()] - 1, now)
        return int(end.timestamp()) - 1
    if DATE_ONLY_RE.match(stripped):
        start = datetime.fromisoformat(stripped).astimezone()
        end = (start.replace(tzinfo=None) + timedelta(days=1)).astimezone()
        return int(end.timestamp()) - 1
    return parse_since(value, now)


def ago(seconds: float) -> str:
    """Umur dalam kata-kata yang mudah dibaca: 'baru saja', '5 menit lalu', '3 jam lalu', '2 hari lalu'."""
    seconds = max(0, int(seconds))
    for unit, size in (("hari", 86400), ("jam", 3600), ("menit", 60)):
        if seconds >= size:
            return f"{seconds // size} {unit} lalu"
    return "baru saja"
