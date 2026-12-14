"""Backup & restore refs sebelum/ sesudah rewrite."""

from __future__ import annotations

import time
from pathlib import Path

from gitclaim.gitutil import git, git_text, local_refs

NS = "refs/gitclaim/backup"


def create() -> str:
    ts = time.strftime("%Y%m%d-%H%M%S")
    refs = local_refs()
    for ref in refs:
        sha = git_text("rev-parse", ref)
        git("update-ref", f"{NS}/{ts}/{ref.removeprefix('refs/')}", sha)
    git_dir = Path(git_text("rev-parse", "--absolute-git-dir"))
    bundle = git_dir / "gitclaim" / f"{ts}.bundle"
    bundle.parent.mkdir(exist_ok=True)
    git("bundle", "create", str(bundle), *refs)
    return ts


def list_backups() -> list[str]:
    out = git_text("for-each-ref", "--format=%(refname)", NS)
    names = {r.removeprefix(NS + "/").split("/", 1)[0] for r in out.splitlines() if r}
    return sorted(names)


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
