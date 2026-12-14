"""Rewrite pada bentuk history yang tidak linear atau tidak biasa."""

from gitclaim.cli import main

from .helpers import commit, sh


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
