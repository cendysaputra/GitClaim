"""Parsing tanggal untuk --since."""

from __future__ import annotations

import re
import time
from datetime import datetime

RELATIVE_RE = re.compile(r"^(\d+)\s*([hdw])$", re.IGNORECASE)
UNIT_SECONDS = {"h": 3600, "d": 86400, "w": 7 * 86400}


def parse_since(value: str, now: float | None = None) -> int:
    """Tanggal ISO (2026-01-31, 2026-01-31T09:00, 2026-01-31 09:00+07:00), @unix, atau relatif
    (12h, 30d, 2w: jam/hari/minggu ke belakang dari sekarang) → unix timestamp.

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
            f"Tanggal '{value}' tidak dikenali. Contoh: 2026-01-31, 2026-01-31T09:00+07:00, atau 30d"
        ) from None
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return int(dt.timestamp())
