"""Backup & restore refs sebelum/ sesudah rewrite."""

from __future__ import annotations

import time
from pathlib import Path

from gitclaim.gitutil import GitError, git, git_text

NS = "refs/gitclaim/backup"


def create() -> str:
    base = time.strftime("%Y%m%d-%H%M%S")
    existing = set(list_backups())
    ts, n = base, 1
    while ts in existing:  # dua backup di detik yang sama
        n += 1
        ts = f"{base}-{n}"
    out = git_text("for-each-ref", "--format=%(refname) %(objectname)", "refs/heads", "refs/tags")
    current = dict(line.split() for line in out.splitlines() if line)
    refs = list(current)
    updates = "".join(f"create {NS}/{ts}/{ref.removeprefix('refs/')} {sha}\n" for ref, sha in current.items())
    git("update-ref", "--stdin", input=updates.encode())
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
    if refs:
        git("update-ref", "--stdin", input="".join(f"delete {ref}\n" for ref in refs).encode())
    bundle_path(ts).unlink(missing_ok=True)
    return len(refs)


def _order(ts: str) -> tuple[str, int]:
    """Urutan kronologis: 20261214-103000 < ...-2 < ...-10 (bukan urutan string biasa)."""
    parts = ts.split("-")
    n = parts[2] if len(parts) > 2 else ""
    return "-".join(parts[:2]), int(n) if n.isdigit() else 1


def created_at(ts: str) -> int | None:
    """Waktu pembuatan backup (unix, dari namanya yang memakai waktu lokal), atau None kalau namanya asing."""
    try:
        return int(time.mktime(time.strptime("-".join(ts.split("-")[:2]), "%Y%m%d-%H%M%S")))
    except ValueError:
        return None


def _ref_backups() -> set[str]:
    out = git_text("for-each-ref", "--format=%(refname)", NS)
    return {r.removeprefix(NS + "/").split("/", 1)[0] for r in out.splitlines() if r}


def _bundle_backups() -> set[str]:
    folder = bundle_path("x").parent
    return {p.stem for p in folder.glob("*.bundle")} if folder.is_dir() else set()


def list_backups() -> list[str]:
    """Nama backup (dari refs atau bundle), dari yang terlama ke yang terbaru."""
    return sorted(_ref_backups() | _bundle_backups(), key=_order)


def recover(ts: str) -> int:
    """Buat ulang refs backup dari bundle-nya (misalnya refs/gitclaim terhapus). Return jumlah ref."""
    if ts in _ref_backups():
        return 0
    bundle = bundle_path(ts)
    if not bundle.exists():
        raise FileNotFoundError(bundle)
    git("bundle", "verify", "-q", str(bundle))
    git("fetch", "-q", str(bundle), f"+refs/*:{NS}/{ts}/*")
    return len(saved_refs(ts))


def saved_refs(ts: str) -> dict[str, str]:
    """Ref yang disimpan di backup ini: {"refs/heads/main": sha, ...}."""
    prefix = f"{NS}/{ts}/"
    out = git_text("for-each-ref", "--format=%(refname) %(objectname)", prefix)
    pairs = (line.split() for line in out.splitlines() if line)
    saved = {"refs/" + ref.removeprefix(prefix): sha for ref, sha in pairs}
    if not saved and bundle_path(ts).exists():  # refs hilang, baca isi bundle tanpa mengimpornya
        heads = git_text("bundle", "list-heads", str(bundle_path(ts)))
        saved = {ref: sha for sha, ref in (line.split() for line in heads.splitlines() if line)}
    return saved


def plan_restore(ts: str) -> list[tuple[str, str | None, str]]:
    """(ref, sha sekarang atau None, sha di backup) untuk ref yang akan berubah. Tidak mengubah apa pun."""
    current = dict(line.split()[::-1] for line in
                   git_text("for-each-ref", "--format=%(objectname) %(refname)", "refs/heads", "refs/tags")
                   .splitlines() if line)
    return [(ref, current.get(ref), sha) for ref, sha in saved_refs(ts).items() if current.get(ref) != sha]


def new_work(ts: str) -> list[tuple[str, str]]:
    """Commit (sha, subject) di ref yang akan dikembalikan, yang dibuat setelah backup ini.

    Commit hasil rewrite ikut tidak terjangkau setelah restore, dan memang itu tujuannya; yang
    dicari di sini hanya commit dengan waktu committer setelah backup dibuat, yaitu kerja baru
    yang akan ikut hilang dari branch (masih ada di reflog). Kosong kalau isi backup belum ada
    di repo (misalnya hanya ada bundle) atau namanya tidak memuat waktu.
    """
    made = created_at(ts)
    plan = plan_restore(ts)
    tips = [now for _, now, _ in plan if now]
    if made is None or not tips:
        return []
    saved = [f"^{sha}" for sha in saved_refs(ts).values()]
    try:
        out = git_text("log", "--format=%H%x00%ct%x00%s", *tips, *saved, "--")
    except GitError:
        return []
    work = []
    for line in out.splitlines():
        sha, when, subj = line.split("\0", 2)
        if int(when) > made:
            work.append((sha, subj))
    return work


def extra_refs(ts: str) -> list[str]:
    """Branch/tag yang ada sekarang tapi tidak ada di backup; restore tidak menyentuhnya."""
    saved = saved_refs(ts)
    now = git_text("for-each-ref", "--format=%(refname)", "refs/heads", "refs/tags").splitlines()
    return [ref for ref in now if ref and ref not in saved]


def restore(ts: str) -> list[str]:
    recover(ts)
    saved = saved_refs(ts)
    if saved:
        git("update-ref", "--stdin", input="".join(f"update {ref} {sha}\n" for ref, sha in saved.items()).encode())
    return list(saved)


def prune(keep: int, dry_run: bool = False, before: int | None = None) -> list[str]:
    """Hapus backup lama, sisakan `keep` yang terbaru. Return daftar yang (akan) dihapus.

    Dengan `before` (unix), hanya backup yang dibuat sebelum waktu itu yang ikut dihapus;
    `keep` backup terbaru tetap aman.
    """
    names = list_backups()
    old = names[: max(len(names) - keep, 0)]
    if before is not None:
        old = [ts for ts in old if (made := created_at(ts)) is not None and made < before]
    if not dry_run:
        for ts in old:
            delete(ts)
    return old


def verify(ts: str) -> list[str]:
    """Cek bahwa backup ini masih bisa dipakai. Return daftar masalah (kosong = sehat).

    Bundle harus lolos `git bundle verify`, dan setiap commit yang dicatat refs backup harus masih ada.
    Ref tag annotated menunjuk ke objek tag; yang dicek commit di baliknya.
    """
    problems: list[str] = []
    bundle = bundle_path(ts)
    if not bundle.exists():
        problems.append("bundle tidak ada")
    else:
        try:
            git("bundle", "verify", "-q", str(bundle))
        except GitError as e:
            problems.append(f"bundle rusak: {str(e).splitlines()[-1]}")
    prefix = f"{NS}/{ts}/"
    out = git_text("for-each-ref", "--format=%(refname) %(objectname)", prefix)
    for line in out.splitlines():
        ref, sha = line.split()
        if not git_text("rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}", check=False):
            problems.append(f"commit {sha[:12]} untuk refs/{ref.removeprefix(prefix)} hilang")
    return problems
