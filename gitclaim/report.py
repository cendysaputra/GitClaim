"""Format laporan scan/show: teks ringkas, JSON, CSV, markdown, dan diff pesan."""

from __future__ import annotations

import csv
import difflib
import re
from datetime import UTC, datetime
from typing import IO

from gitclaim.detect import Change, Meta
from gitclaim.gitutil import Commit, TagObj

CommitHits = list[tuple[Commit, Change]]
TagHits = list[tuple[TagObj, Change]]


def ident(meta: Meta, role: str) -> str:
    return f"{getattr(meta, role + '_name')} <{getattr(meta, role + '_email')}>"


def summarize(hits: CommitHits, tag_hits: TagHits) -> dict[str, dict[str, int]]:
    """Per tool: {"item": jumlah commit/tag, "<jenis jejak>": jumlah, ...}."""
    per_tool: dict[str, dict[str, int]] = {}
    items = [ch for _, ch in hits] + [ch for _, ch in tag_hits]
    for ch in items:
        for tool in ch.tools:
            row = per_tool.setdefault(tool, {"item": 0})
            row["item"] += 1
        for r in ch.reasons:
            row = per_tool[r.tool or "bot"]
            row[r.kind] = row.get(r.kind, 0) + 1
    return dict(sorted(per_tool.items(), key=lambda kv: (-kv[1]["item"], kv[0])))


def subject(message: str, width: int | None = None) -> str:
    """Baris pertama pesan, dipotong dengan … kalau lebih dari width karakter."""
    line = message.split("\n", 1)[0].rstrip("\r")
    if width and len(line) > width:
        return line[: width - 1] + "…"
    return line


_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def terminal_safe(text: str) -> str:
    """Pesan commit bisa memuat escape ANSI yang mengubah tampilan terminal; ganti karakter kontrolnya."""
    return _CONTROL.sub("\ufffd", text)


def iso_date(timestamp: int) -> str:
    """Unix timestamp → ISO 8601 UTC, mis. 2026-01-31T09:00:00Z."""
    return datetime.fromtimestamp(timestamp, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def human_size(n: int) -> str:
    """Ukuran file yang mudah dibaca: 512 B, 1.5 KB, 34 KB, 2.1 MB."""
    size = float(n)
    for unit in ("B", "KB", "MB"):
        if size < 1024:
            return f"{n} B" if unit == "B" else f"{size:.1f} {unit}" if size < 10 else f"{size:.0f} {unit}"
        size /= 1024
    return f"{size:.1f} GB" if size < 10 else f"{size:.0f} GB"


def scan_items(hits: CommitHits, tag_hits: TagHits) -> list[dict[str, object]]:
    """Hasil scan sebagai list dict (dipakai --json)."""
    return [
        {"kind": "commit", "sha": cm.sha, "date": iso_date(cm.committed_at), "subject": subject(cm.meta.message),
         "author": ident(cm.meta, "author"), "committer": ident(cm.meta, "committer"),
         "tools": ch.tools, "reasons": [str(r) for r in ch.reasons], "signed": cm.signed}
        for cm, ch in hits
    ] + [
        {"kind": "tag", "name": t.name, "sha": t.sha, "date": iso_date(t.tagged_at), "subject": subject(t.message),
         "tagger": f"{t.tagger_name} <{t.tagger_email}>", "tools": ch.tools,
         "reasons": [str(r) for r in ch.reasons], "signed": t.signed}
        for t, ch in tag_hits
    ]


CSV_FIELDS = ["kind", "sha", "date", "name", "subject", "author", "committer", "tagger", "tools", "reasons", "signed"]


def write_csv(items: list[dict[str, object]], stream: IO[str]) -> None:
    """Satu baris per commit/tag; list digabung dengan ' | ' supaya muat di satu sel."""
    writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    for item in items:
        row = {k: " | ".join(map(str, v)) if isinstance(v, list) else v for k, v in item.items()}
        writer.writerow({k: spreadsheet_safe(row.get(k, "")) for k in CSV_FIELDS})


def spreadsheet_safe(value: object) -> object:
    """Subject dan nama ditulis orang lain; sel yang diawali = + - @ dibaca Excel/Sheets sebagai rumus."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def markdown_report(commits: list[Commit], hits: CommitHits, tag_hits: TagHits) -> str:
    def cell(text: str) -> str:
        # < dan > di-escape supaya "Nama <email>" tampil apa adanya, bukan dibaca sebagai tag HTML.
        for raw, safe in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ("|", "\\|"), ("\n", " ")):
            text = text.replace(raw, safe)
        return text

    def code(text: str) -> str:
        # Di dalam `kode` entitas HTML tampil mentah, jadi cukup escape | dan pakai `` kalau ada backtick.
        text = text.replace("|", "\\|").replace("\n", " ")
        fence = "``" if "`" in text else "`"
        pad = " " if fence == "``" else ""
        return f"{fence}{pad}{text}{pad}{fence}"

    tags = f", juga {len(tag_hits)} tag annotated" if tag_hits else ""
    lines = [f"**GitClaim:** {len(hits)} dari {len(commits)} commit ada jejak AI{tags}.", ""]
    if hits or tag_hits:
        lines += ["| Commit | Tanggal | Subject | Tool | Jejak |", "| --- | --- | --- | --- | --- |"]
        for cm, ch in hits:
            lines.append(f"| `{cm.sha[:10]}` | {iso_date(cm.committed_at)[:10]} | {cell(subject(cm.meta.message, 70))} "
                         f"| {', '.join(ch.tools)} | {'<br>'.join(cell(str(r)) for r in ch.reasons)} |")
        for t, ch in tag_hits:
            lines.append(f"| tag {code(t.name)} | {iso_date(t.tagged_at)[:10]} | {cell(subject(t.message, 70))} "
                         f"| {', '.join(ch.tools)} "
                         f"| {'<br>'.join(cell(str(r)) for r in ch.reasons)} |")
    return "\n".join(lines)


def message_diff(old: str, new: str) -> list[str]:
    """Baris pesan yang dihapus/diubah, dalam format unified diff tanpa header."""
    lines = difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=1)
    return [line for line in lines if not line.startswith(("---", "+++"))]
