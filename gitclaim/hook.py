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


MODES = {
    "clean": ("# Hapus atribusi AI dari pesan commit sebelum commit dibuat.", ""),
    "check": ("# Tolak commit yang pesannya masih memuat atribusi AI.", " --check"),
}


def script(mode: str = "clean") -> str:
    python = Path(sys.executable).as_posix()
    comment, flag = MODES[mode]
    return (
        "#!/bin/sh\n"
        f"{MARKER}\n"
        f"{comment}\n"
        f'exec "{python}" -m gitclaim clean-msg{flag} "$1"\n'
    )


def status() -> str:
    """'installed', 'foreign' (ada hook lain), atau 'absent'."""
    path = hooks_dir() / "commit-msg"
    if not path.exists():
        return "absent"
    return "installed" if MARKER in path.read_text("utf-8", errors="replace") else "foreign"


def install(force: bool = False, mode: str = "clean") -> Path:
    path = hooks_dir() / "commit-msg"
    if status() == "foreign":
        if not force:
            raise FileExistsError(path)
        path.replace(path.with_name("commit-msg.bak"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(script(mode), "utf-8", newline="\n")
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
