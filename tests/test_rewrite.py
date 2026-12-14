import builtins

import pytest

from gitclaim import rewrite
from gitclaim.gitutil import GitError


def test_git_version_parses_platform_suffix(monkeypatch):
    monkeypatch.setattr(rewrite, "git_text", lambda *a: "git version 2.45.1.windows.1")
    assert rewrite.git_version() == (2, 45, 1)


def test_old_git_is_rejected(monkeypatch):
    monkeypatch.setattr(rewrite, "git_text", lambda *a: "git version 2.20.1")
    with pytest.raises(GitError, match="terlalu lama"):
        rewrite.ensure_available()


def test_missing_filter_repo_is_reported(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "git_filter_repo":
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(GitError, match="pip install git-filter-repo"):
        rewrite.ensure_available()


def test_restore_remotes_puts_back_a_dropped_origin(empty_repo):
    from .helpers import sh
    sh("git", "remote", "add", "origin", "https://example.com/a.git", cwd=empty_repo)
    sh("git", "remote", "add", "fork", "https://example.com/b.git", cwd=empty_repo)
    before = rewrite._remote_config()
    sh("git", "remote", "remove", "origin", cwd=empty_repo)
    assert rewrite._restore_remotes(before) == ["origin"]
    assert sh("git", "remote", "get-url", "origin", cwd=empty_repo) == "https://example.com/a.git"
    assert sh("git", "config", "--get", "remote.origin.fetch", cwd=empty_repo) == "+refs/heads/*:refs/remotes/origin/*"
