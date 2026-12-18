"""Helper git: baca commit mentah, refs, status repo."""

from __future__ import annotations

import re

# git dijalankan tanpa shell dan argumennya selalu list, jadi temuan subprocess bandit di-nosec.
import subprocess  # nosec B404
from dataclasses import dataclass, replace
from pathlib import Path

from gitclaim.detect import Meta

IDENT_RE = re.compile(r"^(author|committer|tagger) (.*) <(.*)> (\d+) ([+-]\d{4})$")


class GitError(RuntimeError):
    pass


def explain(e: GitError) -> str | None:
    """Pesan yang bisa ditindaklanjuti untuk error git yang umum, atau None kalau tidak dikenal."""
    text = str(e)
    if "not a git repository" in text:
        return "Folder ini bukan repo git. Jalankan gitclaim dari dalam repo (atau subfolder-nya)."
    if "must be run in a work tree" in text:
        return ("Perintah ini butuh working tree. Jalankan dari folder repo, bukan dari dalam .git; "
                "repo bare (tanpa working tree) hanya bisa di-scan.")
    return None


def git(*args: str, input: bytes | None = None, check: bool = True) -> bytes:
    # sengaja memakai git dari PATH (git milik user), argumen sebagai list tanpa shell
    p = subprocess.run(["git", *args], input=input, capture_output=True)  # nosec B603 B607
    if check and p.returncode != 0:
        raise GitError(f"git {' '.join(args)} gagal:\n{p.stderr.decode(errors='replace').strip()}")
    return p.stdout


def git_text(*args: str, check: bool = True) -> str:
    return git(*args, check=check).decode("utf-8", errors="replace").strip()


def toplevel() -> str:
    return git_text("rev-parse", "--show-toplevel")


def is_clean() -> bool:
    return git_text("status", "--porcelain", "--untracked-files=no") == ""


_IN_PROGRESS = {
    "MERGE_HEAD": "merge",
    "CHERRY_PICK_HEAD": "cherry-pick",
    "REVERT_HEAD": "revert",
    "BISECT_LOG": "bisect",
    "rebase-merge": "rebase",
    "rebase-apply": "rebase/am",
}


def in_progress_operation() -> str | None:
    """Nama operasi git yang belum selesai (merge, rebase, ...), atau None."""
    git_dir = Path(git_text("rev-parse", "--absolute-git-dir"))
    for marker, name in _IN_PROGRESS.items():
        if (git_dir / marker).exists():
            if marker == "rebase-apply":  # dipakai `git am` dan `git rebase --apply`, beda cara batalnya
                if (git_dir / marker / "applying").exists():
                    return "am"
                if (git_dir / marker / "rebasing").exists():
                    return "rebase"
            return name
    return None


def is_shallow() -> bool:
    return git_text("rev-parse", "--is-shallow-repository") == "true"


def object_format() -> str:
    """Format hash repo: "sha1" (biasa) atau "sha256" (repo dari `git init --object-format=sha256`)."""
    fmt = git_text("rev-parse", "--show-object-format", check=False)
    return fmt if fmt in ("sha1", "sha256") else config("extensions.objectformat").lower() or "sha1"


def config(key: str) -> str:
    return git_text("config", "--get", key, check=False)


def current_branch() -> str:
    return git_text("symbolic-ref", "--quiet", "--short", "HEAD", check=False)


def head_is_born() -> bool:
    """False di branch yang belum punya commit (repo baru, atau setelah `git checkout --orphan`)."""
    return bool(git_text("rev-parse", "--verify", "--quiet", "HEAD", check=False))


def detached_head_unreferenced() -> bool:
    """True kalau HEAD detached di commit yang tidak ada di branch atau tag mana pun."""
    if current_branch():
        return False
    return not git_text("for-each-ref", "--contains", "HEAD", "--count=1", "refs/heads", "refs/tags")


def local_refs() -> list[str]:
    out = git_text("for-each-ref", "--format=%(refname)", "refs/heads", "refs/tags")
    return [r for r in out.splitlines() if r]


def symbolic_refs() -> set[str]:
    """Branch/tag yang berupa symref ke ref lain (mis. `git symbolic-ref refs/heads/alias refs/heads/main`)."""
    out = git_text("for-each-ref", "--format=%(refname) %(symref)", "refs/heads", "refs/tags")
    return {parts[0] for parts in (line.split() for line in out.splitlines()) if len(parts) == 2}


def peels_to_commit(revs: list[str]) -> list[bool]:
    """Untuk tiap ref/objek: apakah ujungnya, setelah melewati tag annotated, sebuah commit."""
    if not revs:
        return []
    out = git("cat-file", "--batch-check=%(objecttype)", input="".join(f"{r}^{{commit}}\n" for r in revs).encode())
    return [line == b"commit" for line in out.splitlines()]


def commit_refs() -> list[str]:
    """Branch dan tag yang ujungnya commit. Tag ke tree atau blob dilewati: git-filter-repo tidak memprosesnya."""
    refs = local_refs()
    return [r for r, ok in zip(refs, peels_to_commit(refs), strict=True) if ok]


def unrewritten_refs() -> dict[str, int]:
    """Ref yang menunjuk ke commit tapi tidak ikut di-rewrite: catatan `git notes` dan entri stash.

    Return {"notes": jumlah ref notes, "stash": jumlah entri stash}; yang kosong tidak dicantumkan.
    """
    notes = [r for r in git_text("for-each-ref", "--format=%(refname)", "refs/notes").splitlines() if r]
    stash = git_text("stash", "list", check=False).splitlines()
    found = {"notes": len(notes), "stash": len(stash)}
    return {k: v for k, v in found.items() if v}


def remote_reachable() -> set[str]:
    """SHA commit yang sudah ada di remote-tracking branch (artinya sudah pernah di-push/di-fetch)."""
    return set(git_text("rev-list", "--remotes").split())


@dataclass
class Commit:
    sha: str
    meta: Meta
    signed: bool
    committed_at: int = 0  # unix timestamp committer


def _decode(b: bytes) -> str:
    return b.decode("utf-8", errors="surrogateescape")


def _decode_as(b: bytes, encoding: str | None) -> str:
    """Decode sesuai header `encoding` commit/tag (mis. ISO-8859-1); fallback ke UTF-8."""
    if encoding:
        try:
            return b.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            pass
    return _decode(b)


def _header_encoding(head: bytes) -> str | None:
    for line in head.split(b"\n"):
        if line.startswith(b"encoding "):
            return line[9:].decode("ascii", errors="replace").strip()
    return None


def parse_raw_commit(sha: str, raw: bytes) -> Commit:
    head, _, body = raw.partition(b"\n\n")
    encoding = _header_encoding(head)
    an = ae = cn = ce = ""
    signed = False
    when = 0
    for line in head.split(b"\n"):
        if line.startswith(b"gpgsig"):
            signed = True
        m = IDENT_RE.match(_decode(line))
        if m:
            if m.group(1) == "author":
                an, ae = m.group(2), m.group(3)
            else:
                cn, ce, when = m.group(2), m.group(3), int(m.group(4))
    return Commit(sha=sha, meta=Meta(an, ae, cn, ce, _decode_as(body, encoding)), signed=signed,
                  committed_at=when)


def cat_batch(shas: list[str]) -> list[bytes]:
    """Isi mentah banyak objek sekaligus lewat satu `git cat-file --batch`."""
    if not shas:
        return []
    out = git("cat-file", "--batch", input=("\n".join(shas) + "\n").encode())
    raws = []
    pos = 0
    for sha in shas:
        nl = out.index(b"\n", pos)
        header = out[pos:nl].split()
        if len(header) != 3:  # "<sha> missing" atau "<nama> ambiguous"
            raise GitError(f"Objek {sha} tidak bisa dibaca: {out[pos:nl].decode(errors='replace')}")
        size = int(header[2])
        raws.append(out[nl + 1 : nl + 1 + size])
        pos = nl + 1 + size + 1
    return raws


def read_commits(scope: list[str]) -> list[Commit]:
    """Baca semua commit dalam scope (daftar ref / range), urut lama → baru."""
    shas = git_text("rev-list", "--reverse", "--topo-order", *scope).split()
    return [parse_raw_commit(sha, raw) for sha, raw in zip(shas, cat_batch(shas), strict=True)]


def read_commit(rev: str) -> Commit:
    """Satu commit dari nama rev apa pun (sha, branch, HEAD~2, tag)."""
    sha = git_text("rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}", check=False)
    if not sha:
        raise GitError(f"'{rev}' bukan commit di repo ini.")
    return parse_raw_commit(sha, cat_batch([sha])[0])


@dataclass
class TagObj:
    """Tag annotated (lightweight tag tidak punya tagger/pesan, jadi tidak dibaca)."""

    name: str
    sha: str
    tagger_name: str
    tagger_email: str
    message: str
    signed: bool
    tagged_at: int = 0  # unix timestamp tagger
    on_commit: bool = True  # False: tag ke tree/blob, yang tidak bisa di-rewrite git-filter-repo


def parse_raw_tag(name: str, sha: str, raw: bytes) -> TagObj:
    head, _, body = raw.partition(b"\n\n")
    tn = te = ""
    when = 0
    for line in head.split(b"\n"):
        m = IDENT_RE.match(_decode(line))
        if m and m.group(1) == "tagger":
            tn, te, when = m.group(2), m.group(3), int(m.group(4))
    message = _decode(body)
    signed = "-----BEGIN PGP SIGNATURE-----" in message or "-----BEGIN SSH SIGNATURE-----" in message
    return TagObj(name=name, sha=sha, tagger_name=tn, tagger_email=te, message=message, signed=signed,
                  tagged_at=when)


def read_tags() -> list[TagObj]:
    """Baca semua tag annotated lokal."""
    out = git_text("for-each-ref", "--format=%(objecttype) %(objectname) %(refname:strip=2)", "refs/tags")
    annotated = [(sha, name) for kind, sha, name in (line.split(" ", 2) for line in out.splitlines()) if kind == "tag"]
    shas = [sha for sha, _ in annotated]
    tags = [parse_raw_tag(name, sha, raw) for (sha, name), raw in zip(annotated, cat_batch(shas), strict=True)]
    return [replace(t, on_commit=ok) for t, ok in zip(tags, peels_to_commit(shas), strict=True)]


def other_worktrees() -> list[tuple[str, str]]:
    """Worktree lain (path, branch) yang checkout branch di repo ini."""
    out = git_text("worktree", "list", "--porcelain")
    here = Path(git_text("rev-parse", "--show-toplevel")).resolve()
    result, path = [], None
    for line in out.splitlines():
        if line.startswith("worktree "):
            path = Path(line.removeprefix("worktree "))
        elif line.startswith("branch ") and path and path.resolve() != here:
            result.append((str(path), line.removeprefix("branch refs/heads/")))
    return result
