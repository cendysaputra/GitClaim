"""Backup & restore refs sebelum/ sesudah rewrite."""

from __future__ import annotations

import time
from pathlib import Path

from gitclaim.gitutil import git, git_text, local_refs

NS = "refs/gitclaim/backup"


def create() -> str:
    base = time.strftime("%Y%m%d-%H%M%S")
    existing = set(list_backups())
    ts, n = base, 1
    while ts in existing:  # dua backup di detik yang sama
        n += 1
        ts = f"{base}-{n}"
    refs = local_refs()
    for ref in refs:
        sha = git_text("rev-parse", ref)
        git("update-ref", f"{NS}/{ts}/{ref.removeprefix('refs/')}", sha)
    bundle = bundle_path(ts)
    bundle.parent.mkdir(exist_ok=True)
    git("bundle", "create", str(bundle), *refs)
    return ts


def bundle_path(ts: str) -> Path:
    return Path(git_text("rev-parse", "--absolute-git-dir")) / "gitclaim" / f"{ts}.bundle"


def delete(ts: str) -> int:
    """Hapus satu backup (refs + bundle). Return jumlah ref yang dihapus."""
    prefix = f"{NS}/{ts}/"
    refs = [r for r in git_text("for-each-ref", "--format=%(refname)", prefix).splitlines() if r]
    for ref in refs:
        git("update-ref", "-d", ref)
    bundle_path(ts).unlink(missing_ok=True)
    return len(refs)


def _order(ts: str) -> tuple[str, int]:
    """Urutan kronologis: 20261214-103000 < ...-2 < ...-10 (bukan urutan string biasa)."""
    parts = ts.split("-")
    n = parts[2] if len(parts) > 2 else ""
    return "-".join(parts[:2]), int(n) if n.isdigit() else 1


def list_backups() -> list[str]:
    """Nama backup, dari yang terlama ke yang terbaru."""
    out = git_text("for-each-ref", "--format=%(refname)", NS)
    names = {r.removeprefix(NS + "/").split("/", 1)[0] for r in out.splitlines() if r}
    return sorted(names, key=_order)


def restore(ts: str) -> list[str]:
    prefix = f"{NS}/{ts}/"
    out = git_text("for-each-ref", "--format=%(refname) %(objectname)", prefix)
    restored = []
    for line in out.splitlines():
        ref, sha = line.split()
        target = "refs/" + ref.removeprefix(prefix)
        git("update-ref", target, sha)
        restored.append(target)
    return restored


def prune(keep: int) -> list[str]:
    """Hapus backup lama, sisakan `keep` yang terbaru. Return daftar yang dihapus."""
    names = list_backups()
    old = names[: max(len(names) - keep, 0)]
    for ts in old:
        delete(ts)
    return old
