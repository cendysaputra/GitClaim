"""Rewrite pada bentuk history yang tidak linear atau tidak biasa."""

import subprocess

from gitclaim.cli import main

from .helpers import CLAUDE, commit, sh


def parents(repo, rev):
    return sh("git", "rev-list", "--parents", "-n", "1", rev, cwd=repo).split()[1:]


def test_merge_commits_keep_their_shape(empty_repo):
    r = empty_repo
    commit(r, "a.txt", "init")
    sh("git", "checkout", "-q", "-b", "feature", cwd=r)
    commit(r, "b.txt", "feat: b\n\nCo-authored-by: Claude <noreply@anthropic.com>")
    sh("git", "checkout", "-q", "main", cwd=r)
    commit(r, "c.txt", "fix: c")
    sh("git", "merge", "-q", "--no-ff", "feature", "-m",
       "Merge feature\n\nCo-authored-by: Claude <noreply@anthropic.com>", cwd=r)
    assert len(parents(r, "HEAD")) == 2
    assert main(["rewrite", "--yes"]) == 0
    assert len(parents(r, "HEAD")) == 2
    assert parents(r, "HEAD")[1] == sh("git", "rev-parse", "feature", cwd=r)
    assert "anthropic" not in sh("git", "log", "--branches", "--format=%B", cwd=r)
    assert sh("git", "log", "-1", "--format=%s", cwd=r) == "Merge feature"


def test_non_ascii_identity_and_message_survive(empty_repo):
    r = empty_repo
    sh("git", "config", "user.name", "Đặng Thị Bích", cwd=r)
    sh("git", "config", "user.email", "bich@example.com", cwd=r)
    commit(r, "a.txt", "feat: añadir ñandú 🦤\n\nCo-authored-by: Claude <noreply@anthropic.com>", author=CLAUDE)
    assert main(["rewrite", "--yes"]) == 0
    assert sh("git", "log", "-1", "--format=%an|%B", cwd=r) == "Đặng Thị Bích|feat: añadir ñandú 🦤"


def test_rewriting_one_branch_leaves_others_alone(empty_repo):
    r = empty_repo
    commit(r, "a.txt", "init")
    sh("git", "checkout", "-q", "-b", "other", cwd=r)
    commit(r, "b.txt", "feat: other\n\nCo-authored-by: Claude <noreply@anthropic.com>")
    sh("git", "checkout", "-q", "main", cwd=r)
    commit(r, "c.txt", "feat: main\n\nCo-authored-by: Claude <noreply@anthropic.com>")
    other = sh("git", "rev-parse", "other", cwd=r)
    assert main(["rewrite", "--yes", "--range", "main"]) == 0
    assert sh("git", "rev-parse", "other", cwd=r) == other
    assert "anthropic" not in sh("git", "log", "-1", "--format=%B", "main", cwd=r)


def test_message_without_trailing_newline_stays_that_way(empty_repo):
    r = empty_repo
    commit(r, "a.txt", "init")
    (r / "b.txt").write_text("b")
    sh("git", "add", "b.txt", cwd=r)
    (r / "MSG").write_bytes(b"feat: b\n\nCo-authored-by: Claude <noreply@anthropic.com>")
    sh("git", "commit", "-q", "--cleanup=verbatim", "-F", "MSG", cwd=r)
    (r / "MSG").unlink()
    assert main(["rewrite", "--yes"]) == 0
    raw = subprocess.run(["git", "cat-file", "commit", "HEAD"], cwd=r, capture_output=True, check=True).stdout
    assert raw.endswith(b"\n\nfeat: b")
