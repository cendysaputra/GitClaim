"""Pasang/lepas hook commit-msg yang menjalankan `gitclaim clean-msg` di setiap commit baru."""

from __future__ import annotations

import stat
import subprocess  # nosec B404
import sys
from pathlib import Path

from gitclaim.gitutil import git_text

MARKER = "# gitclaim commit-msg hook"


def hooks_dir() -> Path:
    # --type=path: git sendiri mengembangkan ~/ dan ~user/ di core.hooksPath
    custom = git_text("config", "--type=path", "--get", "core.hooksPath", check=False)
    if custom:
        path = Path(custom)
        return path if path.is_absolute() else Path(git_text("rev-parse", "--show-toplevel")) / path
    return Path(git_text("rev-parse", "--git-path", "hooks")).resolve()


MODES = {
    "clean": ("# Hapus atribusi AI dari pesan commit sebelum commit dibuat.", ""),
    "check": ("# Tolak commit yang pesannya masih memuat atribusi AI.", " --check"),
}


def sh_quote(value: str) -> str:
    """Kutip tunggal untuk sh: $, ` dan " di path tidak ikut dijalankan atau dikembangkan."""
    return "'" + value.replace("'", "'\\''") + "'"


def sh_unquote(value: str) -> str | None:
    """Kebalikan sh_quote (juga menerima bentuk lama "..."); None kalau bukan kutipan."""
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return value[1:-1]
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("'\\''", "'")
    return None


def script(mode: str = "clean") -> str:
    python = Path(sys.executable).as_posix()
    comment, flag = MODES[mode]
    # Kalau venv tempat gitclaim dipasang sudah dihapus, jangan sampai semua commit ikut gagal.
    return (
        "#!/bin/sh\n"
        f"{MARKER}\n"
        f"{comment}\n"
        f"PY={sh_quote(python)}\n"
        # Python-nya ada tapi gitclaim sudah di-uninstall dari sana: pakai gitclaim di PATH, jangan blokir commit.
        'if [ -x "$PY" ] && "$PY" -c "import gitclaim" 2>/dev/null; then\n'
        f'  exec "$PY" -m gitclaim clean-msg{flag} "$1"\n'
        "fi\n"
        f'if command -v gitclaim >/dev/null 2>&1; then exec gitclaim clean-msg{flag} "$1"; fi\n'
        'echo "gitclaim: tidak ditemukan, pesan commit tidak dicek. Pasang ulang: gitclaim hook install" >&2\n'
        "exit 0\n"
    )


def status() -> str:
    """'installed', 'foreign' (ada hook lain), atau 'absent'."""
    path = hooks_dir() / "commit-msg"
    if not path.exists():
        return "absent"
    return "installed" if MARKER in path.read_text("utf-8", errors="replace") else "foreign"


def installed_mode() -> str | None:
    """'clean' atau 'check' untuk hook gitclaim yang terpasang, None kalau tidak ada."""
    if status() != "installed":
        return None
    text = (hooks_dir() / "commit-msg").read_text("utf-8", errors="replace")
    return "check" if "clean-msg --check" in text else "clean"


def saved_python() -> Path | None:
    """Python yang ditulis di hook gitclaim yang terpasang, None kalau tidak ada hook atau baris PY=."""
    if status() != "installed":
        return None
    for line in (hooks_dir() / "commit-msg").read_text("utf-8", errors="replace").splitlines():
        if line.startswith("PY="):
            value = sh_unquote(line[3:])
            if value is not None:
                return Path(value)
    return None


def python_missing() -> bool:
    """True kalau hook gitclaim terpasang tapi Python yang ditulis di dalamnya sudah tidak ada."""
    python = saved_python()
    return python is not None and not python.exists()


def python_lacks_gitclaim() -> bool:
    """True kalau Python di hook masih ada tapi tidak bisa mengimpor gitclaim (sudah di-uninstall dari sana)."""
    python = saved_python()
    if python is None or not python.exists():
        return False
    # Yang dijalankan hanya Python yang ditulis di hook repo ini, tanpa shell.
    try:
        result = subprocess.run(  # nosec B603
            [str(python), "-c", "import gitclaim"], capture_output=True, timeout=30, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return True
    return result.returncode != 0


def backup_name(path: Path) -> Path:
    """commit-msg.bak, atau commit-msg.bak.1, .bak.2, ... kalau yang lebih awal sudah ada.

    Cadangan lama tidak pernah ditimpa: `uninstall` memulihkan commit-msg.bak (hook paling awal).
    """
    candidate = path.with_name("commit-msg.bak")
    n = 0
    while candidate.exists():
        n += 1
        candidate = path.with_name(f"commit-msg.bak.{n}")
    return candidate


def install(force: bool = False, mode: str = "clean") -> Path:
    path = hooks_dir() / "commit-msg"
    if status() == "foreign":
        if not force:
            raise FileExistsError(path)
        path.replace(backup_name(path))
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
