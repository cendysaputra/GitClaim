"""Pasang/lepas hook commit-msg yang menjalankan `gitclaim clean-msg` di setiap commit baru."""

from __future__ import annotations

import stat
import sys
from pathlib import Path

from gitclaim.gitutil import git_text

MARKER = "# gitclaim commit-msg hook"


def hooks_dir() -> Path:
    custom = git_text("config", "--get", "core.hooksPath", check=False)
    if custom:
        path = Path(custom)
        return path if path.is_absolute() else Path(git_text("rev-parse", "--show-toplevel")) / path
    return Path(git_text("rev-parse", "--git-path", "hooks")).resolve()


def script() -> str:
    python = Path(sys.executable).as_posix()
    return (
        "#!/bin/sh\n"
        f"{MARKER}\n"
        "# Hapus atribusi AI dari pesan commit sebelum commit dibuat.\n"
        f'exec "{python}" -m gitclaim clean-msg "$1"\n'
    )


def status() -> str:
    """'installed', 'foreign' (ada hook lain), atau 'absent'."""
    path = hooks_dir() / "commit-msg"
    if not path.exists():
        return "absent"
    return "installed" if MARKER in path.read_text("utf-8", errors="replace") else "foreign"


def install(force: bool = False) -> Path:
    path = hooks_dir() / "commit-msg"
    if status() == "foreign":
        if not force:
            raise FileExistsError(path)
        path.replace(path.with_name("commit-msg.bak"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(script(), "utf-8", newline="\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def uninstall() -> bool:
    path = hooks_dir() / "commit-msg"
    if status() != "installed":
        return False
    path.unlink()
    backup = path.with_name("commit-msg.bak")
    if backup.exists():
        backup.replace(path)
    return True
