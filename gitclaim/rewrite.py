"""Rewrite history pakai git-filter-repo sebagai library."""

from __future__ import annotations

import contextlib
import io
import os
import sys
from typing import Any

from gitclaim.detect import Meta, Rules, transform, transform_tag
from gitclaim.gitutil import GitError, git, git_text


def _d(b: bytes) -> str:
    return b.decode("utf-8", errors="surrogateescape")


def _e(s: str) -> bytes:
    return s.encode("utf-8", errors="surrogateescape")


MIN_GIT = (2, 36)


def git_version() -> tuple[int, ...]:
    out = git_text("version")  # "git version 2.43.0" / "git version 2.45.1.windows.1"
    nums = []
    for part in out.split()[2].split("."):
        if not part.isdigit():
            break
        nums.append(int(part))
    return tuple(nums)


def ensure_available() -> None:
    """Pastikan git-filter-repo bisa di-import dan versi git cukup baru."""
    try:
        import git_filter_repo  # noqa: F401, PLC0415  -- dicek saat dipakai, supaya error-nya jelas
    except ImportError:
        raise GitError("Modul git-filter-repo tidak ditemukan. Install: pip install git-filter-repo") from None
    ver = git_version()
    if ver and ver < MIN_GIT:
        need = ".".join(map(str, MIN_GIT))
        raise GitError(f"git {'.'.join(map(str, ver))} terlalu lama, butuh git >= {need} untuk git-filter-repo.")


def _remote_config() -> list[tuple[str, str]]:
    out = git_text("config", "--get-regexp", r"^remote\.", check=False)
    pairs = []
    for line in out.splitlines():
        key, _, value = line.partition(" ")
        pairs.append((key, value))
    return pairs


def _remote_name(key: str) -> str:
    """remote.<nama>.<variabel> → nama; nama remote boleh memuat titik (remote.gh.mirror.url → gh.mirror)."""
    return key.removeprefix("remote.").rsplit(".", 1)[0]


def _restore_remotes(before: list[tuple[str, str]]) -> list[str]:
    """Beberapa versi git-filter-repo menghapus remote `origin`. Pasang lagi kalau hilang."""
    present = {_remote_name(k) for k, _ in _remote_config()}
    restored = []
    for key, value in before:
        name = _remote_name(key)
        if name in present:
            continue
        git("config", "--add", key, value)
        if name not in restored:
            restored.append(name)
    return restored


def commit_map(repo: str) -> dict[str, str]:
    """{sha lama: sha baru} dari rewrite terakhir (`.git/filter-repo/commit-map`), kosong kalau tidak ada."""
    git_dir = git_text("-C", repo, "rev-parse", "--absolute-git-dir")
    path = os.path.join(git_dir, "filter-repo", "commit-map")
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="ascii") as f:
        rows = [line.split() for line in f.read().splitlines()[1:]]  # baris pertama: "old new"
    return {row[0]: row[1] for row in rows if len(row) == 2}


def move_detached_head(repo: str, old_head: str) -> str | None:
    """HEAD yang detached tidak ikut dipindah git-filter-repo; arahkan ke versi barunya. Return sha baru."""
    new = commit_map(repo).get(old_head)
    if not new or new == old_head:
        return None
    git("-C", repo, "update-ref", "--no-deref", "HEAD", new, old_head)
    return new


def original_of(repo: str, new_head: str) -> str | None:
    """Kebalikan move_detached_head: commit asal dari `new_head` menurut rewrite terakhir, kalau masih ada."""
    old = next((o for o, n in commit_map(repo).items() if n == new_head and o != n), None)
    if old is None or git_text("-C", repo, "cat-file", "-t", old, check=False) != "commit":
        return None
    return old


def _timestamp(date: bytes | None) -> int:
    """b"1700000000 +0700" (format filter-repo) → 1700000000."""
    return int(date.split()[0]) if date else 0


def run(repo: str, refs: list[str], rules: Rules, me_name: str, me_email: str, tags: bool = True,
        since: int | None = None, until: int | None = None) -> tuple[int, int]:
    """Rewrite commit (dan tag annotated kalau `tags`). Return (jumlah commit, jumlah tag) yang diubah.

    Dengan `since`/`until`, hanya commit/tag dengan tanggal committer/tagger di antara keduanya
    (inklusif) yang metadatanya diubah.
    """
    import git_filter_repo as fr  # noqa: PLC0415  -- dimuat saat rewrite saja, supaya scan tetap cepat

    changed = 0
    changed_tags = 0

    def outside(date: bytes | None) -> bool:
        when = _timestamp(date)
        return (since is not None and when < since) or (until is not None and when > until)

    def commit_callback(commit: Any, _metadata: Any) -> None:
        nonlocal changed
        if outside(commit.committer_date):
            return
        meta = Meta(
            _d(commit.author_name), _d(commit.author_email),
            _d(commit.committer_name), _d(commit.committer_email),
            _d(commit.message),
        )
        ch = transform(meta, rules, me_name, me_email)
        if not ch.changed:
            return
        changed += 1
        commit.author_name, commit.author_email = _e(ch.new.author_name), _e(ch.new.author_email)
        commit.committer_name, commit.committer_email = _e(ch.new.committer_name), _e(ch.new.committer_email)
        commit.message = _e(ch.new.message)

    def tag_callback(tag: Any, _metadata: Any) -> None:
        nonlocal changed_tags
        if not tags or outside(tag.tagger_date):
            return
        ch = transform_tag(_d(tag.tagger_name or b""), _d(tag.tagger_email or b""), _d(tag.message),
                           rules, me_name, me_email)
        if not ch.changed:
            return
        changed_tags += 1
        if tag.tagger_name:
            tag.tagger_name, tag.tagger_email = _e(ch.new.author_name), _e(ch.new.author_email)
        tag.message = _e(ch.new.message)

    args = fr.FilteringOptions.parse_args(
        ["--force", "--quiet", "--replace-refs", "delete-no-add", "--refs", *refs]
    )
    cwd = os.getcwd()
    os.chdir(repo)
    try:
        remotes = _remote_config()
        # git-filter-repo tetap mencetak "Completely finished after ..." walau --quiet; ringkasan
        # GitClaim sudah cukup. Kalau gagal, keluarannya ditampilkan supaya masalahnya kelihatan.
        chatter = io.StringIO()
        try:
            with contextlib.redirect_stdout(chatter):
                fr.RepoFilter(args, commit_callback=commit_callback, tag_callback=tag_callback).run()
        except BaseException:
            sys.stderr.write(chatter.getvalue())
            raise
        _restore_remotes(remotes)
    finally:
        os.chdir(cwd)
    return changed, changed_tags
