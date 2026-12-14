"""Alternatif tanpa rewrite: petakan identitas AI ke identitas kamu lewat .mailmap.

`git log`, `git shortlog` dan `git blame` menghormati .mailmap, jadi tampilan author berubah
tanpa mengubah hash commit. GitHub tidak memakai .mailmap untuk grafik contributor.
"""

from __future__ import annotations

from pathlib import Path

from gitclaim.detect import Rules
from gitclaim.gitutil import Commit


def ai_identities(commits: list[Commit], rules: Rules) -> list[tuple[str, str]]:
    """Identitas (nama, email) author/committer yang cocok pola, urut kemunculan pertama."""
    seen: dict[tuple[str, str], None] = {}
    for cm in commits:
        for name, email in ((cm.meta.author_name, cm.meta.author_email),
                            (cm.meta.committer_name, cm.meta.committer_email)):
            if rules.classify(name, email):
                seen.setdefault((name, email), None)
    return list(seen)


def entries(identities: list[tuple[str, str]], me_name: str, me_email: str) -> list[str]:
    return [f"{me_name} <{me_email}> {name} <{email}>" for name, email in identities]


def missing(path: Path, lines: list[str]) -> list[str]:
    """Baris yang belum ada di file .mailmap."""
    existing = set(path.read_text("utf-8").splitlines()) if path.exists() else set()
    return [ln for ln in lines if ln not in existing]


def merge_into(path: Path, lines: list[str]) -> list[str]:
    """Tambahkan baris yang belum ada ke file .mailmap. Return baris yang benar-benar ditambah."""
    existing = path.read_text("utf-8").splitlines() if path.exists() else []
    new = [ln for ln in lines if ln not in existing]
    if new:
        text = "\n".join(existing + new) + "\n"
        path.write_text(text, "utf-8")
    return new
