"""Pemeriksaan lingkungan sebelum rewrite: git, git-filter-repo, identitas, status repo."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from gitclaim import __version__, backup, hook, rewrite
from gitclaim import config as cfgmod
from gitclaim.detect import Rules, header_breakers
from gitclaim.gitutil import (
    GitError,
    config,
    current_branch,
    detached_head_unreferenced,
    explain,
    git_text,
    head_is_born,
    in_progress_operation,
    is_clean,
    is_shallow,
    local_refs,
    object_format,
    other_worktrees,
    read_commits,
    toplevel,
)


@dataclass
class Check:
    name: str
    ok: bool
    detail: str
    fatal: bool = True  # False = cuma peringatan


def config_check(root: str) -> Check:
    """Config yang rusak membuat semua perintah gagal, jadi cek juga saat --no-config dipakai."""
    files = [p for p in (cfgmod.user_config_path(), Path(root) / cfgmod.REPO_FILE) if p.is_file()]
    if not files:
        return Check("config", True, "tidak ada file config")
    for path in files:
        try:
            cfgmod.read_file(path)
        except cfgmod.ConfigError as e:
            return Check("config", False, str(e))
    return Check("config", True, ", ".join(str(p) for p in files))


def signed_check() -> Check:
    """Commit ber-signature kehilangan signature-nya kalau ikut di-rewrite; hanya peringatan."""
    refs = local_refs()
    signed = sum(cm.signed for cm in read_commits(refs)) if refs else 0
    detail = (f"{signed} commit ber-signature (GPG/SSH); signature hilang kalau commit itu di-rewrite"
              if signed else "tidak ada commit ber-signature")
    return Check("signature", not signed, detail, fatal=False)


def run(rules: Rules, name: str | None = None, email: str | None = None) -> list[Check]:
    checks: list[Check] = [Check("gitclaim", True, f"versi {__version__}")]

    ver = rewrite.git_version()
    ver_s = ".".join(map(str, ver)) or "?"
    checks.append(Check("git", not ver or ver >= rewrite.MIN_GIT, f"versi {ver_s}"))

    try:
        import git_filter_repo  # noqa: F401, PLC0415  -- dicek saat dipakai, supaya error-nya jelas
        checks.append(Check("git-filter-repo", True, "terpasang"))
    except ImportError:
        checks.append(Check("git-filter-repo", False, "tidak ditemukan (pip install git-filter-repo)"))

    name = name or config("user.name")
    email = email or config("user.email")
    if not name or not email:
        checks.append(Check("identitas", False, "user.name/user.email belum di-set"))
    elif header_breakers(name) or header_breakers(email):
        checks.append(Check("identitas", False, "nama/email memuat < > atau baris baru, yang merusak header commit"))
    elif rules.classify(name, email):
        checks.append(Check("identitas", False, f"{name} <{email}> cocok dengan pola AI"))
    else:
        checks.append(Check("identitas", True, f"{name} <{email}>"))

    try:
        refs = len(local_refs())
        checks.append(Check("commit", refs > 0, f"{refs} branch/tag" if refs else "repo belum punya commit"))
        op = in_progress_operation()
        checks.append(Check("operasi git", op is None, f"{op} belum selesai" if op else "tidak ada yang tertunda"))
        checks.append(Check("working tree", is_clean(), "bersih" if is_clean() else "ada perubahan belum di-commit"))
        checks.append(head_check())
        fmt = object_format()
        checks.append(Check("format hash", fmt == "sha1",
                            "SHA-1" if fmt == "sha1" else "SHA-256, belum didukung git-filter-repo (scan tetap bisa)"))
        shallow = is_shallow()
        checks.append(Check("clone", not shallow, "shallow" if shallow else "lengkap"))
        busy = other_worktrees()
        checks.append(Check("worktree", not busy,
                            ", ".join(f"{b} di {p}" for p, b in busy) if busy else "tidak ada worktree lain"))
        state = hook.status()
        detail = {"installed": "terpasang", "foreign": "ada hook commit-msg lain",
                  "absent": "belum dipasang (gitclaim hook install)"}[state]
        stale = hook.python_missing()
        if stale:
            detail = "terpasang, tapi Python-nya sudah tidak ada (pasang ulang: gitclaim hook install)"
        elif state == "installed" and hook.python_lacks_gitclaim():
            stale = True
            detail = "terpasang, tapi gitclaim sudah tidak ada di Python-nya (pasang ulang: gitclaim hook install)"
        checks.append(Check("hook commit-msg", state == "installed" and not stale, detail, fatal=False))
        remotes = git_text("remote").split()
        checks.append(Check("remote", bool(remotes),
                            ", ".join(remotes) if remotes else "belum ada (rewrite tetap bisa, push butuh remote)",
                            fatal=False))
        checks.append(config_check(toplevel()))
        checks.append(signed_check())
        checks.append(backup_check())
        checks.append(mirror_check())
    except GitError as e:
        checks.append(Check("repo", False, explain(e) or str(e)))
    return checks


def head_check() -> Check:
    """Commit lepas di HEAD yang detached tidak ikut rewrite maupun backup, jadi rewrite menolak jalan."""
    if branch := current_branch():
        return Check("HEAD", True, f"di branch {branch}" if head_is_born() else
                     f"di branch {branch} yang belum punya commit (branch lain tetap di-rewrite)")
    if detached_head_unreferenced():
        return Check("HEAD", False, "detached di commit yang tidak ada di branch/tag mana pun (git switch -c NAMA)")
    return Check("HEAD", True, "detached di commit yang ada di branch/tag")


def backup_check() -> Check:
    """Backup terbaru harus bisa dipakai; kalau rusak, restore setelah rewrite tidak bisa diandalkan."""
    names = backup.list_backups()
    if not names:
        return Check("backup", True, "belum ada (dibuat otomatis saat rewrite)", fatal=False)
    latest = names[-1]
    problems = backup.verify(latest)
    if problems:
        return Check("backup", False, f"terbaru {latest}: {'; '.join(problems)}", fatal=False)
    return Check("backup", True, f"{len(names)} backup, terbaru {latest} utuh", fatal=False)


def mirror_remotes() -> list[str]:
    """Remote yang push-nya ikut membawa refs/gitclaim: mirror = true atau refspec push yang mencakup semua refs."""
    out = git_text("config", "--get-regexp", r"^remote\..*\.(mirror|push)$", check=False)
    found: list[str] = []
    for line in out.splitlines():
        key, _, value = line.partition(" ")
        name, _, kind = key.removeprefix("remote.").rpartition(".")
        src = value.lstrip("+").split(":", 1)[0]
        if kind == "mirror":
            wide = value.lower() in ("", "true", "yes", "on", "1")  # "mirror" tanpa nilai juga berarti true
        else:
            wide = src in ("refs/*", "*") or src.startswith("refs/gitclaim/")
        if wide and name not in found:
            found.append(name)
    return found


def mirror_check() -> Check:
    """Backup menyimpan history lama, termasuk jejak AI-nya; push --mirror ikut mengirimnya ke remote."""
    mirrored = mirror_remotes()
    if not mirrored:
        return Check("push mirror", True, "tidak ada remote yang ikut mem-push refs/gitclaim", fatal=False)
    return Check("push mirror", False,
                 f"{', '.join(mirrored)} mem-push semua refs, termasuk backup berisi history lama "
                 "(pakai gitclaim push, atau hapus backup dulu)", fatal=False)
