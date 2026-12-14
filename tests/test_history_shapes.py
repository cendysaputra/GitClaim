"""Rewrite pada bentuk history yang tidak linear atau tidak biasa."""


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

